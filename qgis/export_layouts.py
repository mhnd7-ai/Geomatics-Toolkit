from qgis.core import QgsLayoutExporter, QgsProject

from layout_pdfs import export_batch


def export_layouts(output_folder):
    layouts = QgsProject.instance().layoutManager().printLayouts()
    ordinary = []
    for layout in layouts:
        if layout.atlas().enabled():
            print(f"Skipping atlas: {layout.name()}")
        else:
            ordinary.append((layout.name(), layout))

    def write(layout, path):
        exporter = QgsLayoutExporter(layout)
        result = exporter.exportToPdf(path, QgsLayoutExporter.PdfExportSettings())
        if result != QgsLayoutExporter.Success:
            raise RuntimeError(f"QGIS export status {result}")

    return export_batch(ordinary, output_folder, write)
