"""Common output naming for desktop GIS layout exporters."""
import re
from pathlib import Path
from tempfile import mkdtemp
from survey_tools.publication import publish


def export_batch(layouts, output_folder, write_pdf):
    """Write named layouts to a fresh directory and return its path."""
    layouts = sorted(layouts, key=lambda pair: pair[0].casefold())
    if not layouts:
        raise ValueError("No ordinary print layouts to export.")
    root = Path(output_folder).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix="layout-pdfs-", dir=root))
    for number, (name, layout) in enumerate(layouts, 1):
        label = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)[:80].strip(" .")
        path = folder / f"{number:03d}-{label or 'Layout'}.pdf"
        partial = path.with_suffix(".partial.pdf")
        try:
            write_pdf(layout, str(partial))
            if not partial.is_file() or not partial.stat().st_size:
                raise OSError("Exporter produced no PDF data")
            publish(partial,path)
            partial.unlink(missing_ok=True)
        except Exception as exc:
            partial.unlink(missing_ok=True)
            raise RuntimeError(f"Export failed for {name!r} in {folder}: {exc}") from exc
    return folder
