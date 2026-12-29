"""Explicit non-destructive survey triage using the strict parser's rules."""

import csv
import json
from .survey_records import parse_record
from .pages import collection


def diagnose(source, destination, mode, check):
    if mode not in ("preview", "quarantine"):
        raise ValueError("Unknown diagnostic mode")
    seen = set()
    rejected = 0
    with (
        collection(destination, check) as folder,
        source.open(encoding="utf-8-sig", newline="") as stream,
        (folder / "diagnostics.jsonl").open("w", encoding="utf8") as log,
    ):
        reader = csv.DictReader(stream, strict=True)
        fields = reader.fieldnames or []
        if (
            not {"point_number", "easting", "northing", "elevation"} <= set(fields)
            or len(set(fields)) != len(fields)
            or any(not name.strip() for name in fields)
        ):
            raise ValueError("Invalid survey headers")
        from contextlib import ExitStack

        with ExitStack() as stack:
            if mode == "quarantine":
                valid = csv.DictWriter(
                    stack.enter_context(
                        (folder / "valid.csv").open(
                            "w", encoding="utf-8-sig", newline=""
                        )
                    ),
                    fields,
                )
                valid.writeheader()
            for row in reader:
                check()
                try:
                    number, _ = parse_record(row, reader.line_num, 0, seen, False, True)
                except ValueError as exc:
                    rejected += 1
                    print(
                        json.dumps(
                            dict(line=reader.line_num, reason=str(exc), values=row),
                            ensure_ascii=False,
                        ),
                        file=log,
                    )
                else:
                    seen.add(number)
                    if mode == "quarantine":
                        valid.writerow(row)
            if not seen and mode == "quarantine":
                (folder / "EMPTY.txt").write_text(
                    "No valid observations", encoding="ascii"
                )
    return {}, dict(valid=len(seen), rejected=rejected)
