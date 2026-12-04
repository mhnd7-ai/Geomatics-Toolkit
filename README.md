# Geomatics-Toolkit

Open-source toolkit for Geomatics, GIS, spatial analysis, surveying, and geospatial automation using Python, QGIS, ArcGIS Pro, Civil 3D, and AutoCAD.

| Application | Tool | Result |
| --- | --- | --- |
| QGIS | [PyQGIS importer](qgis/import_survey_points.py) | 3D point layer with point numbers, elevations and descriptions |
| ArcGIS Pro | [ArcPy importer](arcgis_pro/import_survey_points.py) | 3D point feature class in a file geodatabase |
| AutoCAD | [AutoLISP importer](autocad/geom-import-xyz.lsp) | WCS point objects from an XYZ file |
| Civil 3D | [Python exporter](survey_points.py) | PNEZD file for importing COGO points |

Start with the [Arabic and English setup guide](USAGE.md) and the [synthetic survey CSV](examples/survey_points.csv). The toolkit also includes [planar surveying calculations](surveying.py), [coordinate conversion](coordinate_transform.py), [point counts by polygon in QGIS](qgis/count_points.py), and the [AutoCAD distance command](autocad/geom-distance.lsp).
