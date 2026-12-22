# Security and licences

The release rehearsal verified staged SHA-256s. [Package inventory](package.txt) checked unique paths, CRC, source byte equality, all Python modules, metadata and a byte-identical rebuild. No bundled extracts, credentials, temporary datasets or development dependencies. Existing synthetic archive and cache defenses remain under [host tests](host.txt). [Bandit](bandit.json) ran at medium severity and confidence, [Ruff F/E9 and pip-audit](checks.txt) passed, pip check reported no broken requirements. [SBOM](sbom.json) covers requirements.txt, not the whole QGIS distribution. No new runtime dependencies. Existing pyproj is MIT, QGIS supplies Qt/GDAL. No API keys or telemetry introduced.

Network access requires explicit online mode. Search terms stay local. Retrieval can disclose the requested region to providers. Presets exclude file paths and raw connection details. Geographic selections and export metadata are sensitive even without credentials. Use trusted local datasets. Unknown licence combinations require review before redistribution.

Natural Earth public domain. geoBoundaries gbOpen requires attribution. HDX Egypt COD-AB source credits CAPMAS/OCHA. OSM © OpenStreetMap contributors, ODbL, city extracts from BBBike. Only counts and interface evidence are checked in. See [provider obligations](../../phase4/data-licensing.md). No legal certification.
