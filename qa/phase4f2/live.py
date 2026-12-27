"""Fresh named urban probes plus administrative grouped exports."""
from pathlib import Path
from tempfile import TemporaryDirectory
from runpy import run_path
from qgis.core import QgsApplication, QgsVectorLayer

def administrative(root):
    from survey_tools.globe_data import archive, fields, record
    from survey_tools.geo_catalog import REGIONS
    from survey_tools.globe_window import Dialog
    from survey_tools.globe_prepare import execute_groups
    from survey_tools.geo_store import filehash

    def check(*args):
        pass

    d = Dialog(None, False, root / "administrative")
    try:
        d.offline.setChecked(False)
        c = d.cache()
        selected = {}
        wanted = {"EGY", "JPN", "AUS", "DEU", "BRA", "MEX"}
        with archive(c, REGIONS, check, check) as (layer, receipt):
            for feature in layer.getFeatures():
                v = fields(feature)
                iso = v.get("adm0_a3")
                if iso not in wanted or iso in selected or not v.get("name"):
                    continue
                r = record(feature.geometry(), "ne", iso, 1, receipt["sha256"],
                           v["adm1_code"], v["name"], url=REGIONS)
                if not r["invalid"]:
                    selected[iso] = r
                if len(selected) == len(wanted):
                    break
            del layer
        assert set(selected) == wanted, selected.keys()
        rows = list(selected.values())
        d.set_entries(rows)
        d.set_rows(rows)
        d.offline.setChecked(True)
        d.dissolve.setChecked(False)
        for mode in (1, 2, 3):
            dest = root / str(mode)
            opts = dict(d.options(), partition=mode, input="", conditions=[])
            results = execute_groups(d.cache(), check, check, rows, opts, dest)
            assert len(results) == (1 if mode == 2 else 6)
            seen = set()
            for part in results:
                path = dest / part["group"] / "coverage/data.gpkg"
                assert filehash(path, check) == part["sha256"]
                layer = QgsVectorLayer(str(path), "verify", "ogr")
                assert layer.isValid() and layer.featureCount() == len(part["regions"])
                seen.update((str(f["country"]), str(f["code"])) for f in layer.getFeatures())
                del layer
            assert seen == {(r["iso"], r["id"]) for r in rows}
            print("F2 ADM1", mode, len(results), [(r["iso"], r["name"]) for r in rows], flush=True)
    finally:
        d.close()
        d.dispose()
        d.deleteLater()


if __name__ == "__main__":
    from urllib.request import OpenerDirector
    from urllib.parse import urlsplit
    from urllib.error import URLError

    from survey_tools import geo_store
    validate = geo_store.safe_url

    def checked(url):
        try:
            return validate(url)
        except geo_store.GeoError:
            parts = urlsplit(url)
            print("F2 rejected", parts.scheme, parts.hostname, parts.path.endswith(".pbf"),
                  bool(parts.query), flush=True)
            raise

    geo_store.safe_url = checked
    original_open = OpenerDirector.open

    def logged(self, request, *args, **kwargs):
        try:
            return original_open(self, request, *args, **kwargs)
        except (URLError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            print("F2 connection", urlsplit(getattr(request, "full_url", "")).hostname,
                  type(reason).__name__, getattr(reason, "errno", None),
                  getattr(reason, "verify_message", ""), getattr(exc, "code", None), flush=True)
            raise

    OpenerDirector.open = logged
    QgsApplication.setPrefixPath("/usr", True)
    app = QgsApplication([], True)
    app.initQgis()
    try:
        exercise = run_path("qa/phase4e/gui.py")["exercise"]
        failures = []
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for args in [("Cairo", 31.244, 30.048, True), ("Tokyo", 139.704, 35.691, False),
                         ("Sydney", 151.208, -33.874, False), ("Monaco", 7.42, 43.735, True, "monaco")]:
                try:
                    exercise(root, *args)
                except Exception as exc:
                    print("F2 error", args[0], type(exc).__name__, str(exc)[:200], flush=True)
                    failures.append(args[0])
            administrative(root)
            assert not failures, failures
    finally:
        app.exitQgis()
