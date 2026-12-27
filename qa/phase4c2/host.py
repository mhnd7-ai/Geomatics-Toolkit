"""Run the 4C.2 checks against an extracted plugin in a fresh profile."""
from pathlib import Path
from tempfile import TemporaryDirectory
from qgis.core import QgsApplication, Qgis

QgsApplication.setPrefixPath("/usr", True)
app = QgsApplication([], True)
app.initQgis()
try:
    from checks import verify
    with TemporaryDirectory() as tmp:
        verify(Path(tmp))
        from fills import test_fills
        test_fills(Path(tmp))
        import sys
        from circles import test_circles
        test_circles(Path(tmp) / "refinement")
        if "--world" in sys.argv:
            from international import world
            world(Path(tmp))
finally:
    app.exitQgis()
print("4C.2 passed", Qgis.QGIS_VERSION, flush=True)
