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


def matched(regions):
    common = {k:v for k,v in regions.items() if len(v) == len(SOURCES)}
    return dict(codes=sorted(common),
                scores={s: score([(v["official"], v[s]) for v in common.values()])
                        for s in SOURCES[1:]},
                pairs={b+"_minus_"+a: {k:x for k,x in score([(v[a],v[b]) for v in common.values()]).items()
                                       if k in ("n","bias","mae","rmse")}
                       for a,b in combinations(SOURCES[1:],2)})


def weights(row):
    for index in range(3):
        valid, total = row[6+2*index:8+2*index]
        if not valid and not total:
            yield ""
            continue
        valid, total = float(valid), float(total)
        if not 0 < valid <= total or not math.isfinite(total):
            raise ValueError("Invalid native pixel weights")
        yield valid / total


def read_counts(path, check):
    groups, observed, fractions = {}, {}, {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, strict=True)
        header = next(rows, None)
        base = ["code","year",*SOURCES]
        extended = base + [s+"_coverage" for s in SOURCES[1:]]
        weighted = base + [s+suffix for s in SOURCES[1:] for suffix in ("_valid", "_all")]
        if header not in (base, extended, weighted):
            raise ValueError("Expected code,year,official,worldpop,ghsl,gpw")
        for row in rows:
            check()
            if len(row) != len(header):
                raise ValueError(f"Expected {len(header)} columns")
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
            observed.setdefault(year, {})[code] = values.copy()
            coverage = fractions.setdefault(year, {})[code] = {}
            fractions_input = weights(row) if header == weighted else row[6:]
            for name, raw in zip(SOURCES[1:], fractions_input):
                if not raw and name not in values:
                    continue
                fraction = float(raw)
                if name not in values or not 0 < fraction <= 1:
                    raise ValueError("Each observed count requires coverage in (0,1]")
                coverage[name] = fraction
                if fraction < 1:
                    del values[name]
            group[code] = values
    if not groups:
        raise ValueError("Empty table")
    return groups, observed, fractions, header in (extended, weighted), header == weighted


def paired_boundaries(before, after, check):
    if before.keys() != after.keys():
        raise ValueError("Boundary editions must contain identical region codes")
    for code in after:
        check()
        if "official" not in after[code] or before[code].get("official") != after[code]["official"]:
            raise ValueError("Both editions require the same official counts")
    common = sorted(k for k in after if len(before[k]) == len(after[k]) == len(SOURCES))
    def paired(keys, source):
        def stats(rows):
            return score([(rows[k]["official"], rows[k][source]) for k in keys])
        return dict(before=stats(before), after=stats(after))
    models = {}
    for source in SOURCES[1:]:
        keys = sorted(k for k in after if source in before[k] and source in after[k])
        models[source] = dict(codes=keys, **paired(keys, source))
    return dict(common_codes=common, by_source=models,
                common_sample={s: paired(common,s) for s in SOURCES[1:]})


def compare(path, check, baseline=None):
    groups, observed, fractions, has_coverage, has_weights = read_counts(path, check)
    if baseline:
        previous = read_counts(baseline,check)[0]
        if previous.keys() != groups.keys():
            raise ValueError("Boundary editions require identical census years")
    output = {}
    for year, regions in groups.items():
        check()
        common = matched(regions)
        differences = {}
        for code, values in regions.items():
            check()
            differences[code] = {b+"_minus_"+a: values[b]-values[a]
                                 for a,b in combinations(values, 2)}
        output[year] = dict(
            regions=len(regions), differences=differences,
            against_official={s: score([(v["official"], v[s]) for v in regions.values()
                                        if "official" in v and s in v]) for s in SOURCES[1:]},
            common_sample=common["scores"], common_codes=common["codes"],
            common_pairs=common["pairs"],
            model_pairs={b+"_minus_"+a: {k:x for k,x in score([(v[a],v[b]) for v in regions.values()
                         if a in v and b in v]).items() if k in ("n","bias","mae","rmse")}
                         for a,b in combinations(SOURCES[1:],2)})
        if baseline:
            output[year]["boundary_review"] = paired_boundaries(previous[year], regions, check)
        if has_weights:
            output[year]["complete_counts"] = {
                code: {s:v[s] for s in SOURCES[1:] if s in v} for code,v in regions.items()
            }
        if has_coverage:
            output[year]["partial_sources"] = {
                code: sorted(name for name, fraction in row.items() if fraction < 1)
                for code, row in fractions[year].items() if any(f < 1 for f in row.values())
            }
            output[year]["coverage"] = fractions[year]
            scenario = matched(observed[year])
            output[year]["masked_as_zero_scenario"] = scenario
            # A nonnegative missing population can erase a shortfall but never an excess.
            bounds = {}
            for source in SOURCES[1:]:
                pairs = []
                for code in scenario["codes"]:
                    check()
                    values = observed[year][code]
                    reference, count = values["official"], values[source]
                    if fractions[year][code][source] < 1:
                        count = max(reference, count)
                    pairs.append((reference, count))
                bounds[source] = {k:v for k,v in score(pairs).items() if k != "bias"}
            output[year]["absolute_error_lower_bounds"] = bounds
    return output
