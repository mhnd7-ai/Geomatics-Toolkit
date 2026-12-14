import csv
from pathlib import Path
import tempfile
import unittest

from field_exchange import audit_gga, export_control, reduce_shots

EXAMPLES = Path(__file__).parent / "examples"


class FieldExchangeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.output = Path(temp.name) / "out.csv"

    def records(self):
        with self.output.open(newline="") as stream:
            return list(csv.reader(stream))

    def test_gcp_formats(self):
        for metashape in (True, False):
            self.assertEqual(export_control(EXAMPLES / "survey_points.csv", self.output, metashape), 3)
            output = self.records()
            if metashape:
                self.assertEqual(output.pop(0), ["label", "easting", "northing", "elevation"])
            self.assertEqual(output[0], ["101", "777000.125", "3456000.5", "12.75"])
            self.assertEqual(output[-1][-1], "-0.25")
            self.output.unlink()

    def test_shot_reduction(self):
        self.assertEqual(reduce_shots(EXAMPLES / "total_station_shots.csv", self.output), 2)
        _, first, second = self.records()
        self.assertEqual(list(map(float, first[1:])), [1050, 2000, 9.5])
        self.assertAlmostEqual(float(second[2]), 2017.320508, places=6)
        self.assertAlmostEqual(float(second[3]), 20)

    def test_gga_quality_and_bad_checksum(self):
        source = self.output.with_suffix(".nmea")
        sample = (EXAMPLES / "gnss_quality.nmea").read_text()
        source.write_text(sample + sample.splitlines()[0].split("*")[0] + "*FF\n")
        self.assertEqual(audit_gga(source, self.output), 4)
        records = self.records()[1:]
        self.assertEqual([r[-1] for r in records], ["rtk_fixed", "rtk_float", "no_fix", "checksum_error"])
        self.assertEqual(list(map(float, records[0][5:8])), [30.044, 31.2357, 15.25])
        self.assertEqual(records[-1][5:8], ["", "", ""])

    def test_gga_rejects_invalid_time_with_valid_checksum(self):
        from functools import reduce
        from operator import xor
        source = self.output.with_suffix(".nmea")
        sample = (EXAMPLES / "gnss_quality.nmea").read_text()
        body = sample.split("*")[0][1:].replace("120001.00", "256199")
        source.write_text(f"${body}*{reduce(xor, body.encode()):02X}\n" + sample)
        self.assertEqual(audit_gga(source, self.output), 4)
        self.assertEqual(self.records()[1][-1], "invalid_record")

    def test_gga_continues_after_non_ascii_input(self):
        source = self.output.with_suffix(".nmea")
        sample = (EXAMPLES / "gnss_quality.nmea").read_bytes()
        source.write_bytes(b"$GNRMC,\xff\r\n$GNGGA,\xff\r\n" + sample)
        self.assertEqual(audit_gga(source, self.output), 4)
        rows = self.records()[1:]
        self.assertEqual(rows[0], ["2"] + [""] * 7 + ["decode_error"])
        self.assertEqual([row[-1] for row in rows[1:]], ["rtk_fixed", "rtk_float", "no_fix"])

    def test_invalid_source_and_existing_destination(self):
        sample = self.output.with_suffix(".txt")
        sample.write_text("no observations\n")
        with self.assertRaises(ValueError):
            audit_gga(sample, self.output)
        self.assertFalse(self.output.exists())
        self.output.write_text("keep")
        with self.assertRaises(FileExistsError):
            export_control(EXAMPLES / "survey_points.csv", self.output)
        self.assertEqual(self.output.read_text(), "keep")
