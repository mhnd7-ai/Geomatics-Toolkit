"""Run the 4C.1 checks against an extracted plugin in a fresh profile."""
from pathlib import Path
from tempfile import TemporaryDirectory
from qgis.core import QgsApplication, Qgis

QgsApplication.setPrefixPath("/usr", True)
app = QgsApplication([], True)
app.initQgis()
try:
    from verify import verify
    with TemporaryDirectory() as tmp:
        verify(Path(tmp))
        import sys
        if "--world" in sys.argv:
            from world import world
            world(Path(tmp))
finally:
    app.exitQgis()
print("4C.1 passed", Qgis.QGIS_VERSION, flush=True)
