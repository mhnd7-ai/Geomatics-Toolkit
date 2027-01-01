# D1-A development replay

The D files are development material now. Do not use this evaluation as an independent holdout. No D2 inputs, source ledger changes or inferred official values. The [D manifest](../hospitalE1R731D/blind.json) identifies the original PDFs. The [D reference](../hospitalE1R731D/labels.tsv) and [scope](../hospitalE1R731D/README.md) remain unchanged.

## Reproduce

From the repository root, place the eleven named original PDFs under INPUTS. Run in isolated Linux QGIS environments with matching [tools](runtime.txt), a writable temporary directory, English, Arabic, Portuguese, French and orientation packs. In each environment use a fresh output profile, the installed Python interpreter for QGIS and the extracted ZIP first on PYTHONPATH. Use absolute paths. Supply the optional isolated Python interpreter with the [worker dependencies](worker340.txt) to exercise both routes.

```sh
python scripts/build_plugin.py dist
PKG=$(mktemp -d)
unzip -q dist/survey_tools-1.10.1.zip -d "$PKG"
export PYTHONPATH="$PKG:/usr/share/qgis/python/plugins"
export QT_QPA_PLATFORM=offscreen OMP_THREAD_LIMIT=1
Q=qa/phase4c4
# Run once per version. Change 340 to 344 for the second environment.
# Use an empty OUT/340 or OUT/344 with no input subdirectory.
 /usr/bin/python3 "$Q/replay_d1a.py" "$INPUTS" "$OUT" --version 340 --worker "$WORKER"
# Collect both version directories under OUT and score after processing.
for version in 340 344; do
  /usr/bin/python3 "$Q/score_r72.py" "$OUT/$version/hist" "$OUT/q$version" processing
done
 /usr/bin/python3 "$Q/score_d1a.py" "$OUT" "$OUT/report"
```

The replay wrapper groups the individual scan_r731d, run_r731d and measure_r72 calls used in the campaign. The worker path must preserve the virtual environment symlink. Omit --worker for light-only execution. The scorer expects both routes. To independently rescore the stored review rows without QGIS, use a clean destination for each command.

```sh
python qa/phase4c4/score_d1a.py docs/phase4/hospitalE1R731D/runs /tmp/before-d1a
python qa/phase4c4/score_d1a.py docs/phase4/hospitalE1R731D1A /tmp/after-d1a
PYTHONPATH=. python qa/phase4c4/verify_r731d.py
```

The [rendering check](raster-hashes.txt) compares two fresh whole-publication builds per scan. Each PDF hash is followed by the SHA-256 of its concatenated grayscale PGM pages (pdftoppm -scale-to 3308 -gray). The PDF containers differ, but both renders agree per document. The experiment does not establish binary or pixel equality to D's original raster derivatives. The originals match D hashes. No pages, language choices or labels were passed to adaptive Processing except the manifest ISO and URL. The historical enhanced benchmark retains its established fixed pages and languages.

## Scoring rules

One-to-one multiset intersection within the same document and page, with no rounding or OCR spelling corrections. Each marginal starts with an exact count. Temporal adds the calendar year for dated observations or the entire fiscal range. This does not measure exact days. Geographic adds the printed area, folding case, spacing and punctuation, retaining ampersands. Spain uses short region names before the comma. An explicit national total or nationwide panel may use ISO context. An empty area without that scope gets no geographic credit. Semantic adds hospital units, indicator and exact class/sector header plus matching category, including panel or scheme qualifiers. Joint requires all dimensions together. TP further excludes quarantined records. All extra outputs are charged against precision, including real repeats outside labelled pages. Mexico remains a negative control and its no-fields error is retained. No-data on a positive document counts as a miss. The 112 raster cells are repeated references, never added to 186. Parent and child RSS are individual high-water marks in KiB. CPU seconds include child processes. Wall times include contention and are not single-user latency estimates.
