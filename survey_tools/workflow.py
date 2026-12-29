"""Run version 1 survey workflows with python -m scripts.workflow FILE.json."""

import argparse
from struct import Struct
from typing import NamedTuple
from .survey_records import OutOfOrder
import json
import os
from .publication import publish
from .resilience import record as recovery_event, classify
from .geo_store import GeoError
import re
import sys
from collections import Counter
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter

from .repeat_survey import compare_points, write_report


class UnsafeData(ValueError):
    """Stop even independent exports after a quality gate fails."""


class Cancelled(Exception):
    """Cooperative stop requested before publishing an output."""


def check_stop(cancelled):
    if cancelled():
        raise Cancelled()


@contextmanager
def _new_file(path, check=lambda: None):
    """Publish only closed, complete files. A concurrent creator wins."""
    stream = NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False
    )
    try:
        with stream:
            yield stream
        publish(stream.name, path, check)
    finally:
        Path(stream.name).unlink(missing_ok=True)


def _compare(
    reference, observed, horizontal_m, vertical_m, epsg, vertical_datum, check
):
    # The two files share the validated declaration. CSV has no CRS metadata.
    for ordered in (True, False):
        rows = ComparisonRows()
        try:
            for point, status, changes in compare_points(
                reference,
                observed,
                horizontal_m,
                vertical_m,
                check=check,
                ordered=ordered,
            ):
                rows.append(point.number, status, changes)
        except OutOfOrder:
            if ordered:
                continue
            raise
        return {"rows": rows}, dict(rows.counts)


class Identifier(NamedTuple):
    number: int | str


class ComparisonRows:
    """Replayable, lossless output for multiple consumers without retaining descriptions."""

    record = Struct("<IB4d")
    codes = ("within", "review", "new", "missing")

    def __init__(self):
        self.data = bytearray()
        self.counts = Counter()

    def append(self, number, status, changes):
        self.counts[status] += 1
        self.data.extend(
            self.record.pack(
                number,
                self.codes.index(status),
                *(changes if changes[0] is not None else (0,) * 4),
            )
        )

    def __iter__(self):
        for number, code, e, n, z, d in self.record.iter_unpack(self.data):
            yield (
                Identifier(number),
                self.codes[code],
                (e, n, z, d) if code < 2 else (None,) * 4,
            )

    def __len__(self):
        return len(self.data) // self.record.size


def _write_csv(rows, destination, check):
    def checked():
        for row in rows:
            check()
            yield row

    with _new_file(destination, check) as output:
        write_report(output, checked())
        check()
    return {}, {"written": len(rows)}


@dataclass(frozen=True)
class Operation:
    execute: Callable
    parameters: dict[str, str]
    outputs: tuple[str, ...]


OPERATIONS = {
    "compare": Operation(
        _compare,
        {
            "reference": "input",
            "observed": "input",
            "horizontal_m": "tolerance",
            "vertical_m": "tolerance",
            "epsg": "grid",
            "vertical_datum": "datum",
        },
        ("rows",),
    ),
    "write_csv": Operation(
        _write_csv, {"rows": "rows", "destination": "destination"}, ()
    ),
}


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _keys(value, expected):
    _check(
        isinstance(value, dict) and set(value) == set(expected),
        "Invalid or missing fields",
    )


@dataclass(frozen=True)
class OutputRef:
    step: str
    output: str


def validate_crs(code, grid):
    from pyproj import CRS
    from pyproj.exceptions import CRSError

    try:
        crs = CRS.from_epsg(code)
    except CRSError:
        raise ValueError("Unknown EPSG code") from None
    if grid:
        _check(
            crs.is_projected
            and len(crs.axis_info) >= 2
            and all(axis.unit_name == "metre" for axis in crs.axis_info[:2]),
            "Expected a projected metre grid",
        )


@dataclass
class Paths:
    root: Path
    output: Path
    dataset: Path | None = None
    recovery: bool = False


