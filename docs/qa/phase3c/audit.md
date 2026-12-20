# Post-merge audit

Compared the merged tree with #38 and checked local worktrees, remote heads, stash and post-merge Actions. [Inventory](inventory.txt) covers every tracked path on c7a109e. Parsed Python .py/.pyw syntax, JSON and XML and tested ZIP CRCs. Reviewed the runtime, packaging and automation paths, QA history and documentation. Legacy binary/media content, OS libraries and proprietary host behavior were not exhaustively inspected.

| Severity | Observation | Action |
|---|---|---|
| High | A report/atlas destination named workflow-report.json passed planning. A later log write could fail after outputs were published. | Reserve that name case-insensitively across all datasets before any handler runs. |
| High | XY import accepted impossible longitude values on geographic inputs. | Require conventional longitude in [-180,180] and latitude in [-90,90]. Normalize wrapped longitudes before import. Projected metres remain unrestricted by angular limits. |
| Medium | A rejected run after success retained 100% and old node states. | Reset both before preflight on idle editors. |
| Medium | The old desktop harness forcibly exited after unload and could not detect exit failures. | Close the main window using the Qt event loop on success. Keep the nonzero failure path and timeout. Test worker cancellation during unload. |
| Medium | Peak native XY memory remained high. | Request geometry only for validation. Measure separately from ordered comparison. |
| Residual | Active project layouts render synchronously. Custom style overrides, native cancellation latency, retained memory and long sessions require desktop review. | Keep experimental status. Local single-writer output directories only. |
| Residual | The plugin still uses positional menu dispatch, English workflow IDs and parameter keys. The validation fallback on filesystems without links cannot guarantee atomic visibility. | Preserve compatibility. Review UI and file recovery manually. |

The original failing checks were a missing exception for both invalid longitude and reserved output, and progress 100 instead of 0. The new tests retain these checks. See the final logs. Existing AutoCAD, Civil 3D, ArcGIS and standalone integrations were left at their previous versions. Their respective host applications are outside the QGIS verification results.
