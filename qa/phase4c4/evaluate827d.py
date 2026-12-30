"""Run inside QGIS with surveytools registered. Only aggregate evidence leaves temp."""

import hashlib
import json
import tempfile
from collections import Counter
from pathlib import Path

import processing
from qgis.core import Qgis

from survey_tools.facility_ai import Centroids, normalize, tokens


def evaluate(rows, region=None):
    named = [r for r in rows if normalize(r["name"])]
    if region:
        test = [r for r in named if r.get("region") == region]
    else:
        test = [
            r
            for r in named
            if int(hashlib.sha256(normalize(r["name"]).encode()).hexdigest(), 16) % 5
            == 0
        ]
    hidden = {tuple(tokens(r["name"])) for r in test}
    original = {normalize(r["name"]) for r in test}
    train = [
        r
        for r in named
        if normalize(r["name"]) not in original
        and tuple(tokens(r["name"])) not in hidden
    ]
    model = Centroids(train, lambda: None)
    matrix = Counter()
    for row in test:
        prediction = model.predict(row["name"])
        matrix[
            row["category"], prediction["suggestion"] if prediction else "abstain"
        ] += 1
    return {
        "named": len(named),
        "test": len(test),
        "suggested": sum(n for (_, b), n in matrix.items() if b != "abstain"),
        "agree": sum(n for (a, b), n in matrix.items() if a == b),
        "reference_to_prediction": {
            a + " -> " + b: n for (a, b), n in sorted(matrix.items())
        },
    }


def run():
    result = {"qgis": Qgis.QGIS_VERSION, "countries": {}}
    with tempfile.TemporaryDirectory() as folder:
        for iso in ("DJI", "LKA", "ZAF", "ETH", "EGY"):
            outputs = []
            for offline in (False, True):
                out = processing.run(
                    "surveytools:facility_review",
                    {
                        "ISO": iso,
                        "MODE": 2 if iso == "EGY" else 3,
                        "OFFLINE": offline,
                        "OUTPUT": str(Path(folder) / (iso + str(offline))),
                    },
                )
                outputs.append(
                    hashlib.sha256(Path(out["SITES"]).read_bytes()).hexdigest()
                )
            assert outputs[0] == outputs[1]
            report = json.loads(Path(out["JSON"]).read_bytes())
            rows = [
                f["properties"]
                for f in json.loads(Path(out["SITES"]).read_bytes())["features"]
            ]
            assert len(rows) + len(report["merged"]) == report["inputs"]
            summary = {
                "inputs": report["inputs"],
                "merged": len(report["merged"]),
                "retained": len(rows),
                "review_pairs": len(report["review"]),
                "offline_equal": True,
                "sources": report["receipts"],
                "failures": report["failures"],
                "skipped_invalid_locations": report.get("skipped_invalid_locations", 0),
                "by_name": evaluate(rows),
            }
            if iso == "ETH":
                summary["held_out_region_ET03"] = evaluate(rows, "ET03")
            result["countries"][iso] = summary
            print(
                iso,
                summary["inputs"],
                summary["merged"],
                summary["review_pairs"],
                flush=True,
            )
    return result


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
