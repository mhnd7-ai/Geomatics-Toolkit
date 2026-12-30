"""Local, supervised name suggestions. Matching never consults predictions."""

import math
import re
import unicodedata
from collections import Counter, defaultdict
from itertools import product

GENERIC = {
    "hospital",
    "clinic",
    "pharmacy",
    "laboratory",
    "school",
    "college",
    "university",
    "health",
    "centre",
    "center",
    "مستشفى",
    "مستشفي",
    "عيادة",
    "صيدلية",
    "مدرسة",
    "جامعة",
}


def normalize(name):
    name = unicodedata.normalize("NFKC", name).casefold().replace("ـ", "")
    return " ".join(
        re.findall(r"[^\W_]+", "".join(c for c in name if not unicodedata.combining(c)))
    )


def features(name):
    result = Counter()
    for word in set(normalize(name).split()):
        if len(word) < 2 or word.isnumeric():
            continue
        result["=" + word] = 3
        padded = "^" + word + "$"
        for i in range(len(word)):
            result[padded[i : i + 3]] += 1
    return result


def norm(v):
    return math.sqrt(sum(x * x for x in v.values())) or 1


class Centroids:
    """Cosine nearest centroid with class-balanced scoring and abstention."""

    def __init__(self, rows, check):
        self.support = Counter()
        self.vectors = defaultdict(Counter)
        labels = defaultdict(set)
        for row in rows:
            check()
            if row["category"] != "unknown":
                labels[normalize(row["name"])].add(row["category"])
        for name, kinds in labels.items():
            check()
            if len(kinds) == 1 and (v := features(name)):
                kind = next(iter(kinds))
                self.support[kind] += 1
                self.vectors[kind].update(v)
        self.length = {
            k: norm(v) for k, v in self.vectors.items() if self.support[k] >= 3
        }

    def predict(self, name):
        v = features(name)
        if len(self.length) < 2 or not v:
            return None
        size = norm(v)
        scores = sorted(
            (
                (sum(x * self.vectors[k][f] for f, x in v.items()) / (size * n), k)
                for k, n in self.length.items()
            ),
            reverse=True,
        )
        best, kind = scores[0]
        gap = best - scores[1][0]
        if best >= 0.32 and gap >= 0.15:
            return {
                "suggestion": kind,
                "cosine": round(best, 5),
                "margin": round(gap, 5),
            }
        return None


def xyz(row):
    a, b = map(math.radians, (row["lon"], row["lat"]))
    return tuple(
        6371008.8 * v
        for v in (math.cos(a) * math.cos(b), math.sin(a) * math.cos(b), math.sin(b))
    )


def reconcile(sites, check, review=None):
    """Unique same-type exact matches only. Retain competing candidates."""
    rows, merged, grid, edges, degree = {}, [], defaultdict(list), [], Counter()
    comparisons = 0
    for s in sites:
        check()
        uid = s["uid"]
        if uid in rows:
            if rows[uid] != s:
                raise ValueError("Conflicting facility identifier")
            merged.append({"kept": uid, "removed": s, "reason": "source id"})
            continue
        rows[uid] = s
        name = normalize(s["name"])
        if not name:
            continue
        point = xyz(s)
        key = tuple(math.floor(v / 100) for v in point)
        words = set(name.split()) - GENERIC
        for cell in product(*(range(v - 1, v + 2) for v in key)):
            for other, pos, old, tokens in grid.get(cell, ()):
                comparisons += 1
                if comparisons % 1024 == 0:
                    check()
                if comparisons > 5000000 or len(edges) > 150000:
                    raise ValueError("Dense candidate set. Split into smaller areas.")
                distance = math.dist(point, pos)
                if distance > 100:
                    continue
                exact = name == old
                if not exact and (
                    review is None
                    or not words
                    or len(words & tokens) < 0.75 * len(words | tokens)
                ):
                    continue
                t = rows[other]
                same = s["category"] == t["category"] != "unknown"
                if exact and same and distance <= 20:
                    degree.update((uid, other))
                if review is None and not (same and exact and distance <= 20):
                    continue
                reason = ""
                if not same:
                    reason = "type conflict or unknown"
                elif not exact or distance > 20:
                    reason = "similar name or distant"
                elif not words or not any(
                    len(w) > 1 and not w.isdigit() for w in words
                ):
                    reason = "generic name"
                elif normalize(s["provider"]) == normalize(t["provider"]):
                    reason = "same provider"
                elif any(
                    s.get(k) and t.get(k) and normalize(s[k]) != normalize(t[k])
                    for k in ("address", "postcode")
                ):
                    reason = "address conflict"
                elif " ".join(s["name"].casefold().split()) != " ".join(
                    t["name"].casefold().split()
                ):
                    reason = "punctuation or spelling"
                edges.append((uid, other, round(distance, 2), reason))
        grid[key].append((uid, point, name, words))
    removed = set()
    canonical = {}
    for a, b, d, reason in edges:
        check()
        if not reason and (degree[a] != 1 or degree[b] != 1):
            reason = "ambiguous"
        if reason:
            if review is not None:
                review.append({"left": a, "right": b, "metres": d, "reason": reason})
            continue
        keep, drop = sorted(
            (a, b), key=lambda i: (rows[i]["provider"].casefold().startswith("osm"), i)
        )
        canonical[drop] = keep
        removed.add(drop)
        merged.append(
            {
                "kept": keep,
                "removed": rows[drop],
                "metres": d,
                "reason": "unique name and type within 20 m",
            }
        )
    for item in merged:
        item["kept"] = canonical.get(item["kept"], item["kept"])
    return [row for i, row in rows.items() if i not in removed], merged
