# Statement coverage

[Combined](combined.txt) · [Standalone](coverage.txt) · [Host](qgis-coverage.txt)

3,997 of 4,399 measured statements, 90.86%. 3C measured 2,924 of 3,214, 90.98%. The denominator changed with new code.

| Area | Displayed coverage |
|---|---:|
| Workflow engine | 97% |
| Batch | 98% |
| Quality / rules | 91% / 100% |
| Monitor / recovery | 91% / 91% |
| Excel / report maps | 99% / 94% |
| Presets / wizard | 99% / 92% |
| Existing builder including new edits | 85% |

Use separate coverage.py data files. Run standalone discovery with the existing CI omit pattern for test files and the host suite with --include='*/survey_tools/*' in system Python. Combine using coverage combine, then coverage report -m. Coverage includes executed sources. Desktop cycles, generated artifacts, OS libraries and authoring scripts are outside this metric. See missing lines for drag gestures, file pickers, provider errors and interruption branches. High coverage cannot demonstrate every geometry or deployment case.
