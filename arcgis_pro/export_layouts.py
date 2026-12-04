import arcpy

from layout_pdfs import export_batch


def export_layouts(output_folder):
    project = arcpy.mp.ArcGISProject("CURRENT")
    ordinary = []
    for layout in project.listLayouts():
        series = layout.mapSeries
        if series and series.enabled:
            print(f"Skipping map series: {layout.name}")
        else:
            ordinary.append((layout.name, layout))

    return export_batch(ordinary, output_folder, lambda layout, path: layout.exportToPDF(path))
