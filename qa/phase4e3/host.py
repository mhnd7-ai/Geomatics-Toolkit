"""Run the E3 checks against an extracted plugin in a fresh profile."""
from pathlib import Path
from tempfile import TemporaryDirectory
from qgis.core import QgsApplication, Qgis
from verify import verify

QgsApplication.setPrefixPath("/usr", True)
app = QgsApplication([], True)
app.initQgis()
try:
    with TemporaryDirectory() as tmp:
        verify(Path(tmp))
finally:
    app.exitQgis()
print("E3 passed", Qgis.QGIS_VERSION, flush=True)
