# Automated results

Local baseline c5b10a3 passed 86 standalone and 77 PyQGIS tests. The published baseline measured 5616 of 6250 statements (89.86%).

Suite | Host | Passed | Failed | Skipped
---|---|---:|---:|---:
Standalone discovery | Linux Python 3.12 | 101 | 0 | 0
Integration | Linux PyQGIS 3.40.6 Python 3.13 | 82 | 0 | 0
Installed ZIP | Linux Desktop 3.40.6 Xvfb at 150% | 82 | 0 | 0
Tk window | Linux Xvfb | 1 | 0 | 0

Desktop repeats the integration cases and additionally checks actual plugin paths, menu, providers, reload and unload. Latest clean profile exit 0 in 37 s. Event-loop cancellation in the host suite measured 30.24 ms, not a network time bound. Large exchange checks covered 100k XYZ, 100k control and 150k GGA rows. [Raw evidence](evidence-index.md).

Standalone coverage ran unittest discover omitting tests only. Combine with the QGIS integration coverage of survey_tools as in 4A. [Combined](combined.txt) 6454/7159 = 90.15%. Adding the same runtime's products, Alexandria and twelve regional samples separately gives [extended coverage](extended.txt) 6493/7159 = 90.70%. No change to production exclusions. Use the combined figure for baseline comparison.

[First branch CI](https://github.com/mhnd7-ai/Geomatics-Toolkit/actions/runs/50756890880) verified QGIS 3.44.16 Linux before the additional test cases. Windows did not have a QGIS 3 launcher. Two POSIX publication tests are conditional on Windows. Consult PR checks for final SHA results. No physical laptop verification.

The first staging comparison rejected a ZIP built before the last source edits. Rebuilt, restaged and rechecked successfully. ZIP has 52 entries including the directory. Every member matched its source. Scripts build_plugin.py and prepare_release.py produced byte-identical QGIS packages. No release or tag created.