def project_folder(path,root):
    from .presets import FOLDERS
    return path.parent.parent==root and path.parent.name in FOLDERS.values() and not path.parent.is_symlink()


def _parameter(kind, value, paths, earlier, destinations, crs_check):
    if kind in ("rows", "layer"):
        _keys(value, ("step", "output"))
        source = value["step"]
        _check(
            isinstance(source, str)
            and source in earlier
            and value["output"] == kind
            and kind in earlier[source],
            "Expected a compatible earlier output",
        )
        return OutputRef(source, kind)
    if kind == "tolerance":
        _check(
            type(value) in (int, float) and 0 <= value <= sys.float_info.max,
            "Expected a finite nonnegative tolerance in metres",
        )
    elif kind in ("grid", "crs"):
        _check(type(value) is int and 0 < value <= 999999, "Expected an EPSG code")
        crs_check(value, kind == "grid")
    elif kind in ("datum", "field"):
        _check(
            isinstance(value, str)
            and value.strip()
            and not set(value).intersection("|\0\r\n"),
            "Expected a field, layer or datum name",
        )
    elif kind == "excel_options":
        _check(
            isinstance(value, dict)
            and set(value) <= {"language", "project", "units","sheet"}
            and value.get("sheet","Results") in ("Results","Original Data","Cleaned Data","Coordinates","Measurements","Validation","Corrections","Statistics","Errors","Workflow Execution","Project Metadata")
            and all(isinstance(v, str) for v in value.values())
            and value.get("language", "en") in ("en", "ar"),
            "Invalid worksheet metadata",
        )
    elif kind == "diagnostic":
        _check(value in ("preview", "quarantine"), "Choose preview or quarantine")
    elif kind == "geo_options":
        from .geo_catalog import validate
        validate(value)
    elif kind == "quality_options":
        from .rules import policy

        return policy(value)
    elif kind.endswith("_report_options"):
        choices = {
            "layer_report_options": (
                "area",
                "coordinates",
                "population",
                "distance",
                "quality",
            ),
            "comparison_report_options": ("comparison",),
            "file_report_options": ("traverse", "workflow", "batch"),
        }
        _check(
            isinstance(value, dict) and value.get("type") in choices[kind],
            "Invalid report type",
        )
        _check(
            set(value)
            <= {
                "type",
                "language",
                "summary",
                "maps",
                "overview",
                "label",
                "grid",
                "scale",
                "north",
                "legend",
                "title",
                "theme",
                "dpi",
                "highlight",
                "layout",
                "selected",
                "project",
                "organization",
                "surveyor",
                "logo",
                "crs",
                "units",
            }
            and value.get("language", "en") in ("ar", "en"),
            "Invalid report setting",
        )
        for k, v in value.items():
            _check(
                type(v) is bool
                if k
                in ("summary", "maps", "overview", "grid", "north", "scale", "legend")
                else type(v) is int and 72 <= v <= 300
                if k == "dpi"
                else isinstance(v, list) and all(type(i) is int for i in v)
                if k in ("highlight","selected")
                else v in ("map","statistics","table") if k=="layout"
                else isinstance(v, str) and len(v) <= 256,
                "Invalid report parameter",
            )
        if "logo" in value:
            _check(value["logo"].lower().endswith(".png"), "Expected PNG logo")
            return dict(
                value,
                logo=_parameter(
                    "input", value["logo"], paths, earlier, destinations, crs_check
                ),
            )
    elif kind == "atlas_options":
        _check(
            isinstance(value, dict)
            and set(value)
            <= {
                "title",
                "language",
                "dpi",
                "margin",
                "scale",
                "filter",
                "labels",
                "legend",
                "overview",
                "color",
                "png",
                "individual",
            },
            "Unknown atlas setting",
        )
        for option, setting in value.items():
            if option in ("margin", "scale", "dpi"):
                lo, hi = {
                    "dpi": (72, 600),
                    "margin": (0, 100),
                    "scale": (0, 100000000),
                }[option]
                _check(
                    type(setting) is int and lo <= setting <= hi, "Invalid atlas size"
                )
            elif option == "language":
                _check(setting in ("ar", "en"), "Choose ar or en")
            elif option == "title":
                _check(isinstance(setting, str), "Expected a title")
            elif option == "color":
                _check(
                    isinstance(setting, str)
                    and re.fullmatch("#[0-9a-fA-F]{6}", setting),
                    "Expected #RRGGBB",
                )
            else:
                _check(type(setting) is bool, "Expected true or false")
    elif kind in ("geo_file", "input", "csv", "gpkg", "destination", "package", "directory"):
        _check(
            isinstance(value, str)
            and value.strip()
            and not set(value).intersection("|\0\r\n:"),
            "Expected a local filename",
        )
        output = kind in ("destination", "package", "directory")
        relative = Path(value)
        _check(
            not relative.anchor and ".." not in relative.parts,
            "Expected a relative path",
        )
        if value == "$input" and not output:
            if paths is None:
                return relative
            _check(paths.dataset is not None, "Select an input dataset")
            path = paths.dataset
        else:
            if paths and output and paths.dataset:
                relative = relative.with_name(paths.dataset.stem + "_" + relative.name)
            path = relative
            if paths:
                root = paths.output if output else paths.root
                path = root / relative
                _check(
                    path.resolve().is_relative_to(root), "Path outside workflow folder"
                )
        if kind not in ("directory","geo_file") and (kind != "input" or value == "$input"):
            extension = ".gpkg" if kind in ("gpkg", "package") else ".csv"
            _check(path.suffix.lower() == extension, "Unexpected file format")
        if paths and not output:
            _check(path.is_file(), "Missing input")
        if output:
            if paths:
                _check(
                    (path.parent.is_dir() or project_folder(path, paths.output))
                    and (paths.recovery or not os.path.lexists(path)),
                    "Expected a new file",
                )
            key = str(path.resolve() if paths else path).casefold()
            _check(key not in destinations, "Duplicate output")
            destinations.add(key)
        return path
    else:
        raise ValueError("Unknown parameter type")
    return value


