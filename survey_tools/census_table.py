"""Strict one-to-one census totals for a single boundary vintage."""
import csv
import re

from qgis.core import QgsFeatureRequest, QgsVariantUtils

from .geo_store import GeoError, filehash


US_TABLE = "d4ba7fe9f8a351418cda2b6209aa05d6fef0f7132803196862e4732dad6c2a8c"
US_URL = ("https://www2.census.gov/programs-surveys/popest/datasets/"
          "2010-2019/national/totals/nst-est2019-alldata.csv")


def us_states(path, key, codes, check):
    # Only the pinned national file may contain rows outside the selected areas.
    if key.casefold() not in {"statefp", "statefp10", "state_fips"}:
        raise GeoError("Choose a US state FIPS field (STATEFP, STATEFP10, STATE_FIPS)")
    values = {}
    with path.open(encoding="ascii", newline="") as stream:
        for row in csv.DictReader(stream):
            check()
            if row["SUMLEV"] == "040" and row["STATE"] in codes:
                values[row["STATE"]] = int(row["CENSUS2010POP"])
    if not values or values.keys() != codes or filehash(path, check) != US_TABLE:
        raise GeoError("Check two-digit state codes and original census file")
    return values, dict(key=key, year=2010, source="US Census Bureau", url=US_URL,
                        sha256=US_TABLE, matched=len(values), column="CENSUS2010POP")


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
    if digest == US_TABLE:
        return us_states(path, key, codes, check)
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
