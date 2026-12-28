"""Matched regional comparisons. A row represents one boundary and one epoch."""
import csv
import math
from itertools import combinations

SOURCES = ("official", "worldpop", "ghsl", "gpw")


def score(pairs):
    if not pairs:
        return dict(n=0)
    errors = [v-r for r,v in pairs]
    absolute = list(map(abs, errors))
    pct = [100*abs(v-r)/r for r,v in pairs if r]
    n = len(errors)
    total = math.fsum(r for r,v in pairs)
    return dict(n=n, bias=math.fsum(errors)/n, mae=math.fsum(absolute)/n,
                rmse=math.sqrt(math.fsum(e*e for e in errors)/n),
                mape_n=len(pct), mape_pct=math.fsum(pct)/len(pct) if pct else None,
                wape_pct=100*math.fsum(absolute)/total if total else None)


def compare(path, check):
    groups = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, strict=True)
        if next(rows, None) != ["code","year",*SOURCES]:
            raise ValueError("Expected code,year,official,worldpop,ghsl,gpw")
        for row in rows:
            check()
            if len(row) != 6:
                raise ValueError("Expected six columns")
            code, year = row[:2]
            group = groups.setdefault(year, {})
            if (not code or code.strip() != code or code in group or len(year) != 4
                    or not year.isascii() or not year.isdigit() or year.startswith("0")):
                raise ValueError("Invalid or repeated region/year")
            values = {}
            for name, raw in zip(SOURCES, row[2:]):
                if raw:
                    value = float(raw)
                    if not 0 <= value < 2**53 or (name == "official" and not value.is_integer()):
                        raise ValueError("Invalid population count")
                    values[name] = value
            if not values:
                raise ValueError("Empty population row")
            group[code] = values
    if not groups:
        raise ValueError("Empty table")
    output = {}
    for year, regions in groups.items():
        check()
        common = [v for v in regions.values() if len(v) == 4]
        differences = {}
        for code, values in regions.items():
            check()
            differences[code] = {b+"_minus_"+a: values[b]-values[a]
                                 for a,b in combinations(values, 2)}
        output[year] = dict(
            regions=len(regions), differences=differences,
            against_official={s: score([(v["official"], v[s]) for v in regions.values()
                                        if "official" in v and s in v]) for s in SOURCES[1:]},
            common_sample={s: score([(v["official"], v[s]) for v in common]) for s in SOURCES[1:]},
            model_pairs={b+"_minus_"+a: {k:x for k,x in score([(v[a],v[b]) for v in regions.values()
                         if a in v and b in v]).items() if k in ("n","bias","mae","rmse")}
                         for a,b in combinations(SOURCES[1:],2)})
    return output
