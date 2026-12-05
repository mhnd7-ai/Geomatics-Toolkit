"""Exercise all four export tools through a real Tk window."""
import csv
from pathlib import Path
import runpy
import sys
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class FieldWindowTests(unittest.TestCase):
    def test_export_from_window(self):
        main = runpy.run_path(str(ROOT / "field_tools_gui.pyw"))["main"]
        root = tk.Tk()
        self.addCleanup(root.destroy)
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "GCP points.csv"
            with patch.object(tk, "Tk", return_value=root), patch.object(root, "mainloop"), \
                 patch("tkinter.filedialog.asksaveasfilename", return_value=str(target)):
                main()
                root.update()
                panel, = root.winfo_children()
                widgets = panel.winfo_children()
                selector = next(w for w in widgets if isinstance(w, ttk.Combobox))
                self.assertIn("PIX4Dmapper", selector.get())
                buttons = {w.cget("text"): w for w in widgets if isinstance(w, ttk.Button)}
                preview = next(w for w in widgets if isinstance(w, tk.Text))
                entry = next(w for w in widgets if isinstance(w, ttk.Entry)
                             and not isinstance(w, ttk.Combobox))
                status = next(w for w in widgets if isinstance(w, ttk.Label)
                              and w.cget("textvariable"))
                cases = [
                    ("PIX4Dmapper", 3, "103,777045.625,3456032.25,-0.25", "Saved 3 records"),
                    ("Metashape", 4, "label,easting,northing,elevation", "Saved 3 records"),
                    ("Total Station", 3, "201,1050.000000,2000.000000,9.500000", "Saved 2 records"),
                    ("GNSS", 5, "2,,,,,,,,decode_error",
                     "Saved 4 audit rows (with coordinates: 2, no fix: 1, errors: 1)"),
                ]
                for index, (name, rows, expected, message) in enumerate(cases):
                    with self.subTest(tool=name):
                        selector.current(index)
                        selector.event_generate("<<ComboboxSelected>>")
                        self.assertIn(name, selector.get())
                        buttons["Use example"].invoke()
                        if name == "GNSS":
                            lines = Path(entry.get()).read_bytes().splitlines()
                            lines.insert(1, b"$GNGGA,\xff")
                            source = Path(folder) / "mixed.nmea"
                            source.write_bytes(b"\n".join(lines))
                            entry.delete(0, "end")
                            entry.insert(0, str(source))
                        buttons["Export CSV…"].invoke()
                        root.update()
                        self.assertEqual(status.cget("text"), f"{message} to {target}")
                        with target.open(encoding="ascii", newline="") as stream:
                            records = list(csv.reader(stream))
                        self.assertEqual(len(records), rows)
                        self.assertIn(expected.split(","), records)
                        self.assertIn(expected, preview.get("1.0", "end"))
                        target.unlink()


if __name__ == "__main__":
    unittest.main(verbosity=2)
