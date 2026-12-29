import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from survey_tools.census_recovery import verified
from survey_tools.geo_store import GeoError
from survey_tools.publisher_routes import candidates, POLICIES, SC_INDEX, CAPMAS, EG_INDEX


class PublisherRoutes(unittest.TestCase):
    def test_capmas_edition(self):
        digest = next(k for k,v in POLICIES.items() if v[0]==EG_INDEX)
        path = "/Publication/Pdf/94ce008c-9a6e-4393-b6ce-ae789edb58be.pdf"
        for year in (2018,2020):
            page = json.dumps(dict(data=[dict(id=167,publicationDetail=dict(year=year,pdfUrl=path))]))
            self.assertEqual(candidates(digest,page),[CAPMAS+path] if year==2018 else [])

    def test_pinned_recovery(self):
        digest = hashlib.sha256(b"good").hexdigest()
        with TemporaryDirectory() as tmp, patch.dict(POLICIES,{digest:(SC_INDEX,r"/media/file\.xlsx")}):
            root = Path(tmp)
            path = root/"out"
            host = "www.scotlandscensus.gov.uk"
            links = ["https://other.example","http://"+host,"https://"+host+"@other.example",""]
            page = "".join(f'<a href="{base}/media/file.xlsx">' for base in links).encode()
            page += b'<a href="/media/file.xlsx?other">'
            self.assertEqual(candidates(digest,page),["https://"+host+"/media/file.xlsx"])

            def fetch(url,dest,*args,**kwargs):
                dest.write_bytes(page if url==SC_INDEX else b"bad" if url=="old" else payload)

            with patch("survey_tools.census_recovery.transfer",fetch):
                def attempt():
                    return verified("old",path,digest,lambda:None,100,root)["mode"]

                payload = b"wrong"
                self.assertRaises(GeoError,attempt)
                self.assertFalse(path.exists())
                payload = b"good"
                self.assertEqual(attempt(),"alternative")
                path.unlink()
                payload = b"wrong"
                self.assertEqual(attempt(),"verified-cache")
                self.assertEqual(path.read_bytes(),b"good")
