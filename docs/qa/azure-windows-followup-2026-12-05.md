# Azure Windows QA follow-up — 2026-12-05

## Scope and evidence

Reviewed `docs/qa/README.md` on main (file blob `11670ddc03c10c5e58f441c6a48db39acde5e43b`). Used the existing authenticated Azure portal session to inspect Compute infrastructure > Virtual machines. The rendered inventory showed **No virtual machines to display** and **Showing 0 of 0**. The subscription filter showed Select All selected and one available subscription selected; type, resource group and location were all unrestricted. This observation is limited to the current directory and accessible subscription scope; it does not establish that no machines exist in other accounts or directories.

No machine was started, no resource was created, and no application was launched. No credentials or account identifiers are included in this report. The portal home also could not load credit information, so available credit and billing eligibility were not verified.

## Actual execution results for this follow-up

| Program | Result | Required acceptance work from the QA report |
|---|---|---|
| QGIS Desktop (Windows) | BLOCKED — no accessible Windows VM; no new run | Windows ZIP installation, desktop actions, rendered map and keyboard/RTL checks. Existing Debian evidence remains historical. |
| AutoCAD | BLOCKED — no accessible Windows VM; installation/license unknown | GEOMDIST 5-unit result and cancellation; GEOMIMPORTXYZ three POINT entities including negative Z and malformed-row atomicity; GEOMLAYERLENGTHS total 7; GEOMSHEETS layout copies and collision handling. |
| Civil 3D | BLOCKED — no accessible Windows VM; installation/license unknown | PNEZD import and COGO grade: 50 m, +2%, reverse -2%, coincident XY undefined. |
| ArcGIS Pro | BLOCKED — no accessible Windows VM; installation/license unknown | Toolbox/import PointZ validation, elevation audit with nulls, ordinary layout PDF export and map-series exclusion. |
| PIX4Dmapper | BLOCKED — no accessible Windows VM; installation/license unknown | Native control-file import; CRS, point 101 coordinates, labels and signed height. |
| Metashape | BLOCKED — no accessible Windows VM; installation/license unknown | Native control-file import; CRS, point 101 coordinates, labels and signed height. |
| Toolkit Tk window (Windows) | BLOCKED — no accessible Windows VM; no new run | Native file chooser/cancellation and Windows scaling/accessibility. |

BLOCKED is not FAILED or PASSED. No new command logs, screenshots of application execution, product builds, CRS settings or observed output values exist because application execution did not start. Prior automated and Debian results in README.md were not rerun or relabelled.

## Resume requirements

Provide access to an existing suitable Windows machine, or approve a concrete priced VM configuration before creating a paid resource. Before provisioning, verify subscription/credit, region and quota, VM and disk costs, desktop access method and its costs, spending limit and shutdown plan. Confirm availability and licensing of each proprietary application. Once a host is available, record the tested repository commit, product build, fixture, CRS and horizontal/vertical units, actual values, command transcript and screenshot for every executed case as required by README.md.
