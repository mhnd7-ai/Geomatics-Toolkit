# Security review

[Scan log](security.txt) · [Bandit production](bandit.json) · [QA tools](kit-bandit.json) · [runtime CycloneDX](sbom.json) · [packages](tools.txt)

Bandit medium severity and confidence thresholds, Ruff F/E9, pip check and strict pip-audit of requirements.txt passed. No reported known vulnerability in the resolved runtime set at scan time. OS packages, system QGIS, Office, browser downloads and unrelated plugins are outside that result. No new runtime dependencies. Local release staging verified checksums and byte equality without a release tag.

Use trusted local directories with a single writer. The schema limits workflow size and operations. Do not run unknown approved JSON. SHA-256 detects accidental changes, not malicious replacement of data and receipts together. Advisory recovery locking cannot protect against unrelated writers or network filesystem semantics. Keep inputs immutable. Reports contain feature values. Diagnostics preserve raw rejected records in JSON Lines. History is opt-in and session discovery separately retains local paths. Uncheck discovery to clear its pointer. Private workflow reports contain file basenames and step IDs. Do not post raw work logs.

XLSX uses typed numbers and escaped inline strings. Formula-like text is data. Machine CSV is for interchange, not automatic interpretation as formulas. Import untrusted CSV as text. Protected publication stages complete collections and avoids replacement. Review the limitations ledger for fallback copy visibility and recovery after storage errors.