def plan(
    document, paths=None, registry=OPERATIONS, crs_check=validate_crs, destinations=None
):
    if isinstance(document, dict) and "visual" in document:
        _keys(document, ("version", "steps", "visual"))
        v = document["visual"]
        _keys(v, ("manual", "snap", "nodes"))
        _check(
            type(v["manual"]) is bool
            and type(v["snap"]) is bool
            and isinstance(v["nodes"], dict)
            and len(v["nodes"]) <= 256,
            "Invalid layout",
        )
        for node in v["nodes"].values():
            _keys(node, ("x", "y", "group", "note"))
            _check(
                all(
                    type(node[k]) is int and abs(node[k]) <= 1000000 for k in ("x", "y")
                )
                and all(
                    isinstance(node[k], str) and len(node[k]) <= 100
                    for k in ("group", "note")
                ),
                "Invalid node",
            )
    else:
        _keys(document, ("version", "steps"))
    _check(
        type(document["version"]) is int and document["version"] == 1,
        "Unsupported version",
    )
    steps = document["steps"]
    _check(
        isinstance(steps, list) and 0 < len(steps) <= 256,
        "Expected 1–256 ordered steps",
    )
    earlier, steps_to_run = {}, []
    if destinations is None:
        destinations = set()
    for step in steps:
        _keys(step, ("id", "operation", "params"))
        name, key, params = step["id"], step["operation"], step["params"]
        _check(
            isinstance(name, str)
            and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", name)
            and name not in earlier,
            "Invalid or duplicate step ID",
        )
        _check(isinstance(key, str) and key in registry, "Unknown operation")
        operation = registry[key]
        _keys(params, operation.parameters)
        arguments = {
            k: _parameter(kind, params[k], paths, earlier, destinations, crs_check)
            for k, kind in operation.parameters.items()
        }
        steps_to_run.append((name, operation, arguments))
        earlier[name] = operation.outputs
    return steps_to_run


