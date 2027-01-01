"""Optional isolated worker compatibility only, synthetic image, no QGIS claim."""

import os
import sys

import cv2
import numpy as np

from survey_tools.document_provider import LocalModels

os.environ["SURVEY_DOCUMENT_PYTHON"] = sys.executable
image = np.full((400, 800), 255, dtype=np.uint8)
for i, label in enumerate(("Year    Hospitals", "2021      123", "2022      156")):
    cv2.putText(image, label, (50, 100 + i * 100), cv2.FONT_HERSHEY_SIMPLEX, 1.7, 0, 3)
with LocalModels(lambda: None) as worker:
    assert cv2.imwrite(str(worker.directory / "page.pgm"), image)
    data = worker.infer(0)
    print(sys.platform, worker.info, data["seconds"])
    assert data["size"] == [800, 400]
    assert any(p["words"] for p in data["panels"])
