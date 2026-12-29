import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from survey_tools.coverage_world import COUNTRIES, summary
from survey_tools.facility_sources import inactive, site
from survey_tools.health_validation import governorates, match_sites


class World(unittest.TestCase):
    def test_scope(self):
        self.assertEqual(len(set(COUNTRIES)),195)
        self.assertTrue({"PSE","VAT","SSD","EGY"} <= set(COUNTRIES))
        self.assertFalse({"TWN","PRI","GRL","HKG"} & set(COUNTRIES))

    def test_hospital_tag(self):
        with TemporaryDirectory() as d:
            p = Path(d)/"report.html"
            header = '<h1>Health Facilities of Test</h1><p class="ds-meta"><b>15</b> features &middot; OpenStreetMap 2025-01-02'
            tag = '<code>hospital</code> <span class="count">5</span>'
            p.write_text(header+'<tr><span class="col-name">building</span>'+tag+'</tr>')
            self.assertNotIn("osm_amenity_hospital",summary(p))
            p.write_text(header+'<tr><span class="col-name">amenity</span>'+tag+'</tr>')
            self.assertEqual(summary(p)["osm_amenity_hospital"],5)

    def test_matching(self):
        a = site("gov","Saint Test","hospital",29,30,"registry")
        b = site("osm","SAINT TEST","hospital",29.0005,30,"OSM HOT")
        c = dict(b,uid="other")
        self.assertEqual(match_sites([a,b],lambda:None)["suggested"]["gov"][0],"osm")
        self.assertEqual(match_sites([a,b,c],lambda:None)["ambiguous"],["gov"])
        self.assertEqual(match_sites([a,dict(b,lon=30)],lambda:None)["unmatched"],["gov"])
        self.assertTrue(inactive({"disused":"yes"}))
        self.assertFalse(inactive({"opening_hours":"Mo-Fr 08:00-16:00"}))

    def test_incomplete_region(self):
        with self.assertRaises(ValueError):
            governorates("\f"*100,{"year":2024})

    def test_archived_egypt(self):
        from survey_tools.health_validation import egypt
        audit = dict(references={},national={},receipts={})
        egypt(None,audit,lambda:None)
        totals = audit["national"]["capmas_hospitals"]
        self.assertEqual(totals["origin"],"bundled_snapshot")
        self.assertEqual(len(totals["governorates"]),27)
        for key in ("government","private"):
            self.assertEqual(sum(v[key] for v in totals["governorates"].values()),totals["sectors"][key]["hospitals"])
        self.assertEqual(totals["value"],1830)
        self.assertTrue(audit["receipts"]["CAPMAS hospitals"]["alternative"])