def _unique_fields(pairs):
    fields = dict(pairs)
    _check(len(fields) == len(pairs), "Duplicate JSON field")
    return fields


def parse_workflow(text, **options):
    _check(len(text) <= 1_048_576, "Workflow too large")
    try:
        document = json.loads(text, object_pairs_hook=_unique_fields)
    except RecursionError:
        raise ValueError("Workflow nesting too deep") from None
    plan(document, **options)
    return document


def load_workflow(path, **options):
    with Path(path).open(encoding="utf-8-sig") as stream:
        return parse_workflow(stream.read(1_048_577), **options)


def save_workflow(document, path, **options):
    path = Path(path)
    plan(document, **options)
    with _new_file(path) as stream:
        json.dump(document, stream, ensure_ascii=False, allow_nan=False, indent=2)


@dataclass
class StepResult:
    id: str
    status: str
    duration_s: float = 0.0
    counts: dict = field(default_factory=dict)
    error: str = ""


def run_workflow(document, directory, cancelled=lambda: False, **options):
    """Preflight the entire document, then execute in order without logging point data."""
    root = Path(directory).resolve()
    return execute(plan(document, Paths(root, root), **options), cancelled)


def execute(
    steps,
    cancelled,
    progress=lambda index, name: None,
    poll=lambda: False,
    completed=lambda index, result: None,
):
    uses = Counter(
        arg.step
        for _, _, args in steps
        for arg in args.values()
        if isinstance(arg, OutputRef)
    )
    outputs, results = {}, []
    stopped = False
    for index, (name, operation, params) in enumerate(steps):
        if index:
            completed(index - 1, results[-1])
        arguments = params.copy()
        progress(index, name)
        result = StepResult(name, "skipped")
        results.append(result)
        if stopped:
            continue
        if cancelled():
            result.status = "cancelled"
            stopped = True
            continue
        references = {k: v for k, v in arguments.items() if isinstance(v, OutputRef)}
        if any(ref.step not in outputs for ref in references.values()):
            result.error = "Required step failed"
            continue
        for key, ref in references.items():
            arguments[key] = outputs[ref.step][ref.output]
            uses[ref.step] -= 1
            if not uses[ref.step]:
                del outputs[ref.step]
        started = perf_counter()
        try:
            values, result.counts = operation.execute(
                **arguments, check=lambda: check_stop(poll)
            )
            if uses[name]:
                outputs[name] = values
            del values
            result.status = "success"
        except Cancelled:
            result.status = "cancelled"
            stopped = True
        except Exception as exc:
            if poll():
                result.status = "cancelled"
                stopped = True
                continue
            recovery_event("workflow_step",classify(exc))
            # Host and parser exceptions may contain paths, IDs or coordinates.
            result.status = "failed"
            if isinstance(exc, UnsafeData) or steps[0][0] in (
                "full_A",
                "full_B",
                "full_C",
                "full_D",
            ):
                stopped = True
            result.error = (
                "Output already exists"
                if isinstance(exc, FileExistsError)
                else "Write permission denied"
                if isinstance(exc, PermissionError)
                else "Insufficient disk space"
                if isinstance(exc, OSError) and exc.errno == 28
                else "File access or publication failed"
                if isinstance(exc, OSError)
                else str(exc) if isinstance(exc, GeoError)
                else "Invalid survey data"
                if isinstance(exc, ValueError)
                else "Operation failed"
            )
        finally:
            result.duration_s = perf_counter() - started
    if results:
        completed(len(results) - 1, results[-1])
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workflow", type=Path)
    path = parser.parse_args().workflow
    try:
        results = run_workflow(load_workflow(path), path.parent)
    except (OSError, ValueError, RuntimeError):
        parser.exit(
            2, "Check workflow JSON, inputs, metre grid and unused output paths.\n"
        )
    print(json.dumps([asdict(result) for result in results]))
    return int(any(result.status != "success" for result in results))


if __name__ == "__main__":
    raise SystemExit(main())
