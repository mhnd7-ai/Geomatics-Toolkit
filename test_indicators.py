from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from survey_tools.indicators import read, select


class IndicatorsTest(unittest.TestCase):
    scope = ["EGY", 1, 2017]
    codes = {"01", "02"}

    def candidate(self, **updates):
        row = dict(scope=self.scope, publisher="Test", reference="QA", kind="official",
                   unit="sites", measure="count", values={"01": 0, "02": 7})
        return dict(row, **updates)

    def run_selection(self, sources, partial=False, measure="count"):
        item = dict(id="sites", domain="health", unit="sites", measure=measure, sources=sources)
        return select(dict(indicators=[item]), self.scope, self.codes, partial)

    def test_priority_and_rejection(self):
        rows = [self.candidate(kind="other"), self.candidate(unit="people"), self.candidate()]
        values, audit = self.run_selection(rows)
        self.assertEqual(audit["sites"]["selected"], 2)
        self.assertEqual(audit["sites"]["rejected"][0]["index"], 1)
        self.assertEqual(values["sites"]["01"], 0)

    def test_missing_not_zero(self):
        rows = [self.candidate(values={"01": None, "02": 0})]
        self.assertRaises(ValueError, self.run_selection, rows)
        values, audit = self.run_selection(rows, True)
        self.assertEqual(values["sites"], {"02": 0})
        self.assertEqual(audit["sites"]["missing"], ["01"])

    def test_mismatch(self):
        for scope in (["USA",1,2017], ["EGY",2,2017], ["EGY",1,2020], ["EGY",True,2017]):
            self.assertRaises(ValueError,self.run_selection,[self.candidate(scope=scope)])
        self.assertRaises(ValueError,self.run_selection,[self.candidate(values={"1":3})],True)

    def test_values(self):
        for v in (-1, 0.2, True, "1", float("inf"), float("nan"), 2**53):
            self.assertRaises(ValueError,self.run_selection,[self.candidate(values={"01":v})],True)
        row = self.candidate(measure="percent",values={"01":101})
        self.assertRaises(ValueError,self.run_selection,[row],True,"percent")
        row = self.candidate(measure="number",values={"01":-2.5})
        self.assertEqual(self.run_selection([row],True,"number")[0]["sites"]["01"],-2.5)

    def test_duplicate_keys(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/"data.json"
            path.write_text('{"values":{"01":1,"01":2}}')
            self.assertRaises(ValueError, read, path)
