import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from survey_tools.health_validation import sectors, coverage, provenance, cms_release, cms_counts


class Validation(unittest.TestCase):
    def test_two_sectors(self):
        def page(name):
            return ("Total number of hospitals, beds in the "+name+" sector\nbeds hospitals\n"+
                    "\n".join(f"{y} 1 2 3 4 5 6 80 9 {y}" for y in range(2015,2025)))
        data = page("government")+"\f"+page("private")
        self.assertEqual(sectors(data,2024)["value"],18)
        for bad in (data.replace("private","other"), data.replace("80 9","8 9"),data+data):
            with self.assertRaises(ValueError):
                sectors(bad,2024)

    def test_crosswalk(self):
        with TemporaryDirectory() as d:
            p = Path(d)/"ids.csv"
            p.write_text("iso,area,official_id,uid\nEGY,A,1,a\nEGY,A,2,\n")
            self.assertEqual(coverage(p,"EGY",{"A":{"a"}},lambda:None)["pct"],50)
            for extra in ("EGY,A,3,a","EGY,A,1,","EGY,B,3,a","EGY,A,3,b","USA,A,4,"):
                with self.assertRaises(ValueError):
                    q = Path(d)/"bad.csv"
                    q.write_text(p.read_text()+extra+"\n")
                    coverage(q,"EGY",{"A":{"a"}},lambda:None)

    def test_mirrors(self):
        r = provenance(dict(receipts={"OSM HOT":{},"OSM Healthsites":{}},
                            reference=dict(rows=[dict(source="Test",family="OSM",license="unknown")])))
        self.assertEqual(len(r["shared_or_related"][0]),3)
        self.assertFalse(r["declared_licenses"][0]["recognized"])

    def test_cms(self):
        with TemporaryDirectory() as d:
            p = Path(d)/"meta.json"
            p.write_text(json.dumps(dict(identifier="xubh-q36u",title="Hospital General Information",
                released="2020-01-01",distribution=[dict(mediaType="text/csv",downloadURL="https://example.org/x")])))
            with self.assertRaises(ValueError):
                cms_release(p)
            p.write_text("Facility ID,State,Hospital Type\n000001,NY,Acute\n")
            self.assertEqual(cms_counts(p)["by_state"],{"NY":1})
            p.write_text(p.read_text()+"000001,NY,Acute\n")
            with self.assertRaises(ValueError):
                cms_counts(p)
