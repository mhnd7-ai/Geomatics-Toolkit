"""Run the E3 checks against an extracted plugin in a fresh profile."""
from pathlib import Path
from tempfile import TemporaryDirectory
from qgis.core import QgsApplication, Qgis

QgsApplication.setPrefixPath("/usr", True)
app = QgsApplication([], True)
app.initQgis()
try:
    from verify import verify
    from render import render_checks
    with TemporaryDirectory() as tmp:
        verify(Path(tmp))
        render_checks(Path(tmp))
finally:
    app.exitQgis()
print("E3 passed", Qgis.QGIS_VERSION, flush=True)
