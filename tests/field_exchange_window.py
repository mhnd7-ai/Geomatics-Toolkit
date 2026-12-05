"""Exercise the PIX4D export buttons in a real Tk window on the Windows runner."""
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
                buttons["Use example"].invoke()
                buttons["Export CSV…"].invoke()
                root.update()
                with target.open(encoding="ascii", newline="") as stream:
                    records = list(csv.reader(stream))
                self.assertEqual(len(records), 3)
                self.assertEqual(records[-1], ["103", "777045.625", "3456032.25", "-0.25"])
                preview = next(w for w in widgets if isinstance(w, tk.Text))
                self.assertIn(",".join(records[-1]), preview.get("1.0", "end"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
