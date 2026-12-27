"""Regression probes for profile decisions, grouped execution and inactive paths."""
import json
from unittest.mock import patch
from qgis.core import QgsGeometry, QgsRectangle
from survey_tools.globe import key, SOURCES
from survey_tools.globe_review import stamp, decision, apply_review
from survey_tools.globe_session import save_session, restore_session, signature
from survey_tools.globe_window import Dialog
from survey_tools.globe_data import record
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
        raise AssertionError("Expected refusal")

    def region(n):
        return record(QgsGeometry.fromRect(QgsRectangle(0, 0, n, n)),
                      "local", "EGY", 3-n, "v", str(n), "Test")

    d = Dialog(None, False, tmp)
    old = d.settings("parent_reviews", {})
    try:
        parent, child = region(2), region(1)
        child.update(parent=parent["id"], _parent_key=key(parent),
                     _parent_hash=stamp(parent), _source_candidate=True, share=1)

        def verdict(status, note="test"):
            return {str(key(child)): decision(child, parent, status, note)}

        yes = apply_review(child, parent, verdict("accept"))
        no = apply_review(child, parent, verdict("reject"))
        d.set_rows([yes])
        doc = json.loads(json.dumps(save_session(d.snapshot(), [yes], {}, "", check)))
        d.put("parent_reviews", verdict("reject"))
        saved = restore_session(doc, "", check)
        assert "parent_review" not in saved[key(child)]
        d.store.update(saved)
        reject(lambda: d.reopen(doc["preset"]))
        reject(lambda: d.checked_links([yes]))
        d.output.setText(str(tmp / "blocked"))
        d.execute()
        assert d.job is None and not (tmp / "blocked").exists()
        d.put("parent_reviews", {})
        d.reopen(doc["preset"])
        assert d.rows[0]["candidate"] and "parent_review" not in d.rows[0]
        d.put("parent_reviews", verdict("accept"))
        reject(lambda: d.reopen(doc["preset"]))
        d.store[key(parent)] = parent
        d.reopen(doc["preset"])
        assert d.rows[0]["parent_review"]["status"] == "accept"
        opts = dict(d.options(), partition=1, conditions=[], input="")
        assert signature([yes], opts, check) != signature([no], opts, check)
        assert signature([yes], opts, check) != signature([dict(yes, _parent_hash="changed")], opts, check)
        d.source.setCurrentIndex(SOURCES.index("local"))
        d.local.setText(str(tmp / "missing.csv"))
        assert d.active_input()
        d.source.setCurrentIndex(SOURCES.index("coverage"))
        assert d.active_input() == ""
        assert signature([yes], opts, check) == signature([yes], dict(opts, input=d.local.text()), check)
        root = tmp / "grouped"
        cache = d.cache()
        def run(row, resume):
            return gp.execute_groups(cache, check, check, [row], opts, root, resume=resume)
        with patch.object(gp, "prepare", side_effect=InterruptedError):
            try:
                run(yes, False)
            except InterruptedError:
                pass
        amended = apply_review(child, parent, verdict("accept", "new evidence"))
        reject(lambda: run(amended, True))
        reject(lambda: run(no, True))
        assert run(yes, True)[0]["count"] == 1
        print("F1 passed: rejection, reset, parent validation, evidence, resume, inactive input")
    finally:
        d.put("parent_reviews", old)
        d.close()
        d.dispose()
        d.deleteLater()
