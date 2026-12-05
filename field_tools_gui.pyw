"""Start the standalone survey file tools with Python 3.10+ and Tk."""
import csv
from itertools import islice
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk

from field_exchange import audit_gga_statuses, export_control, reduce_shots

EXAMPLES = Path(__file__).resolve().parent / "examples"
TOOLS = {
    "PIX4Dmapper  ·  Ground control points": (
        "survey_points.csv", "Import GCPs as Label, X, Y, Z. Choose the source CRS in PIX4Dmapper.",
        export_control),
    "Metashape Pro  ·  Marker reference": (
        "survey_points.csv", "Import Reference as comma-separated Label, X, Y, Z. Skip the first row.",
        lambda source, output: export_control(source, output, metashape=True)),
    "Total Station  ·  Reduce oriented shots": (
        "total_station_shots.csv", "Use metres, north-clockwise azimuth and zenith angles in decimal degrees.",
        reduce_shots),
    "GNSS  ·  Audit NMEA GGA log": (
        "gnss_quality.nmea", "Report each GGA observation, RTK status, DOP, height and checksum issues.",
        audit_gga_statuses),
}


def main():
    root = tk.Tk()
    root.title("Geomatics Toolkit • Field exchange")
    panel = ttk.Frame(root, padding=18)
    panel.pack(fill="both", expand=True)
    panel.columnconfigure(0, weight=1)
    ttk.Label(panel, text="Field & photogrammetry tools", font=("TkDefaultFont", 16, "bold")).grid(
        row=0, column=0, columnspan=2, sticky="w")
    tool = ttk.Combobox(panel, values=list(TOOLS), state="readonly", width=48)
    tool.grid(row=1, column=0, columnspan=2, sticky="ew", pady=8)
    tool.current(0)
    hint = ttk.Label(panel, wraplength=560)
    hint.grid(row=2, column=0, columnspan=2, sticky="w")
    source = tk.StringVar()
    ttk.Label(panel, text="Input file").grid(row=3, column=0, sticky="w", pady=(14, 0))
    ttk.Entry(panel, textvariable=source).grid(row=4, column=0, sticky="ew")
    def browse():
        path = filedialog.askopenfilename(parent=root)
        if path:
            source.set(path)
    ttk.Button(panel, text="Browse…", command=browse).grid(row=4, column=1, padx=(8, 0))
    result = tk.StringVar()
    def example():
        source.set(str(EXAMPLES / TOOLS[tool.get()][0]))
        result.set("")
    ttk.Button(panel, text="Use example", command=example).grid(row=5, column=0, sticky="w", pady=8)
    preview = tk.Text(panel, width=78, height=7, wrap="char", state="disabled")
    preview.grid(row=8, column=0, columnspan=2, sticky="nsew")
    panel.rowconfigure(8, weight=1)
    def show(text):
        preview.configure(state="normal")
        preview.delete("1.0", "end")
        preview.insert("1.0", text)
        preview.configure(state="disabled")
    def change(event=None):
        hint.configure(text=TOOLS[tool.get()][1])
        source.set("")
        result.set("")
        show("")
    tool.bind("<<ComboboxSelected>>", change)
    def run():
        show("")
        if not Path(source.get()).is_file():
            result.set("Choose an input file first.")
            return
        target = filedialog.asksaveasfilename(parent=root, title="Save a new CSV file",
                                              defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not target:
            return
        try:
            export = TOOLS[tool.get()][2]
            if export is audit_gga_statuses:
                statuses = export(source.get(), target)
                total = sum(statuses.values())
                fixes = sum(statuses[key] for key in ("rtk_fixed", "rtk_float", "other_fix"))
                no_fix = statuses["no_fix"]
                summary = (f"Saved {total} audit rows (with coordinates: {fixes}, "
                           f"no fix: {no_fix}, errors: {total - fixes - no_fix})")
            else:
                count = export(source.get(), target)
                summary = f"Saved {count} records"
            with open(target, encoding="utf-8") as stream:
                show("".join(islice(stream, 6)))
            result.set(f"{summary} to {target}")
        except (OSError, ValueError, csv.Error) as error:
            result.set(str(error))
    ttk.Button(panel, text="Export CSV…", command=run).grid(row=5, column=1, sticky="e", pady=8)
    ttk.Label(panel, textvariable=result, wraplength=560).grid(row=7, column=0, columnspan=2, sticky="w", pady=6)
    change()
    root.mainloop()


if __name__ == "__main__":
    main()
