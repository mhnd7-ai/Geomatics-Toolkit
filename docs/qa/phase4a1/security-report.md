# Security and distribution

[Bandit](bandit.json) checked production code at medium severity and confidence. [pip-audit and Ruff F/E9](checks.txt), [CycloneDX](sbom.json), [environment](tools.txt). pip check reported no broken requirements. No new pip dependency. Standalone pyproj is MIT licensed. GDAL/PROJ and QGIS remain host components. NumPy array support uses the host installation. The Python advisory check is not a vulnerability assessment of OS packages, QGIS, bundled native drivers, provider data or every optional driver.

TLS default certificate and hostname checks remain enabled. Workflow endpoints cannot supply arbitrary URLs. The administrator is responsible for the configured managed endpoint. Country codes, bounding boxes and selected tags are disclosed to selected providers when online. No telemetry or dataset uploads added. Recovery stores a hashed request identity and validators without account or URL fields. Output metadata includes source URLs and selection details. Review before sharing.

Archives, XML declarations, redirects, download budgets, invalid ranges, interrupted commits, cache contention, corruption and Unicode paths are exercised by the test suite. Defensive validation is not a parser sandbox. Only open trusted local files. Run current GDAL and QGIS versions. Confirm [attribution and redistribution](../../phase4/data-licensing.md) separately.
