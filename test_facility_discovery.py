import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from survey_tools.facility_discovery import catalogue, malaysia, report_url, summary


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "sample"

    def test_country_and_sector(self):
        header = ('<h1>Education Facilities of Egypt</h1><p class="ds-meta"><b>17</b> features'
                  ' &middot; OpenStreetMap 2025-02-14 /dataset/hotosm_egy_health_facilities"')
        tags = 'class="col-name">amenity</span><code>school</code> <span class="count">13</span>'
        self.path.write_text(header + tags)
        self.assertEqual(summary(self.path, "EGY"), dict(osm_amenity_school=13,
                         osm_education_features=17, osm_education_date="2025-02-14"))
        for iso in ("BRA", None):
            with self.assertRaises(ValueError):
                summary(self.path, iso)
        self.path.write_text(header + tags.replace("13", "18"))
        with self.assertRaises(ValueError):
            summary(self.path, "EGY")
        self.path.write_text(header)
        self.assertNotIn("osm_amenity_school", summary(self.path, "EGY"))

    def test_catalogue_trust(self):
        item = dict(name="hotosm_egy_education_facilities", organization=dict(name="hot"),
                    groups=[dict(name="egy")], dataset_source=" =1+1",
                    resources=[dict(format="HTML", url=report_url("EGY"))])
        def parse(n=1):
            self.path.write_text(json.dumps(dict(success=True, result=dict(count=n, results=[item]))))
            return catalogue(self.path, "education")
        self.assertEqual(parse()[0]["declared_source"], "'=1+1")
        with self.assertRaises(ValueError):
            parse(2)
        item["resources"][0]["url"] = report_url("USA")
        self.assertEqual(parse(), [])
        item.update(name="schools", archived=True)
        self.assertEqual(parse()[0]["status"], "archive_review")
        item.update(private=True)
        self.assertEqual(parse(), [])

    def test_reconcile_government_schools(self):
        rows = ["state,district,stage,type,date,schools"]
        for stage, name in [("primary","Rendah"), ("secondary","Menengah")]:
            def row(state, area, count):
                return f"{state},{area},{stage},Sekolah {name} Kerajaan,2024-01-01,{count}"
            rows.append(row("Malaysia", "All Districts", 16))
            for i in range(16):
                rows.extend((row(i, "All Districts", 1), row(i, "A", 1)))
        self.path.write_text("\n".join(rows))
        self.assertEqual(len(malaysia(self.path)), 66)
        for invalid in (rows + rows[-1:], rows[:-1], [rows[0], rows[1][:-2]+"15"] + rows[2:]):
            self.path.write_text("\n".join(invalid))
            with self.assertRaises(ValueError):
                malaysia(self.path)
