"""Shared vector page primitives. Coordinates in tenths of a millimetre."""

from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from qgis.PyQt.QtCore import Qt, QRectF, QMarginsF
from qgis.PyQt.QtGui import (
    QPainter,
    QColor,
    QFont,
    QPdfWriter,
    QPageSize,
    QPageLayout,
    QImage,
)

from .publication import publish

INK = "#153143"
ACCENT = "#087c73"
PAPER = "#edf5f5"


@contextmanager
def collection(destination, check):
    """Claim a new directory, then publish only complete staged documents."""
    destination = Path(destination)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        stage = Path(tmp)
        yield stage
        check()
        destination.mkdir()
        published = []
        try:
            for source in sorted(stage.iterdir()):
                path = destination / source.name
                publish(source, path, check)
                published.append((path, path.stat()))
        except BaseException:
            for path, identity in published:
                if path.exists() and path.lstat().st_ino == identity.st_ino:
                    path.unlink()
            if not any(destination.iterdir()):
                destination.rmdir()
            raise


@contextmanager
def pdf(path, dpi=150, landscape=False):
    from qgis.PyQt.QtCore import QFile, QIODevice

    device = QFile(str(path))
    if not device.open(QIODevice.WriteOnly | QIODevice.NewOnly):
        raise OSError("Cannot open staged PDF")
    writer = QPdfWriter(device)
    writer.setResolution(dpi)
    writer.setPageLayout(
        QPageLayout(
            QPageSize(QPageSize.A4),
            QPageLayout.Landscape if landscape else QPageLayout.Portrait,
            QMarginsF(),
            QPageLayout.Millimeter,
        )
    )
    painter = QPainter(writer)
    if not painter.isActive():
        raise OSError("Cannot open PDF")
    try:
        yield writer, painter
    finally:
        ended = painter.end()
        complete = device.flush() and device.error() == QFile.NoError
        device.close()
    if not ended or not complete:
        raise OSError("PDF write failed")
    with Path(path).open("rb") as stream:
        stream.seek(-16, 2)
        if b"%%EOF" not in stream.read():
            raise OSError("Incomplete PDF")


def paint(painter, draw, width, height):
    painter.save()
    try:
        painter.setWindow(0, 0, width, height)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(0, 0, width, height, QColor("white"))
        draw(painter)
    finally:
        painter.restore()


def text(p, x, y, w, h, value, size=36, color=INK, bold=False, rtl=False):
    font = QFont("DejaVu Sans")
    font.setPixelSize(size)
    font.setBold(bold)
    p.setFont(font)
    p.setPen(QColor(color))
    p.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
    align = Qt.AlignRight if rtl else Qt.AlignLeft
    value = p.fontMetrics().elidedText(str(value), Qt.ElideRight, int(w) - 2)
    p.drawText(QRectF(x, y, w, h), align | Qt.AlignVCenter, value)


def image(path, draw, dpi):
    page = QImage(round(297 * dpi / 25.4), round(210 * dpi / 25.4), QImage.Format_RGB32)
    page.setDotsPerMeterX(round(dpi / 0.0254))
    page.setDotsPerMeterY(round(dpi / 0.0254))
    painter = QPainter(page)
    try:
        paint(painter, draw, 2970, 2100)
    finally:
        painter.end()
    if not page.save(str(path)):
        raise OSError("PNG export failed")
