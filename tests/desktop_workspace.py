"""Windows Desktop may retain OGR handles until the host process exits."""
import os
import tempfile
from contextlib import contextmanager


@contextmanager
def desktop_directory():
    root = os.environ.get("QA_WINDOWS_TEMP") if os.name == "nt" else None
    tmp = tempfile.TemporaryDirectory(dir=root)
    try:
        yield tmp.name
    finally:
        if os.name == "nt":
            # Run after unittest's per-widget cleanups, before removing datasets.
            import gc
            from qgis.PyQt.QtCore import QEvent
            from qgis.PyQt.QtWidgets import QApplication
            QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            gc.collect()
        try:
            tmp.cleanup()
        except PermissionError as exc:
            if not root or getattr(exc, "winerror", None) != 32:
                raise
            # The supervising runner must remove this private root after exit.
            with open(os.path.join(root, "deferred.txt"), "a", encoding="utf-8") as log:
                print(tmp.name, file=log)
