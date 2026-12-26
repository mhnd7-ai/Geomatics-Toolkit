"""Profile session and interrupted real GeoPackage group tests."""
from unittest.mock import patch
import json
from qgis.core import QgsGeometry
from survey_tools.globe_window import Dialog
from survey_tools.globe_session import save_session, restore_session, FIELDS
from survey_tools.geo_store import GeoError
from survey_tools import globe_prepare as gp


def verify(tmp):
    def check(*args):
        pass

    def reject(fn):
        try:
            fn()
        except GeoError:
            return
        raise AssertionError("Unsafe reuse")

    d = Dialog(None, False, tmp)
    try:
        d.custom.setChecked(True)
        for x in (1, 4):
            d.pick(QgsGeometry.fromWkt(f"POLYGON(({x} 2,{x} 3,{x+1} 3,{x+1} 2,{x} 2))"))
        rows = d.rows.copy()
        assert len(rows) == 2
        d.partition.setCurrentIndex(3)
        preset = d.snapshot()
        first = tmp / "private-input.csv"
        first.write_bytes(b"test")
        fields = {k: getattr(d, k).text() for k in FIELDS}
        doc = json.loads(json.dumps(save_session(preset, rows, fields, str(first), check)))
        assert str(first) not in json.dumps(preset)
        moved = first.rename(tmp / "moved.csv")
        saved = restore_session(doc, str(moved), check)
        d.set_rows([])
        d.store.clear()
        d.store.update(saved)
        d.reopen(preset)
        assert [r["wkb"] for r in d.rows] == [r["wkb"] for r in rows]
        moved.write_bytes(b"different")
        reject(lambda: restore_session(doc, str(moved), check))
        options = dict(d.options(), partition=3, conditions=[], input="")
        cache = d.cache()
        root = tmp / "interrupted"
        original = gp.prepare
        def interrupt(*args):
            if (root / "atlas-checkpoint.json").exists() and json.loads(
                    (root / "atlas-checkpoint.json").read_bytes())["done"]:
                args[-1].mkdir()
                (args[-1] / "partial").write_bytes(b"keep")
                raise InterruptedError
            return original(*args)
        def run(o, resume=True):
            return gp.execute_groups(cache, check, check, rows, o, root, resume=resume)
        with patch.object(gp, "prepare", interrupt):
            try:
                run(options, False)
            except InterruptedError:
                pass
            else:
                raise AssertionError("Expected interruption")
        reject(lambda: run(dict(options, epsg=32631 if options["epsg"] != 32631 else 3857)))
        summary = next(root.glob("*/complete/summary.json"))
        raw = summary.read_bytes()
        summary.write_bytes(b"[]")
        reject(lambda: run(options))
        summary.write_bytes(raw)
        with patch.object(gp, "prepare", wraps=original) as calls:
            parts = run(options)
            assert calls.call_count == 1 and len(parts) == 2
        assert next(root.glob("*/partial")).read_bytes() == b"keep"
        assert all((root / p["group"] / "coverage/data.gpkg").exists() for p in parts)
        reject(lambda: run(options))
        print("E6 verified drawings, relink, changed inputs, interruption and one-group reuse")
    finally:
        d.close()
        d.dispose()
        d.deleteLater()
