"""Strict one-to-one census totals for a single boundary vintage."""
import csv
import re

from qgis.core import QgsFeatureRequest, QgsVariantUtils

from .geo_store import GeoError, filehash


def census_table(path, layer, key, check):
    index = layer.fields().indexOf(key)
    if index < 0 or index in layer.primaryKeyAttributes() or key.casefold() in {"fid", "atlas_fid"}:
        raise GeoError("Select a stable region key / اختر كود المنطقة")
    codes = set()
    request = QgsFeatureRequest().setFlags(QgsFeatureRequest.NoGeometry).setSubsetOfAttributes([index])
    for feature in layer.getFeatures(request):
        check()
        value = feature[key]
        code = str(value)
        if QgsVariantUtils.isNull(value) or not code.strip() or code in codes or code != code.strip():
            raise GeoError("Missing or duplicate polygon code / كود منطقة مفقود أو مكرر")
        codes.add(code)
    digest = filehash(path, check)
    values = {}
    vintage = None
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = csv.reader(stream, strict=True)
            if next(rows, None) != ["code", "population", "year", "source"]:
                raise GeoError("Expected CSV columns: code,population,year,source")
            for row in rows:
                check()
                if len(row) != 4:
                    raise GeoError("Expected four CSV columns")
                code, count, year, source = row
                if code not in codes or code in values:
                    raise GeoError("Unknown or duplicate census code / كود غير مطابق أو مكرر")
                if not re.fullmatch(r"[0-9]{1,16}", count) or int(count) >= 2**53:
                    raise GeoError("Invalid population total / عدد سكان غير صالح")
                if not re.fullmatch(r"[1-9][0-9]{3}", year) or not source.strip():
                    raise GeoError("Provide year and source / أدخل السنة والمصدر")
                if vintage and vintage != (year, source):
                    raise GeoError("Use one year and source / استخدم سنة ومصدرًا واحدًا")
                vintage = year, source
                values[code] = int(count)
    except csv.Error as exc:
        raise GeoError("Invalid census CSV") from exc
    if not values or values.keys() != codes or filehash(path, check) != digest:
        raise GeoError("Incomplete or changed census table / جدول غير مكتمل أو تغير أثناء القراءة")
    return values, dict(key=key, year=int(year), source=source, sha256=digest, matched=len(values))
