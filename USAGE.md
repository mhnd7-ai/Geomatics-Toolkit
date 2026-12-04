# Geomatics Toolkit
AI-assisted educational starter tools for geomatics students.

## Surveying
Use Python 3.10+ and projected coordinates in metres. Area assumes a simple polygon.
```python
from surveying import distance
print(distance((0,0),(3,4))) # 5 metres
```
Run tests: `python -m unittest discover`.

## Coordinate conversion
Install dependencies with `python -m pip install -r requirements.txt`.
Example: WGS84 to UTM zone 35N near Alexandria:
```sh
python coordinate_transform.py EPSG:4326 EPSG:32635 29.9 31.2
```
Verify the correct datum and CRS for your project.

## بالعربي
أدوات تعليمية لحساب المسافات والاتجاهات والمساحات وتحويل الإحداثيات. يجب التحقق من النتائج قبل الاستخدام المهني.

## Status
Initial release. Tests are provided but not yet verified in the repository. QGIS, ArcGIS Pro and CAD integrations are planned, not implemented.
