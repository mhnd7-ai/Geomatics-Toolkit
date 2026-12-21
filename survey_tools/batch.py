"""Serial execution of preflighted plans, one dataset in memory at a time."""

import json
import os
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from threading import Lock

from .workflow import Paths, StepResult, _new_file, execute, load_workflow, plan

_RUNNING = Lock()


def _inputs(document, files, folder):
    if folder and files:
        raise ValueError("Select files or a folder")
    slots = [
        (step["operation"], key)
        for step in document["steps"]
        for key, value in step["params"].items()
        if value == "$input" and key in ("source", "reference", "observed")
    ]
    if not slots:
        if folder or files:
            raise ValueError("Batch requires $input")
        return [None]
    extensions = {".gpkg" if op == "load_layer" else ".csv" for op, _ in slots}
    if len(extensions) != 1:
        raise ValueError("Mixed input formats")
    suffix = extensions.pop()
    supported = {suffix}
    if all(op.startswith("geo_") for op, _ in slots):
        supported = {".pbf",".osm"} if slots[0][0]=="geo_local_osm" else {".tif", ".tiff", ".zip"} if slots[0][0] in ("geo_geotiff","geo_zone") else set(".geojson .json .csv .xlsx .shp .kml .gpkg .fgb .zip".split())
    if folder:
        files = sorted(
            p
            for p in Path(folder).iterdir()
            if p.is_file() and not p.is_symlink() and p.suffix.lower() in supported
        )
    datasets = [Path(f).absolute() for f in files]
    if not datasets or any(
        not p.is_file() or p.suffix.lower() not in supported for p in datasets
    ):
        raise ValueError("Missing or incompatible batch input")
    if len({p.resolve() for p in datasets}) != len(datasets):
        raise ValueError("Duplicate input")
    return datasets


def _status(steps):
    for status in ("cancelled", "failed", "skipped"):
        if any(step.status == status for step in steps):
            return status
    return "success"


def run_batch(
    workflow,
    output,
    *,
    files=(),
    folder=None,
    continue_on_error=True,
    cancelled=lambda: False,
    progress=lambda *args: None,
    recovery=None,
    started=lambda count: None,
    observer=lambda entry: None,
    **options,
):
    """Report file and step outcomes. Never replace an existing output."""
    if not _RUNNING.acquire(blocking=False):
        raise RuntimeError("Workflow already running")
    lock = None
    try:
        from time import monotonic

        start = monotonic()
        assets = []
        source = Path(workflow).resolve()
        document = load_workflow(source, **options)
        datasets = _inputs(document, files, folder)
        output = Path(output).resolve()
        journal = None
        if recovery:
            from .recovery import Journal, acquire

            lock = acquire(output)

            journal = Journal(source, document, datasets, output, recovery)
        from .presets import FOLDERS, structured

        full = document["steps"][0]["id"] in ("full_A", "full_B", "full_C", "full_D")
        organized = full and structured(document)
        logroot = output / FOLDERS["09"] if organized else output
        summaries = output / FOLDERS["10"] if organized else output
        report = logroot / (
            "workflow-report.json"
            if recovery != "resume"
            else f"workflow-report-{journal.state['attempt']}.json"
        )
        if not output.is_dir() or os.path.lexists(report):
            raise ValueError("Choose an output folder without a report")
        destinations = {str(report).casefold()}
        destinations.update(
            str(output / n).casefold()
            for n in ("survey-checkpoint.json", "workflow-report.json")
        )
        if full:
            for suffix in (
                (".txt", ".xlsx", ".json", ".pdf")
                if organized
                else (".txt", ".xlsx", ".json")
            ):
                path = summaries / (
                    "10_summary" + report.stem.removeprefix("workflow-report") + suffix
                )
                if os.path.lexists(path):
                    raise ValueError("Choose a fresh summary location")
                destinations.add(str(path).casefold())
        for idx, dataset in enumerate(datasets):
            if cancelled():
                break
            ready = plan(
                document,
                Paths(source.parent, output, dataset, bool(journal)),
                destinations=destinations,
                **options,
            )

            if journal:
                journal.prepare(idx, ready)
            assets.extend(
                args["destination"] for _, _, args in ready if "destination" in args
            )
        for parent in {logroot, summaries, *(p.parent for p in assets)}:
            if parent.parent == output and parent.name in FOLDERS.values():
                if parent.is_symlink():
                    raise ValueError("Linked project directory")
                parent.mkdir(exist_ok=True)
        if journal and not cancelled():
            journal.begin()
        records = []
        stopped = False
        size = len(document["steps"])
        started(size)
        total = len(datasets) * size
        for index, dataset in enumerate(datasets):
            filename = (dataset or source).name

            def notify(position, step):
                operation = document["steps"][position]["operation"]
                progress(
                    index * size + position, total, filename, f"{step} ({operation})"
                )

            if stopped:
                steps = [
                    StepResult(item["id"], "skipped") for item in document["steps"]
                ]
            else:
                receipts = []
                try:
                    prepared = plan(
                        document,
                        Paths(source.parent, output, dataset, bool(journal)),
                        **options,
                    )
                    if journal:
                        journal.prepare(index, prepared)

                    def completed(i, r):
                        receipts.append(r)
                        observer(asdict(r))
                        if journal:
                            journal.complete(index, prepared[i], r)

                    steps = execute(
                        prepared, cancelled, notify, poll=cancelled, completed=completed
                    )
                except (OSError, ValueError):
                    # A file can disappear or be claimed after batch preflight.
                    steps = [
                        StepResult(item["id"], "skipped") for item in document["steps"]
                    ]
                    if receipts:
                        steps[: len(receipts)] = receipts
                        last = steps[len(receipts) - 1]
                        last.status = "failed"
                        last.error = "Checkpoint not confirmed. Preserve exports and restart in a fresh folder"
                    else:
                        steps[0] = StepResult(
                            steps[0].id,
                            "failed",
                            error="Files changed after validation",
                        )
            status = _status(steps)
            records.append(
                dict(file=filename, status=status, steps=[asdict(s) for s in steps])
            )
            stopped = (
                stopped
                or status == "cancelled"
                or (status == "failed" and not continue_on_error)
            )

        summary = Counter(success=0, failed=0, skipped=0, cancelled=0)
        summary.update(record["status"] for record in records)
        result = dict(summary=dict(summary), files=records)
        with _new_file(report) as stream:
            json.dump(result, stream, ensure_ascii=False, allow_nan=False, indent=2)
        if full:
            from .presets import summary as write_summary

            write_summary(
                document, records, source, monotonic() - start, output, report, assets
            )
        progress(total, total, "", "")
        if journal or organized:
            result["report"] = str(report.relative_to(output))
        return result
    finally:
        _RUNNING.release()
        if lock:
            lock.close()
