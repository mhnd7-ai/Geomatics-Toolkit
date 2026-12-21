# Resource observations

Linux x86-64, Debian QGIS 3.40.6, Python 3.13, four CPU quota, 16 GiB memory limit. Run /usr/bin/python3 qa/phase4a/benchmark.py N in an offscreen QGIS environment. One process per size. Wall and CPU seconds exclude CSV generation. RSS includes QGIS initialization. Synthetic unique XY/ID, exact duplicate checks and indexed GeoPackage with verified counts. [Raw](benchmark.txt).

Rows | Wall | CPU | Peak KiB | GPKG bytes
---|---:|---:|---:|---:
10000 | 0.965 | 0.964 | 188620 | 1208320
100000 | 7.072 | 7.092 | 214160 | 11427840
500000 | 32.652 | 33.540 | 318592 | 57565184

Initial memory-layer import at 500k took 48.554 s and 586400 KiB. CSV now streams directly to the writer. Hash sets still grow with cardinality. No statistical speedup claim from single observations with different concurrent loads.

[Cold Natural Earth ZIP and verified cache hit](sources.txt) took 0.63171 and 0.00054 s respectively for 214976 bytes. The offline [Alexandria replay](alexandria.txt) includes a 365-feature detailed national layer, 19 subdivisions, 173 service multipolygons and a 19-page atlas. PBF scanning still took 89.984 s despite the network cache. Compare 229.247 s in the first pass before GDAL coarse tag filtering. Different load and output modes prevent strict comparison. Cached downloads do not cache processed layers.
