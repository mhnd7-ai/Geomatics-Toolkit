"""Compile a project into ordinary v1 operations. No execution here."""

from pathlib import Path

FILES = {
    "A": "survey_points.csv",
    "B": "neighborhood_services.gpkg",
    "C": "qgis_field_practice.gpkg",
    "D": "survey_points.csv",
}


def preset(
    kind,
    source=None,
    second=None,
    epsg=32635,
    target=4326,
    language="ar",
    datum="Synthetic benchmark",
    horizontal=0.03,
    vertical=0.02,
    repair=False,
    maps=True,
    grid=False,
    dpi=96,
    project="Lab",
    extras=True,
    areas="neighborhoods",
    services="schools",
    parcel="parcel",
    population="population",
    district="district",
    stop="errors",
    near=0,
):
    steps = []

    def add(sid, operation, **params):
        steps.append(dict(id=sid, operation=operation, params=params))
        return dict(step=sid, output="layer")

    def inspect(sid, layer, **opts):
        return add(
            sid,
            "inspect_data",
            layer=layer,
            destination="01_" + sid,
            options=dict(language=language, stop=stop, **opts),
        )

    def report(sid, layer, report_type, **settings):
        return add(
            sid,
            "layer_report",
            layer=layer,
            destination="07_" + sid,
            options=dict(type=report_type, **settings, **style),
        )

    def deliver(layer):
        if extras:
            add("package", "export_gpkg", layer=layer, destination="03_result.gpkg")
            add("table", "export_csv", layer=layer, destination="04_result.csv")

    source = source or FILES[kind]
    style = dict(
        language=language, maps=maps, grid=grid, overview=True, dpi=dpi, project=project
    )
    if kind in ("A", "D"):
        raw = add("full_" + kind, "project_xyz", source=source, epsg=epsg)
        rules = dict(
            id="point_number",
            geometry="point",
            units="m",
            vertical=datum,
            near=near,
            required=["elevation"],
        )
        verified = inspect("survey", raw, **rules)
        if kind == "A":
            preview = add(
                "preview",
                "clean",
                layer=verified,
                destination="01_preview",
                options=dict(mode="preview", language=language),
            )
            clean = add(
                "clean",
                "clean",
                layer=preview,
                destination="02_clean",
                options=dict(mode="safe", language=language, maps=maps),
            )
            checked = inspect("recheck", clean, **rules)
            transformed = add("transform", "transform", layer=checked, epsg=target)
            result = inspect(
                "target", transformed, expected_crs=f"EPSG:{target}", geometry="point"
            )
            report("quality", checked, "quality", label="point_number")
            report("coordinates", result, "coordinates", label="point_number")
            deliver(result)
        else:
            second = second or "revisit_points.csv"
            observed = add("second", "project_xyz", source=second, epsg=epsg)
            latest = inspect("revisit", observed, **rules)
            add(
                "delta",
                "project_compare",
                reference=source,
                observed=second,
                epsg=epsg,
                vertical_datum=datum,
                horizontal_m=horizontal,
                vertical_m=vertical,
            )
            rows = dict(step="delta", output="rows")
            add(
                "comparison",
                "mapped_comparison",
                layer=latest,
                rows=rows,
                destination="07_comparison",
                options=dict(type="comparison", **style),
            )
            if extras:
                add(
                    "changes",
                    "write_csv",
                    rows=rows,
                    destination="04_displacements.csv",
                )
    elif kind == "B":
        raw = add("full_B", "load_layer", source=source, name=areas)
        checked = inspect(
            "neighborhoods",
            raw,
            geometry="polygon",
            overlaps=True,
            required=[district],
            population=population,
        )
        schools = add("schools", "load_layer", source=second or source, name=services)
        valid = add(
            "assign",
            "inspect_coverage",
            layer=schools,
            areas=checked,
            destination="01_assign",
            options=dict(stop=stop, geometry="point", language=language),
        )
        counts = add("counts", "count_services", areas=checked, services=valid)
        stats = add(
            "stats",
            "indicators",
            layer=counts,
            population=population,
            count="service_count",
        )
        report("population", stats, "population", label=district, theme="population")
        add(
            "distribution",
            "service_report",
            layer=stats,
            services=valid,
            destination="07_schools",
            options=dict(type="population", label=district, **style),
        )
        if maps:
            add(
                "atlas",
                "atlas",
                areas=checked,
                services=valid,
                name=district,
                population=population,
                destination="06_atlas",
                options=dict(language=language, dpi=dpi, filter=True),
            )
        deliver(stats)
    elif kind == "C":
        raw = add("full_C", "load_layer", source=source, name=parcel)
        preview = add(
            "preview",
            "clean",
            layer=raw,
            destination="01_preview",
            options=dict(mode="preview", repair=repair, language=language),
        )
        clean = add(
            "clean",
            "clean",
            layer=preview,
            destination="02_clean",
            options=dict(
                mode="advanced" if repair else "safe",
                approved=repair,
                repair=repair,
                maps=maps,
                language=language,
            ),
        )
        checked = inspect(
            "parcels", clean, geometry="polygon", overlaps=True, units="m"
        )
        measured = add("measure", "measure", layer=checked)
        report("parcel", measured, "area")
        add(
            "corners",
            "corners",
            layer=checked,
            destination="04_corners",
            options=dict(type="area", language=language),
        )
        deliver(measured)
    else:
        raise ValueError("Unknown preset")
    return dict(version=1, steps=steps)


