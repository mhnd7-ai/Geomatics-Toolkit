"""Create a lossless one-page PDF per reference page. No reference crops or text layers."""

import hashlib
import json
import subprocess
import sys
import zlib
from pathlib import Path


def raster(path, page, target):
    raw = subprocess.check_output(
        [
            "pdftoppm",
            "-f",
            str(page),
            "-l",
            str(page),
            "-singlefile",
            "-scale-to",
            "3308",
            "-gray",
            str(path),
        ],
        timeout=90,
    )
    _, dims, _, data = raw.split(b"\n", 3)
    w, h = map(int, dims.split())
    assert len(data) == w * h
    data = zlib.compress(data, 2)
    op = f"q {w} 0 0 {h} 0 0 cm /I Do Q".encode()
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids [3 0 R]/Count 1>>",
        f"<</Type/Page/MediaBox[0 0 {w} {h}]/Parent 2 0 R/Contents 4 0 R/Resources<</XObject<</I 5 0 R>>>>>>".encode(),
        b"<</Length %d>>\nstream\n" % len(op) + op + b"\nendstream",
        f"<</Type/XObject/Subtype/Image/Width {w}/Height {h}/ColorSpace/DeviceGray/BitsPerComponent 8/Filter/FlateDecode/Length {len(data)}>>\nstream\n".encode()
        + data
        + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.5\n")
    positions = []
    for i, o in enumerate(objects, 1):
        positions.append(len(out))
        out.extend(b"%d 0 obj\n" % i + o + b"\nendobj\n")
    start = len(out)
    out.extend(b"xref\n0 6\n0000000000 65535 f \n")
    for pos in positions:
        out.extend(b"%010d 00000 n \n" % pos)
    out.extend(
        b"trailer\n<</Root 1 0 R/Size 6>>\nstartxref\n%d\n%%" % start + b"%EOF\n"
    )
    target.write_bytes(out)
    assert not subprocess.check_output(["pdftotext", str(target), "-"]).strip()
    return hashlib.sha256(out).hexdigest()


if __name__ == "__main__":
    root, manifest, out = map(Path, sys.argv[1:])
    out.mkdir(exist_ok=True)
    docs = json.loads(manifest.read_text(encoding="utf8"))
    for i, d in enumerate(docs):
        path = root / d["file"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == d["sha256"]
        dest = out / f"{i}.pdf"
        d.update(
            original_page=d["page"],
            original_sha=d["sha256"],
            file=dest.name,
            page=1,
            sha256=raster(path, d["page"], dest),
            lang="auto",
        )
    (out / "manifest.json").write_text(
        json.dumps(docs, ensure_ascii=False, indent=2), encoding="utf8"
    )
