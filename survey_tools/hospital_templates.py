"""Reviewed structures only, no statistical answers."""

VERIFIED = [
    {
        "aliases": ["no of hospitals", "number of hospitals"],
        "boundary": "national",
        "calendar": "gregorian",
        "columns": 3,
        "definition": "No. of Hospitals",
        "direction": False,
        "family": "Jordan in Figures",
        "fingerprint": "e3d8f5bc5d4989e1b2d3d4bd0da32104eef95f288dacdc336964e8cb477ecb39",
        "geometry": [1072.408, 1415.738, 9235.941, 1660.898],
        "header": "no of hospitals",
        "iso": "JOR",
        "language": "English",
        "ownership": [],
        "publisher": "Department of Statistics Jordan",
        "rotation": 0,
        "rules": ["one title", "one exact count row", "one year per column"],
        "schema": 1,
        "source": [
            "dosweb.dos.gov.jo",
            "/databank/JordanInFigures/Jorinfo_{edition}.pdf",
        ],
        "strategy": "aligned year strip",
        "title": "selected health indicators",
        "unit": "hospitals",
        "verification": {
            "page": 40,
            "pages": 100,
            "reviewer": "R731C source structure check",
            "sha256": "ef5f6081a71b6407189d2192e02236d7b626f463c6e9e2ceedc54e66b1e46599",
        },
    }
]
