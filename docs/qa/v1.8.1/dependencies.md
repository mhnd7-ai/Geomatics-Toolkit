# Dependency disposition

[Open heads](bot.tsv) and [latest rollups observed](bot-checks.tsv) match the dependency heads analyzed in [3C](../phase3c/dependencies.md) with [upstream links](../phase3b/dependencies.md). No constraint changes in this patch. No Dependabot branch modified. #22 is separate CAD QA.

| PR | Recommendation | Reason |
|---|---|---|
| 26 download-artifact 8 | Manual verification | Current checks green where run. Exercise the tag-only consumer with staged archives separately. |
| 27 upload-artifact 7 | Manual verification | One failed check, prior audit timeout. Retest upload/download and checksums before approval. |
| 28 setup-python 7 | Safe for separate review | Existing Python matrix passes. |
| 29 checkout 7 | Safe for separate review | Hosted checks pass. Keep existing permissions. |
| 30 pyproj 3.8 | Incompatible universal floor | Python 3.12 minimum, two failures and one cancelled. Preserve 3.10 resolution. |
| 31 coverage 7.18 | Requires changes | Requires Python 3.11 or later. Use a marker if retaining 3.10 development installs. |
| 32 pip-audit 2.10.1 | Safe for separate review | Python 3.10 minimum. Current checks green where run. |
| 33 Bandit 1.9.4 | Safe for separate review | Python 3.10 minimum. Candidate scan also uses 1.9.4. |

No new runtime library. The QGIS plugin uses the host provider, PROJ and Qt. MIT openpyxl is an independent verifier outside the ZIP.
