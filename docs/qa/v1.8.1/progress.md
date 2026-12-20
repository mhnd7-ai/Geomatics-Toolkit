# Final stabilization · fix/v1.8.1-final-qgis-stabilization

Base 31b303a after merged #38, #39 and #40. Both main push checks passed. Read the ledger in sequence, use git log -1 for the current head. Resume at first open item. No owner testing before candidate and PR checks.
- 1. Inventory and baseline passed 74 Python, 60 host, Tk, exchange and desktop smoke. Next cleaning and validation. Parent 31b303a. Changed docs/qa/v1.8.1/baseline.txt docs/qa/v1.8.1/limitations.md docs/qa/v1.8.1/progress.md.
- 2. Preview, approval and quarantine passed 2 PyQGIS cases. Next spatial checks. Parent 45ce3b1. Changed survey_tools/automation.py survey_tools/metadata.txt survey_tools/quality.py survey_tools/reports.py survey_tools/rules.py survey_tools/survey_records.py survey_tools/workflow.py survey_tools/workflow_dialog.py tests/qgis_workflows.py survey_tools/diagnostic.py survey_tools/review_table.py.
- 3. Distinct counts regression and three host tests passed including A-D, date line and reversed geometries. Parent 1a494cf. Changed survey_tools/presets.py survey_tools/quality.py survey_tools/rules.py test_stabilization.py tests/qgis_workflows.py.
