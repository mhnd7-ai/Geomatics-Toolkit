"""Common output naming for desktop GIS layout exporters."""
import re
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from survey_tools.publication import publish


def export_batch(layouts, output_folder, write_pdf):
    """Write named layouts to a fresh directory and return its path."""
    layouts = list(layouts)
    if not layouts:
        raise ValueError("No ordinary print layouts to export.")
    root = Path(output_folder).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    if any(not isinstance(name, str) for name, _ in layouts):
        raise ValueError("Expected a layout name")
    layouts.sort(key=lambda pair: pair[0].casefold())
    folder = Path(mkdtemp(prefix="layout-pdfs-", dir=root))
    for number, (name, layout) in enumerate(layouts, 1):
        label = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)[:80].strip(" .")
        path = folder / f"{number:03d}-{label or 'Layout'}.pdf"

        try:
            with TemporaryDirectory(dir=folder) as staging:
                partial = Path(staging) / path.name
                write_pdf(layout, str(partial))
                if partial.is_symlink() or not partial.is_file() or not partial.stat().st_size:
                    raise OSError("Exporter produced no PDF data")
                publish(partial,path)
        except BaseException as exc:
            # The directory holds deliverables, including any earlier successes.
            if not any(folder.iterdir()):
                folder.rmdir()
            if not isinstance(exc, Exception) or isinstance(exc, InterruptedError):
                raise
            raise RuntimeError(f"Export failed for {name!r} in {folder}: {exc}") from exc
    return folder
