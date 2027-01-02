import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from survey_tools.coverage_world import COUNTRIES, OFFICES, INDIRECT, summary
from survey_tools.coverage_expansion import assess, ambulance, brazil, indian_public, european_hospitals
from survey_tools.facility_sources import site, deduplicate
from survey_tools.health_validation import match_sites


class Expansion(unittest.TestCase):
    def test_age(self):
        self.assertTrue(all(c in OFFICES or c in INDIRECT for c in COUNTRIES))
        row = {}
        assess(row,2026)
        self.assertIsNone(row["freshness_pct"])
        row.update(doctors=0,doctors_year=2021,doctors_source="test",hospitals=3,hospitals_year=2016,hospitals_source="test")
        assess(row,2026)
        self.assertEqual((row["recent_of_6"],row["older_than_5y"],row["freshness_pct"]),(1,"hospitals",50))

    def test_alias(self):
        a = site("a","مُستشفى الأمل","hospital",29,30,"register")
        b = dict(site("b","Hope","hospital",29,30,"OSM HOT"),aliases=["مستشفى الامل"])
        self.assertEqual(match_sites([a,b],lambda:None)["suggested"]["a"][0],"b")
        a.update(address="3 Main")
        b.update(address="8 Main",name=a["name"])
        self.assertTrue(match_sites([a,b],lambda:None)["address_conflicts"])
        self.assertEqual(len(deduplicate([a,b],lambda:None)[0]),2)

    def test_scope(self):
        with TemporaryDirectory() as folder:
            p = Path(folder)/"data"
            p.write_text('{"exceededTransferLimit":true}')
            with self.assertRaises(ValueError):
                ambulance(p)
            p.write_text("[]")
            with self.assertRaises(ValueError):
                brazil(p)
            p.write_text("<html>no data</html>")
            with self.assertRaises(ValueError):
                european_hospitals(p)
            with self.assertRaises(ValueError):
                indian_public("Total 8")
            p.write_text('<h1>Health Facilities of Sample</h1><p class="ds-meta"><b>12</b> features &middot; OpenStreetMap 2025-01-02'
                         '<tr><span class="col-name">emergency</span><code>ambulance_station</code> <span class="count">2</span></tr>'
                         '<tr><span class="col-name">healthcare</span><code>laboratory</code> <span class="count">3</span></tr>')
            data = summary(p)
            self.assertEqual(data["osm_emergency_ambulance_station"],2)
            self.assertEqual(data["osm_healthcare_laboratory"],3)
            self.assertNotIn("osm_amenity_clinic",data)
