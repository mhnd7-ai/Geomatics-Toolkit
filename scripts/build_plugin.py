"""Build the installable Survey Tools package from tracked runtime sources."""
import argparse
from tempfile import TemporaryDirectory
from configparser import ConfigParser
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

PLUGIN = Path(__file__).resolve().parents[1] / "survey_tools"


def build(output):
    metadata = ConfigParser()
    metadata.read(PLUGIN / "metadata.txt", encoding="utf-8")
    version = metadata["general"]["version"]
    output.mkdir(parents=True, exist_ok=True)
    archive = output / f"survey_tools-{version}.zip"
    files = [*PLUGIN.glob("*.py"), *(PLUGIN / name for name in ("metadata.txt", "icon.png", "LICENSE"))]
    with TemporaryDirectory(dir=output) as folder:
        staged = Path(folder) / archive.name
        with ZipFile(staged, "w") as package:
            directory = ZipInfo("survey_tools/")
            directory.create_system = 3
            directory.external_attr = (0o40755 << 16) | 0x10
            package.writestr(directory, b"")
            for source in sorted(files):
                entry = ZipInfo(f"survey_tools/{source.name}")
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                package.writestr(entry, source.read_bytes(), compress_type=ZIP_DEFLATED)
        with ZipFile(staged) as package:
            if package.testzip() is not None:
                raise ValueError("Invalid plugin archive")
        staged.replace(archive)
    return archive


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    print(build(parser.parse_args().output))
