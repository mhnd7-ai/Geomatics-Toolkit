"""Actual packaged Processing algorithm with retained observations and OGR fixtures."""

import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from osgeo import ogr
from qgis.core import Qgis, QgsProcessingContext, QgsProcessingFeedback
from qgis.PyQt.QtGui import QFont, QImage, QPainter, QPdfWriter

from survey_tools.hospital_algorithm import HospitalExtract, HospitalReview


def verify_extraction():
    def process(path, iso, **settings):
        alg = HospitalExtract()
        alg.initAlgorithm()
        out = path.parent / (path.name + "-review")
        result, ok = alg.run(
            {
                "INPUT": str(path),
                "ISO3": iso,
                "SOURCE": "QA offline",
                "OUTPUT": str(out),
                **settings,
            },
            QgsProcessingContext(),
            QgsProcessingFeedback(),
        )
        assert ok and result["OUTPUT"] == str(out)
        return [
            json.loads(x)
            for x in (out / "review.jsonl").read_text(encoding="utf8").splitlines()
        ]

    base = (
        Path(__file__).resolve().parents[2]
        / "docs/phase4/hospitalC/matrix/hospitals.csv"
    )
    with TemporaryDirectory() as tmp, base.open(encoding="utf-8-sig") as source:
        root = Path(tmp)
        records = {r["iso3"]: r for r in csv.DictReader(source)}
        for iso in ("EGY", "JPN", "DEU", "USA", "BRA", "AUS", "BLZ", "MYS"):
            record = records[iso]
            path = root / (iso + ".csv")
            path.write_text(
                "ISO3,Year,Hospitals\n"
                + ",".join(record[k] for k in ("iso3", "year", "hospitals")),
                encoding="utf8",
            )
            (row,) = process(path, iso)
            assert (
                row["value"] == int(record["hospitals"])
                and row["year"] == int(record["year"])
                and row["review"] == "required"
            )
        # Local image-only PDF with two CAPMAS values. The layout is synthetic.
        scan = root / "image.pdf"
        image = QImage(1200, 1600, QImage.Format_RGB32)
        image.fill(0xFFFFFFFF)
        painter = QPainter(image)
        font = QFont("DejaVu Sans")
        font.setPixelSize(44)
        painter.setFont(font)
        for y, (area, total) in enumerate(
            [("City", "Hospitals"), ("Alexandria", "137"), ("Cairo", "371")], 1
        ):
            painter.drawText(80, y * 90, area)
            painter.drawText(600, y * 90, total)
        painter.end()
        writer = QPdfWriter(str(scan))
        writer.setResolution(150)
        painter = QPainter(writer)
        painter.drawImage(0, 0, image)
        painter.end()
        del writer
        readings = process(scan, "EGY", YEAR="2024", COLUMN="1/1")
        assert all(
            r["method"].startswith("ocr-") and r["review"] == "required"
            for r in readings
        )
        assert {("Cairo", 371), ("Alexandria", 137)} <= {
            (r["area"], r["value"]) for r in readings
        }, readings
        assert (root / "image.pdf-review" / "comparison.jsonl").stat().st_size
        print("Hospital-C offline image-only PDF OCR passed", flush=True)
        review = HospitalReview()
        review.initAlgorithm()
        site = {
            "uid": "x",
            "provider": "QA",
            "iso3": "EGY",
            "facility_id": "01",
            "issuer": "QA",
            "site_identifier": True,
            "lon": 30,
            "lat": 30,
        }
        payload = root / "test.json"
        payload.write_text(
            json.dumps(
                {
                    "sites": [site, dict(site, uid="y")],
                    "observations": [
                        {
                            "uid": "z",
                            "source": "QA",
                            "license": "test",
                            "date": "2024",
                            "kind": "imagery",
                            "lon": 30,
                            "lat": 30,
                        }
                    ],
                }
            )
        )
        dest = root / "result"
        _, ok = review.run(
            {"INPUT": str(payload), "OUTPUT": str(dest)},
            QgsProcessingContext(),
            QgsProcessingFeedback(),
        )
        assert ok
        report = json.loads((dest / "review.json").read_text())
        assert report["retained"] == ["x"] and report["levels"]["official"] is None
        assert len((dest / "spatial.jsonl").read_text().splitlines()) == 2
        for kind, driver in [("gpkg", "GPKG"), ("shp", "ESRI Shapefile")]:
            path = root / ("areas." + kind)
            ds = ogr.GetDriverByName(driver).CreateDataSource(str(path))
            layer = ds.CreateLayer("areas", geom_type=ogr.wkbPoint)
            for key in ["Area", "Year", "Hospitals"]:
                layer.CreateField(ogr.FieldDefn(key, ogr.OFTString))
            for city, n in [("Alexandria", 137), ("Cairo", 371)]:
                f = ogr.Feature(layer.GetLayerDefn())
                f.SetField("Area", city)
                f.SetField("Year", "2024")
                f.SetField("Hospitals", str(n))
                assert layer.CreateFeature(f) == 0
                f = None
            layer = ds = None
            assert {x["area"]: x["value"] for x in process(path, "EGY")} == {
                "Cairo": 371,
                "Alexandria": 137,
            }
    print(
        "Hospital-C",
        Qgis.QGIS_VERSION,
        "8 national CSV, Cairo and Alexandria GPKG/SHP offline passed",
        flush=True,
    )
