"""Post hoc sector and region checks. No production imports or training."""

import csv
import json
import sys
from collections import Counter
from pathlib import Path

# Tunisia INS p89, district/regional/general. Dash remains unknown.
TUN = """Tunis - 1 12
Ariana 1 1 1
Ben Arous - 1 1
Manouba 1 - 2
Nabeul 8 3 -
Zaghouan 2 1 1
Bizerte 5 2 -
Beja 5 2 -
Jendouba 4 2 -
Le Kef 6 1 -
Siliana 8 1 -
Kairouan 9 1 -
Kasserine 6 1 -
Sidi Bouzid 8 1 -
Sousse 5 1 2
Monastir 9 2 2
Mahdia 10 - 1
Sfax 2 3 2
Gafsa 6 2 -
Tozeur 3 2 -
Kebili 3 1 -
Gabes 4 1 -
Medenine 3 4 -
Tataouine 2 1 -"""


def audit(path):
    tun = {
        label: values
        for label, *values in (line.rsplit(" ", 3) for line in TUN.splitlines())
    }
    manifest = json.loads(
        (path.parent / "hospitalE1R731B/pix/manifest.json").read_bytes()
    )
    rows = []
    seen = set()
    for i in range(9):
        raw = json.loads((path / f"runs/340/ai/pix{i}.json").read_bytes())
        for r in raw["rows"]:
            a, b, c, d = r["cell_box"]
            if any(
                l <= (a + c) / 2 <= u and t <= (b + d) / 2 <= v
                for l, t, u, v in manifest[i]["windows"]
            ):
                continue
            label = r["area"]
            status = "unverified"
            expected = None
            if i == 4 and label in tun:
                idx = {
                    "Hopit. De circonscription": 0,
                    "régionaux Hopitaux": 1,
                    "dole Hopitaux generaux": 2,
                }.get(r["header"])
                if idx is not None:
                    expected = tun[label][idx]
                    status = (
                        "ambiguous"
                        if expected == "-"
                        else "wrong year"
                        if r["year"] != 2023
                        else "consistent"
                        if int(expected) == r["value"]
                        else "numeric mismatch"
                    )
            if i == 2:
                # Oman p2: ministry, other government and private blocks.
                expected = [52, 50, 50, 8, 6, 6, 34, 36, 35][len(rows)]
                status = "sector omitted" if expected == r["value"] else "unverified"
            if i == 7:
                series = {
                    1984: 41,
                    1985: 52,
                    1986: 52,
                    1987: 54,
                    1988: 54,
                    1989: 50,
                    1990: 53,
                    1993: 50,
                }
                expected = series.get(r["year"])
                status = "consistent" if expected == r["value"] else "ambiguous"
            key = (i, tuple(r["cell_box"]))
            if key in seen:
                status = "duplicate"
            seen.add(key)
            rows.append(
                [
                    i,
                    r["cell_box"],
                    label,
                    r["header"],
                    r["year"],
                    r["value"],
                    expected,
                    status,
                ]
            )
    with (path / "outside.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            ["image", "box", "area", "header", "year", "value", "reference", "audit"]
        )
        w.writerows(rows)
    print(len(rows), Counter(r[-1] for r in rows))


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
