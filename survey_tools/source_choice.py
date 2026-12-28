"""Local population selection. Never transfer scores between footprints."""
import math
from .population_accuracy import SOURCES, score


def choose(rows, allow_official, check):
    if not rows:
        raise ValueError("No rows for this year")
    eligible = set(SOURCES)
    reference = []
    for values in rows.values():
        check()
        eligible.intersection_update(values)
        if "official" in values:
            reference.append(values)
    result = dict(regions=len(rows), reference_n=len(reference),
                  incomplete=sorted(set(SOURCES)-eligible), scores={})
    if allow_official and "official" in eligible:
        return dict(result, source="official", reason="complete official series")
    models = sorted(eligible-{"official"})
    if not models:
        raise ValueError("No complete source")
    if not allow_official or not reference:
        raise ValueError("No approved local reference for ranking")
    for model in models:
        check()
        result["scores"][model] = score([(r["official"],r[model]) for r in reference])
    # Zero-only references have no WAPE denominator.
    metric = "wape_pct" if any(r["official"] for r in reference) else "mae"
    losses = {m:result["scores"][m][metric] for m in models}
    best = min(losses.values())
    winners = [m for m in models if math.isclose(losses[m],best,abs_tol=1e-10)]
    if len(winners) != 1:
        raise ValueError("Tied local errors. Review the candidates")
    return dict(result, source=winners[0], reason="lowest local "+metric)


def winner(candidates):
    if not candidates:
        raise ValueError("No eligible boundary and population pair")
    # Evidence from different polygon editions is not comparable.
    rank = lambda c: (c["source"] != "official", not c["pinned"])
    best = min(map(rank,candidates))
    matches = [c for c in candidates if rank(c) == best]
    if len(matches) != 1:
        raise ValueError("Multiple equally eligible boundary editions. Review the catalogue")
    return matches[0]
