"""Independent reader check. Requires test-only openpyxl."""

from io import BytesIO
import sys
from zipfile import ZipFile
from openpyxl import load_workbook
from openpyxl import __version__

print("openpyxl", __version__)
with ZipFile(sys.argv[1]) as kit:
    for key in kit.namelist():
        if not key.endswith(".xlsx"):
            continue
        book = load_workbook(BytesIO(kit.read(key)))
        table = book.worksheets[1]
        if key.endswith("CHECKLIST.xlsx"):
            assert table.max_row == 11 and all(
                r[3] is None and r[4] is None and r[6] is None
                for r in list(table.values)[1:]
            )
        assert (
            table.freeze_panes == "A2"
            and table.auto_filter.ref
            and table.sheet_view.rightToLeft
        )
        assert table["A1"].has_style
        assert all(cell.data_type != "f" for row in table for cell in row)
        if key.endswith("A_07_coordinates.xlsx"):
            assert table["D4"].value == -0.25
        if key.endswith("inspect_review.xlsx"):
            assert "001" in [c.value for c in table["E"]]
        if key.endswith("pages.xlsx"):
            assert [c.value for c in table["D"][1:]] == [2, 0, 1, 1]
        print(key, table.max_row - 1, "records PASSED")
        book.close()
