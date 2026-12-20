# Security policy

Report suspected vulnerabilities privately using GitHub private vulnerability reporting if enabled, or request a private contact channel in an issue without disclosing exploit details. Do not post credentials, private survey coordinates or sensitive datasets. Include affected version, environment, reproduction steps using synthetic data, and impact. No response-time guarantee is made.

## Phase 3B local data

Use trusted projects, layouts, JSON and local files only. Layouts can contain expressions or remote content. Review workflow destinations and report metadata. Treat reports, logs, screenshots and coordinates as private. Home history is opt-in and clearable. Keep other processes away from output folders. A hard stop can leave staging files or an unfinished fallback copy. Verify the run log and output contents before distribution. Import CSV as text and prefer JSON for exact values.

## Local automation files

Use only reviewed workflows and private, single-writer output folders. Checkpoint hashes detect change and accidental corruption. They do not authenticate a hostile checkpoint author. Treat project files, working directories, execution reports, crash remnants, workbook contents and screenshots as sensitive. Review spreadsheet data before sharing. Prefer the typed XLSX output for untrusted text. CSV exports can be interpreted as formulas by a spreadsheet. See the [Phase 3D security assessment](docs/qa/phase3d/security.md).

For experimental QGIS 1.8.1, keep approval files, local recovery paths and diagnostic row data private. Use local storage and review [checkpoint trust and spreadsheet handling](docs/qa/v1.8.1/security.md) before sharing results.
