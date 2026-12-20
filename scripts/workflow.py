"""Run version 1 survey workflows with python -m scripts.workflow FILE.json."""
import argparse
import json
import os
import re
import sys
from collections import Counter
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter

from pyproj import CRS
from pyproj.exceptions import CRSError

from compare_surveys import write_report
from survey_tools.repeat_survey import compare_points


@contextmanager
def _new_file(path):
    """Publish only closed, complete files. A concurrent creator wins."""
    stream = NamedTemporaryFile(mode="w", encoding="utf-8", newline="",
                                dir=path.parent, delete=False)
    try:
        with stream:
            yield stream
        os.link(stream.name, path)
    finally:
        Path(stream.name).unlink(missing_ok=True)


def _compare(reference, observed, horizontal_m, vertical_m, epsg, vertical_datum):
    # The two files share the validated declaration. CSV has no CRS metadata.
    rows = list(compare_points(reference, observed, horizontal_m, vertical_m))
    return {"rows": rows}, dict(Counter(status for _, status, _ in rows))


def _write_csv(rows, destination):
    with _new_file(destination) as output:
        write_report(output, rows)
    return {}, {"written": len(rows)}


@dataclass(frozen=True)
class Operation:
    execute: Callable
    parameters: dict[str, str]
    outputs: tuple[str, ...]


OPERATIONS = {
    "compare": Operation(_compare, {
        "reference": "input", "observed": "input", "horizontal_m": "tolerance",
        "vertical_m": "tolerance", "epsg": "grid", "vertical_datum": "datum",
    }, ("rows",)),
    "write_csv": Operation(_write_csv, {"rows": "rows", "destination": "destination"}, ()),
}


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _keys(value, expected):
    _check(isinstance(value, dict) and set(value) == set(expected), "Invalid or missing fields")


@dataclass(frozen=True)
class OutputRef:
    step: str
    output: str


def _parameter(kind, value, root, earlier, destinations):
    if kind == "rows":
        _keys(value, ("step", "output"))
        source = value["step"]
        _check(isinstance(source, str) and source in earlier
               and value["output"] == kind and kind in earlier[source],
               "Expected rows from an earlier comparison")
        return OutputRef(source, kind)
    if kind == "tolerance":
        _check(type(value) in (int, float) and 0 <= value <= sys.float_info.max,
               "Expected a finite nonnegative tolerance in metres")
    elif kind == "grid":
        _check(type(value) is int and 0 < value <= 999999, "Expected an EPSG code")
        try:
            crs = CRS.from_epsg(value)
        except CRSError:
            raise ValueError("Unknown EPSG code") from None
        _check(crs.is_projected and len(crs.axis_info) >= 2
               and all(axis.unit_name == "metre" for axis in crs.axis_info[:2]),
               "Expected a projected metre grid")
    elif kind == "datum":
        _check(isinstance(value, str) and value.strip(), "Declare a common vertical datum")
    elif kind in ("input", "destination"):
        _check(isinstance(value, str) and value.strip() and "\0" not in value,
               "Expected a local filename")
        relative = Path(value)
        _check(not relative.anchor and ".." not in relative.parts, "Expected a relative path")
        if kind == "destination":
            _check(relative.suffix.lower() == ".csv", "Expected a CSV destination")
        if root is None:  # Saved templates can travel separately from the input files.
            return relative
        path = root / relative
        _check(path.resolve().is_relative_to(root), "Path outside workflow folder")
        if kind == "input":
            _check(path.is_file(), "Missing input CSV")
        else:
            _check(path.parent.is_dir() and not os.path.lexists(path) and path.resolve() not in destinations,
                   "Expected a new report in an existing directory")
            destinations.add(path.resolve())
        return path
    else:
        raise ValueError("Unknown parameter type")
    return value


def _plan(document, root=None):
    _keys(document, ("version", "steps"))
    _check(type(document["version"]) is int and document["version"] == 1, "Unsupported version")
    steps = document["steps"]
    _check(isinstance(steps, list) and steps, "Expected ordered steps")
    earlier, destinations, plan = {}, set(), []
    for step in steps:
        _keys(step, ("id", "operation", "params"))
        name, key, params = step["id"], step["operation"], step["params"]
        _check(isinstance(name, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", name)
               and name not in earlier, "Invalid or duplicate step ID")
        _check(isinstance(key, str) and key in OPERATIONS, "Unknown operation")
        operation = OPERATIONS[key]
        _keys(params, operation.parameters)
        arguments = {k: _parameter(kind, params[k], root, earlier, destinations)
                     for k, kind in operation.parameters.items()}
        plan.append((name, operation, arguments))
        earlier[name] = operation.outputs
    return plan


def _unique_fields(pairs):
    fields = dict(pairs)
    _check(len(fields) == len(pairs), "Duplicate JSON field")
    return fields


def load_workflow(path):
    document = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
    _plan(document)
    return document


def save_workflow(document, path):
    path = Path(path)
    _plan(document)
    with _new_file(path) as stream:
        json.dump(document, stream, ensure_ascii=False, allow_nan=False, indent=2)


@dataclass
class StepResult:
    id: str
    status: str
    duration_s: float = 0.0
    counts: dict = field(default_factory=dict)
    error: str = ""


def run_workflow(document, directory, cancelled=lambda: False):
    """Preflight the entire document, then execute in order without logging point data."""
    plan = _plan(document, Path(directory).resolve())
    outputs, results = {}, []
    stopped = False
    for name, operation, arguments in plan:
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
        started = perf_counter()
        try:
            outputs[name], result.counts = operation.execute(**arguments)
            result.status = "success"
        except Exception as exc:
            # Host and parser exceptions may contain paths, IDs or coordinates.
            result.status = "failed"
            result.error = ("File access or publication failed" if isinstance(exc, OSError)
                            else "Invalid survey data" if isinstance(exc, ValueError)
                            else "Operation failed")
        finally:
            result.duration_s = perf_counter() - started
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workflow", type=Path)
    path = parser.parse_args().workflow
    try:
        results = run_workflow(load_workflow(path), path.parent)
    except (OSError, ValueError, RuntimeError):
        parser.exit(2, "Check workflow JSON, inputs, metre grid and unused output paths.\n")
    print(json.dumps([asdict(result) for result in results]))
    return int(any(result.status != "success" for result in results))


if __name__ == "__main__":
    raise SystemExit(main())
