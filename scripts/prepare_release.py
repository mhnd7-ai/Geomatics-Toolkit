"""Stage verified release assets without publishing or modifying tracked files."""

import argparse
from configparser import ConfigParser
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile

from autocad.build_marketplace import OUTPUT, build as build_cad
from scripts.build_plugin import PLUGIN, build as build_qgis

ROOT = PLUGIN.parent


def _normalize_text(content, name):
    """Normalize line endings for text files to handle cross-platform zip differences."""
    if name.endswith((".py", ".json", ".txt", ".md", ".cfg", ".ini")):
        return content.replace(b"\r\n", b"\n")
    return content


def bundle_payload(data):
    """Compare file contents, including nested CUIX, independent of ZIP host metadata."""
    with ZipFile(BytesIO(data)) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or archive.testzip():
            raise ValueError("Invalid bundle archive")
        return {
            name: bundle_payload(archive.read(name)) if name.endswith(".cuix") else archive.read(name)
            for name in names
        }


def prepare(output, tag):
    """Use QGIS's metadata version; AutoCAD's existing RC3 is independent."""
    metadata = ConfigParser(interpolation=None)
    metadata.read(PLUGIN / "metadata.txt", encoding="utf-8")
    general = metadata["general"]
    version = general["version"]
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag) or tag != f"v{version}":
        raise ValueError(f"Release tag must match QGIS metadata: v{version}")

    output = Path(output).resolve()
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError("Release output must be a new or empty directory")
    output.mkdir(parents=True, exist_ok=True)

    qgis = build_qgis(output)
    tracked = ROOT / "dist" / qgis.name
    with ZipFile(qgis) as rebuilt, ZipFile(tracked) as original:
        if rebuilt.testzip() or original.testzip():
            raise ValueError("Corrupt QGIS package")
        if sorted(rebuilt.namelist()) != sorted(original.namelist()) or any(
            _normalize_text(rebuilt.read(name), name) != _normalize_text(original.read(name), name)
            for name in rebuilt.namelist()
        ):
            raise ValueError("Tracked QGIS ZIP does not match source")

    # Keep the separately versioned, unsigned AutoCAD review package unchanged.
    # Its existing builder and static checks run in the reusable test workflow.
    cad = output / OUTPUT.name
    cad_data = OUTPUT.read_bytes()
    try:
        matches = bundle_payload(build_cad()) == bundle_payload(cad_data)
    except (BadZipFile, ValueError) as exc:
        raise ValueError("Tracked AutoCAD review ZIP does not match source") from exc
    if not matches:
        raise ValueError("Tracked AutoCAD review ZIP does not match source")
    # Stage the already-reviewed archive bytes; Windows and Linux can encode
    # identical ZIP members using different host attributes or compression.
    cad.write_bytes(cad_data)

    assets = sorted((qgis, cad))
    sums = output / "SHA256SUMS.txt"
    sums.write_text(
        "".join(f"{sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in assets),
        encoding="utf-8",
    )
    (output / "RELEASE_NOTES.md").write_text(
        f"# Survey Tools {tag}\n\n{general['changelog']}\n\n"
        f"- {qgis.name}: QGIS installable plugin.\n"
        f"- {cad.name}: separately versioned, unsigned AutoCAD review bundle; "
        "not an Autodesk Marketplace installer or runtime-test certification.\n"
        "- SHA256SUMS.txt: verify downloaded ZIP files before installation.\n",
        encoding="utf-8",
    )
    return assets


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    for asset in prepare(args.output, args.tag):
        print(asset)


if __name__ == "__main__":
    main()