def summary(document, records, source, elapsed, output, report, paths):
    from .workflow import _new_file
    from datetime import datetime
    from collections import Counter
    from .excel import workbook
    from .publication import publish
    from tempfile import TemporaryDirectory
    import json

    findings = issue_totals(document, records, paths)
    steps = [step for record in records for step in record["steps"]]
    counts = Counter()
    for step in steps:
        counts.update({k: v for k, v in step["counts"].items() if type(v) is int})
    totals = Counter(s["status"] for s in steps)
    data = dict(
        workflow=source.stem,
        time=datetime.now().astimezone().isoformat(timespec="seconds"),
        seconds=round(elapsed, 3),
        datasets=len(records),
        operations=dict(totals),
        status="success" if totals["success"] == len(steps) else "incomplete",
        **findings,
        references=sorted(
            {s["counts"]["crs"] for s in steps if s["counts"].get("crs")}
        ),
        inputs_per_run=sum("source" in step["params"] for step in document["steps"]),
        review_flags=counts["review"],
        units="SI measurements; coordinates in layer units",
        assets=[str(p.relative_to(output)) for p in paths if p.exists()],
        log=report.name,
    )
    stem = output / ("10_summary" + report.stem.removeprefix("workflow-report"))
    with _new_file(stem.with_suffix(".json")) as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    with _new_file(stem.with_suffix(".txt")) as f:
        for k, v in data.items():
            print(k, "—", v, file=f)
    with TemporaryDirectory(dir=output) as tmp:
        path = Path(tmp) / "run.xlsx"
        with workbook(
            path,
            ["step", "status", "seconds", "error"],
            {k: v for k, v in data.items() if k not in ("assets", "workflow")},
        ) as append:
            for s in steps:
                append([s["id"], s["status"], s["duration_s"], s["error"]])
            append.sheet("Statistics", ["Metric", "Value"])
            for k, v in findings.items():
                append([k, v])
            if totals["failed"]:
                append.sheet("Errors", ["Step", "Reason"])
                for s in steps:
                    if s["status"] == "failed":
                        append([s["id"], s["error"]])
        publish(path, stem.with_suffix(".xlsx"))


def issue_totals(document, records, paths):
    """Trace stable record order through row-preserving project operations."""
    import csv

    folders = iter(paths)
    seen = set()
    unresolved = {}
    auto = set()
    manual = set()
    introduced = set()
    occurrences = 0
    for index, record in enumerate(records):
        origins = {}
        cleaned = set()
        for node, result in zip(document["steps"], record["steps"]):
            params = node["params"]
            root = origins.get(params.get("layer", {}).get("step"), node["id"])
            origins[node["id"]] = root
            if "destination" not in params:
                continue
            folder = next(folders, None)
            if (
                not folder
                or result["status"] not in ("success", "failed")
                or node["operation"]
                not in ("clean", "inspect_data", "inspect_coverage")
            ):
                continue
            report = folder / "report.csv"
            if not report.is_file():
                continue
            with report.open(encoding="utf-8-sig", newline="") as stream:
                for row in csv.DictReader(stream):
                    code = row["category"]
                    if code == "checked":
                        continue
                    occurrences += 1
                    pair = row["original"] if code in ("near", "overlap") else ""
                    key = (index, root, row["record"], code, row["field"], pair)
                    if root in cleaned and key not in seen:
                        introduced.add(key)
                    seen.add(key)
                    if (
                        row["action"] in ("manual", "auto")
                        and result["status"] == "success"
                    ):
                        (manual if row["action"] == "manual" else auto).add(key)
                        unresolved.pop(key, None)
                    else:
                        unresolved[key] = row["severity"]
            if (
                node["operation"] == "clean"
                and params["options"].get("mode", "preview") != "preview"
            ):
                cleaned.add(root)
    return dict(
        issues=len(seen),
        occurrences=occurrences,
        corrections=len(auto | manual),
        automatic=len(auto),
        manual=len(manual),
        unresolved=len(unresolved),
        introduced=len(introduced),
        warnings=sum(v == "Warning" for v in unresolved.values()),
    )
