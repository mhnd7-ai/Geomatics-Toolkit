"""Inspect the clip stage alone with a synthetic replayable point source."""

import sys, resource, time, json

sys.path[:0] = [".", "/usr/share/qgis/python/plugins"]
from qgis.core import (
    QgsApplication,
    QgsVectorLayer,
    QgsFeature,
    QgsGeometry,
    QgsPointXY,
    QgsRectangle,
    QgsCoordinateTransformContext,
)
from survey_tools.globe_prepare import clip


def measure(n):
    definition = QgsVectorLayer(
        "Point?crs=EPSG:4326&field=code:integer", "source", "memory"
    )

    class Points:
        fields = definition.fields
        crs = definition.crs
        geometryType = definition.geometryType
        wkbType = definition.wkbType

        def getFeatures(self, request):
            for i in range(n):
                f = QgsFeature(self.fields())
                f.setAttributes([i])
                f.setGeometry(
                    QgsGeometry.fromPointXY(
                        QgsPointXY((i % 1000) / 1000, i // 1000 / 1000)
                    )
                )
                yield f

    start = time.perf_counter()
    mask = QgsGeometry.fromRect(QgsRectangle(-1, -1, 0.4995, 2))
    stream = clip(
        Points(),
        mask,
        dict(geometry=0, chunk=256),
        QgsCoordinateTransformContext(),
        lambda: None,
    )
    if isinstance(stream, tuple):
        stream = stream[0]
    count = 0
    for f in stream.getFeatures():
        assert f["code"] == (count // 500) * 1000 + count % 500
        count += 1
    assert count == n // 2
    print(
        json.dumps(
            dict(
                n=n,
                count=count,
                seconds=round(time.perf_counter() - start, 4),
                peak_kib=resource.getrusage(0).ru_maxrss,
            )
        ),
        flush=True,
    )


if __name__ == "__main__":
    app = QgsApplication([], False)
    app.initQgis()
    measure(int(sys.argv[1]))
    app.exitQgis()
