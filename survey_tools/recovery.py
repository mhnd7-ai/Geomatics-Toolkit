"""Local, single-writer checkpoints. Never resolve filenames from checkpoint data."""

from .resilience import replace
import hashlib
import time
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from .workflow import Operation, OutputRef, _new_file


def digest(path):
    if path.is_symlink():
        raise ValueError("Linked checkpoint files are unsupported")
    h = hashlib.sha256()
    if path.is_dir():
        for child in sorted(path.iterdir()):
            h.update(json.dumps([child.name, digest(child)]).encode())
    else:
        if not path.is_file():
            raise ValueError("Missing checkpoint input or output")
        with path.open("rb") as stream:
            while part := stream.read(1024 * 1024):
                h.update(part)
    return h.hexdigest()


def checksum(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def read(path):
    if path.is_symlink() or path.stat().st_size > 16 * 1024**2:
        raise ValueError("Unsafe checkpoint")
    wrapper = json.loads(path.read_text(encoding="utf8"))
    if (
        not isinstance(wrapper, dict)
        or not isinstance(wrapper.get("data"), dict)
        or wrapper.get("digest") != checksum(wrapper["data"])
    ):
        raise ValueError("Corrupt checkpoint")
    state = wrapper["data"]
    if (
        state.get("schema") != 1
        or type(state.get("attempt")) is not int
        or not 1 <= state["attempt"] < 1000000
        or state.get("engine") != "1.8.1"
        or not isinstance(state.get("done"), dict)
        or type(state.get("created")) is not int
        or not 0 <= time.time() - state["created"] <= 90 * 86400
        or any(
            not isinstance(v, dict) or set(v) != {"deps", "counts", "hash"}
            for v in state["done"].values()
        )
    ):
        raise ValueError("Unsupported checkpoint")
    return state


class Journal:
    def __init__(self, source, document, datasets, output, mode):
        self.path = output / "survey-checkpoint.json"
        self.output = output
        self.source = source
        self.document = document
        self.datasets = datasets
        self.inputs = self.fingerprint()
        self.state = dict(
            schema=1,
            created=int(time.time()),
            engine="1.8.1",
            inputs=self.inputs,
            done={},
            attempt=1,
        )
        if mode == "resume":
            self.identity = digest(self.path)
            self.state = read(self.path)
            if self.state.get("inputs") != self.inputs:
                raise ValueError("Inputs changed / تغيرت المدخلات")
            self.state["attempt"] += 1
        elif mode != "new" or os.path.lexists(self.path):
            raise ValueError(
                "Choose a fresh folder or Resume / اختر مجلد جديد أو استكمل"
            )
        self.previous = set(self.state["done"])
        self.valid = set()

    def fingerprint(self):
        files = {self.source, *filter(None, self.datasets)}
        for step in self.document["steps"]:
            p = step["params"]
            for v in [p.get(k) for k in ("source", "reference", "observed")] + [
                p.get("options", {}).get("logo")
            ]:
                if v and v != "$input":
                    if (
                        not (self.source.parent / v)
                        .resolve()
                        .is_relative_to(self.source.parent)
                    ):
                        raise ValueError("Invalid input path")
                    files.add(self.source.parent / v)
        for path in list(files):
            if path.suffix.lower() == ".shp":
                files.update(p for p in path.parent.iterdir() if p.stem == path.stem and p.suffix.lower() in (".dbf", ".shx", ".prj", ".cpg"))
        return checksum(
            [
                str(self.output),
                *(["geo/1.10.1"] if any(s["operation"].startswith("geo_") for s in self.document["steps"]) else []),
                self.document,
                [str(d) for d in self.datasets],
                [(str(p), digest(p)) for p in sorted(files)],
            ]
        )

    def write(self):
        wrapper = dict(data=self.state, digest=checksum(self.state))
        if not hasattr(self, "identity") and self.state["attempt"] == 1:
            with _new_file(self.path) as stream:
                json.dump(wrapper, stream)
        else:
            if self.path.is_symlink() or digest(self.path) != self.identity:
                raise ValueError("Checkpoint changed")
            with NamedTemporaryFile(dir=self.output, delete=False) as tmp:
                name = Path(tmp.name)
                try:
                    tmp.write(json.dumps(wrapper).encode())
                    tmp.flush()
                    os.fsync(tmp.fileno())
                except BaseException:
                    tmp.close()
                    name.unlink(missing_ok=True)
                    raise
            try:
                replace(name, self.path)
            finally:
                name.unlink(missing_ok=True)
        self.identity = digest(self.path)

    def begin(self):
        if self.previous - self.valid:
            raise ValueError("Unknown checkpoint steps")
        if self.inputs != self.fingerprint():
            raise ValueError("Input changed during preflight")
        self.write()

    def prepare(self, index, steps):
        for pos, (name, op, args) in enumerate(steps):
            key = f"{index}.{name}"
            item = self.state["done"].get(key)
            dest = args.get("destination")
            if item is None:
                if dest and os.path.lexists(dest):
                    raise ValueError("Unverified output. Restart in new folder")
                continue
            deps = [v.step for v in args.values() if isinstance(v, OutputRef)]
            if (
                not isinstance(item, dict)
                or not isinstance(item.get("counts"), dict)
                or item.get("deps") != deps
                or any(f"{index}.{dep}" not in self.valid for dep in deps)
                or item.get("hash") != (digest(dest) if dest else None)
            ):
                raise ValueError("Stale output or dependency / نتائج غير صالحة")
            self.valid.add(key)
            if dest:

                def reuse(
                    check,
                    layer=None,
                    destination=None,
                    options=None,
                    _op=op,
                    _geo="geo_options" in op.parameters.values(),
                    _item=item,
                    **kwargs,
                ):
                    check()
                    if _op.outputs:
                        if _geo or options.get("mode", "preview") != "preview":
                            from .automation import load_layer

                            layer = load_layer(
                                destination / ("data.gpkg" if _geo else "cleaned.gpkg"), "result", check
                            )[0]["layer"]
                        return {"layer": layer}, _item["counts"]
                    return {}, _item["counts"]

                steps[pos] = (name, Operation(reuse, op.parameters, op.outputs), args)

    def complete(self, index, step, result):
        if result.status != "success":
            return
        name, _, args = step
        key = f"{index}.{name}"
        if key in self.previous:
            return
        dest = args.get("destination")
        self.state["done"][key] = dict(
            deps=[v.step for v in args.values() if isinstance(v, OutputRef)],
            hash=digest(dest) if dest else None,
            counts=result.counts,
        )
        self.write()


def acquire(output):
    """Advisory lock released on process exit, including unexpected shutdown."""
    path = output / ".survey-session.lock"
    if path.is_symlink():
        raise ValueError("Linked session lock")
    stream = path.open("a+b")
    try:
        if os.name == "nt":
            import msvcrt

            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        stream.close()
        raise ValueError("Recovery already active / استعادة جارية") from exc
    return stream
