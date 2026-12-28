import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from survey_tools.census_global import catalogue_year
from survey_tools.census_recovery import verified
from survey_tools.geo_store import GeoError, NetworkError


class Recovery(unittest.TestCase):
    def test_outage_and_corruption(self):
        with TemporaryDirectory() as tmp, patch("survey_tools.census_recovery.transfer") as get:
            root = Path(tmp)/"cache"
            out = Path(tmp)/"raw"
            digest = hashlib.sha256(b"valid").hexdigest()

            def run():
                return verified("test",out,digest,lambda:None,128,root)

            get.side_effect = lambda url,path,*a,**k:path.write_bytes(b"valid")
            self.assertTrue(run()["cache_write"])
            out.unlink()
            get.side_effect = NetworkError("offline")
            self.assertEqual(run()["mode"],"verified-cache")
            self.assertEqual(out.read_bytes(),b"valid")
            out.unlink()
            get.side_effect = lambda url,path,*a,**k:path.write_bytes(b"bad update")
            self.assertEqual(run()["mode"],"verified-cache")
            self.assertEqual((root/digest).read_bytes(),b"valid")
            out.unlink()
            (root/digest).write_bytes(b"invalid")
            with self.assertRaises(GeoError):
                run()
            self.assertFalse(out.exists())

    def test_calendar_skips_plans(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"dates"
            path.write_text('<div class="row">'+''.join(
                f'<div class="col-md-2">{v}</div>' for v in ("Mexico","2010","March 2020","(March 2030)")))
            self.assertEqual(catalogue_year("MEX",path),2020)
            with self.assertRaises(ValueError):
                catalogue_year("JOR",path)
