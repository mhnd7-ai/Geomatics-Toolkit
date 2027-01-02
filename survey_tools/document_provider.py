"""Domain-independent local document providers. Only a trusted installation can opt in."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from functools import lru_cache
from pathlib import Path

from .document_worker import WEIGHTS


class ProviderError(RuntimeError):
    pass


def capabilities():
    value = os.environ.get("SURVEY_DOCUMENT_PYTHON", "")
    configured = bool(value and Path(value).is_absolute() and Path(value).is_file())
    return {
        "worker": configured,
        "tools": {
            k: bool(shutil.which(k))
            for k in ("pdfinfo", "pdftoppm", "pdftotext", "tesseract")
        },
        "status": "requires model handshake"
        if configured
        else "set SURVEY_DOCUMENT_PYTHON to a trusted isolated Python executable",
    }


@lru_cache(maxsize=8)
def version(executable):
    try:
        reply = subprocess.run(
            [executable, "-v" if "pdf" in Path(executable).name else "--version"],
            capture_output=True,
            check=False,
            text=True,
            timeout=10,
        )
        return (reply.stdout or reply.stderr).splitlines()[0]
    except (TypeError, OSError, subprocess.SubprocessError, IndexError):
        return "unknown"


def run(args, check, timeout=90):
    start = time.monotonic()
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        try:
            while True:
                check()
                if time.monotonic() - start > timeout:
                    raise ProviderError("Local tool timeout: " + Path(args[0]).name)
                try:
                    data, error = proc.communicate(timeout=0.15)
                    break
                except subprocess.TimeoutExpired:
                    continue
            if proc.returncode:
                raise ProviderError(
                    Path(args[0]).name
                    + " failed: "
                    + error.decode(errors="replace")[-160:]
                )
            return data.decode(errors="replace")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


class LocalModels:
    """One bounded sequential worker per extraction. Reuse sessions, never document output."""

    def __init__(self, check, timeout=100):
        self.check = check
        self.timeout = timeout
        self.proc = None

    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.directory = Path(self.tmp.name)
        return self

    def stop(self):
        if self.proc:
            # document_worker exits its request loop at EOF. Allow normal
            # native session teardown before escalating a stuck child.
            proc = self.proc
            try:
                proc.stdin.close()
            except BrokenPipeError:
                # An already failed worker can close the pipe first.
                pass
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
            self.proc = None
        for name in ("reader", "writer", "errors"):
            stream = getattr(self, name, None)
            if stream:
                stream.close()

    def __exit__(self, *args):
        self.stop()
        self.tmp.cleanup()

    def read(self):
        data = bytearray()
        start = time.monotonic()
        while time.monotonic() - start < self.timeout:
            self.check()
            part = self.reader.readline(4 * 1024 * 1024)
            if part:
                data.extend(part)
                if len(data) > 4 * 1024 * 1024:
                    raise ProviderError("Oversized provider reply")
                if data.endswith(b"\n"):
                    return json.loads(data)
            elif self.proc.poll() is not None:
                self.errors.seek(0)
                error = (
                    self.errors.read(8192).decode(errors="replace").strip().splitlines()
                )
                raise ProviderError(
                    error[-1][:240] if error else "Model process exited"
                )
            else:
                time.sleep(0.05)
        raise ProviderError("Document worker timeout")

    def start(self):
        if self.proc:
            return
        info = capabilities()
        if not info["worker"]:
            raise ProviderError(info["status"])
        output = self.directory / "reply"
        self.writer = output.open("wb")
        self.reader = output.open("rb")
        self.errors = (self.directory / "diagnostic").open("w+b")
        env = {
            k: v
            for k, v in os.environ.items()
            if k.upper()
            in {
                "PATH",
                "SYSTEMROOT",
                "TEMP",
                "TMP",
                "WINDIR",
                "LANG",
                "HOME",
                "USERPROFILE",
            }
        }
        env.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
        self.proc = subprocess.Popen(
            [
                os.environ["SURVEY_DOCUMENT_PYTHON"],
                "-I",
                str(Path(__file__).with_name("document_worker.py").absolute()),
            ],
            cwd=self.directory,
            env=env,
            stdin=subprocess.PIPE,
            stdout=self.writer,
            stderr=self.errors,
        )
        self.info = self.read()
        if self.info.get("models") != WEIGHTS:
            raise ProviderError("Model integrity handshake failed")

    def infer(self, turns):
        self.start()
        self.proc.stdin.write(f"{turns}\n".encode())
        self.proc.stdin.flush()
        result = self.read()
        if not result.get("panels") or len(result["panels"]) > 10:
            raise ProviderError("Invalid model layout")
        return result


def orientation(image, packs, check):
    if "osd" not in packs:
        return 0, "unknown"
    try:
        out = run(
            ["tesseract", str(image), "stdout", "--psm", "0", "-l", "osd"], check, 20
        )
    except ProviderError:
        return 0, "unknown"
    rot = re.search(r"Rotate: (\d+)", out)
    script = re.search(r"Script: (\w+)", out)
    return (-int(rot[1]) // 90) % 4 if rot else 0, script[1] if script else "unknown"
