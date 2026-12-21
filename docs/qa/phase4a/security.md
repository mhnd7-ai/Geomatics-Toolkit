# Security review

[Bandit](bandit.json) medium+ severity and confidence, pip check, strict pip-audit, Ruff F/E9, ZIP CRC, local distribution rehearsal and byte comparison passed. See [log](security.txt) and [CycloneDX](sbom.json). Audit scope is requirements.txt, not operating system or QGIS system libraries. No newly bundled dependencies or credentials. [Terms](../../phase4/data-licensing.md).

Approved HTTPS origins, default certificate verification, one constrained HDX signed redirect, bounded reads, identity-checked ranges, retry and quota limits. Explicit provider requests reveal IP and query metadata. Never upload local geometry. No telemetry. Logs omit signed URLs. Protect metadata files since settings may contain names or geographic bounds. Do not run unreviewed workflows. Offline mode is per request.

ZIP data extraction requires empty staging, rejects links, traversal, reserved names, duplicate paths and oversized archives. Driver allowlists and KML external reference checks reduce exposure but do not sandbox native decoders. Keep GDAL, PROJ and QGIS patched. Content hashes detect unexpected changes, not malicious publishers. Output collections require fresh directories. Power loss during publication may leave a partial directory. Preserve it, inspect and restart in a new folder.
