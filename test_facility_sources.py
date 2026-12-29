import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from survey_tools.facility_sources import bulletin, deduplicate, government, locate, ministry, site


class Facilities(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/"input"

    def test_priority(self):
        first = site("reg:1","Central","hospital",30,31,"official")
        other = site("osm:2"," CENTRAL ","hospital",30.0001,31,"OSM")
        rows = [first,first,other,dict(other,uid="3",category="clinic"),
                dict(other,uid="4",lon=30.1),dict(other,uid="5",name="")]
        kept,merged = deduplicate(rows,lambda:None)
        self.assertEqual(kept,[first]+rows[3:])
        self.assertEqual([m["kept"] for m in merged],["reg:1"]*2)
        with self.assertRaises(ValueError):
            deduplicate([first,dict(first,lat=32)],lambda:None)

    def test_bad_coordinates(self):
        for lon,lat in [(0,0),(181,50),(2,float("nan"))]:
            with self.assertRaises(ValueError):
                site("x","test","hospital",lon,lat,"test")

    def test_directory(self):
        self.path.write_text("<tr><td>a</td><td>b</td><td>مستشفى</td><td>123</td><td>x</td></tr>",encoding="utf8")
        self.assertEqual(ministry(self.path)["directory"][0][-1],"مستشفى")
        self.path.write_text("<html>error</html>")
        with self.assertRaises(ValueError):
            ministry(self.path)

    def test_catalogue(self):
        detail = dict(year=2024,pdfUrl="/Publication/Pdf/"+"a"*36+".pdf")
        data = dict(page=dict(totalPages=1,totalCount=1),data=[
            dict(id=42,name="إحصاءات الخدمات الصحية",publicationDetail=detail)])
        self.path.write_text(json.dumps(data))
        self.assertEqual(bulletin(self.path)["year"],2024)
        detail["year"] = 2024.3
        self.path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            bulletin(self.path)

    def test_untrusted(self):
        self.path.write_text(json.dumps(dict(result=dict(organization=dict(name="hot"),
            groups=[dict(name="egy")],resources=[dict(format="GeoJSON",url="https://example.org/")])))
            )
        for iso in ["EGY","RWA"]:
            with self.assertRaises(ValueError):
                locate(self.path,iso,False)
        with self.assertRaises(ValueError):
            government(self.path,"CAN",lambda:None)

    def test_signed_redirect(self):
        from urllib.request import Request
        from survey_tools.geo_store import Redirect, GeoError
        item = "a"*36+"/egypt.geojson"
        url = "https://data.humdata.org/dataset/"+"b"*36+"/resource/"+item
        url = url.replace("/egypt.geojson","/download/egypt.geojson")
        dest = "https://s3.us-east-1.amazonaws.com/hdx-production-filestore/resources/"+item+"?signature=test"
        def follow(target):
            return Redirect().redirect_request(Request(url),None,302,"",{},target)
        self.assertEqual(follow(dest).full_url,dest)
        with self.assertRaises(GeoError):
            follow(dest.replace("egypt","other"))
