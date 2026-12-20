# Phase 3C verification procedures

## QGIS tools and reference values

[PyQGIS cases](../../../tests/qgis_workflows.py) exercise menu dispatch with a real canvas and layers. File pickers, input prompts and the small interface fixture are automated. The Desktop harness additionally clicks the installed action, opens Home and the editor, loads native layers, checks Processing registration and closes via the main window. Never run the harness on a personal profile. It clears the test project.

| Tool or operation | Reference or invariant | Automated case |
|---|---|---|
| 1 CSV import | Three XY points. Reject invalid longitude, latitude and NaN. | setUp, longitude_bounds_and_projected_metres, geographic_csv_bounds, invalid_csv |
| 2 CSV export | Preserve text IDs, empty attribute handling | export_points, null_id_export |
| 3 CRS | UTM zone 35N at 500000,0 maps to 27°E on the equator. Z stays −4.125 m. Web Mercator X equals Rλ | independent_grid_and_z, reprojection, projected_point_report |
| 4 Length/area | Equatorial degree 111319.49 m, WGS84 unit square at equator 12308778361.47 m² | measurements |
| 5 Count | One layer, three records | inventory |
| 6 PDF map | One real page plus raster inspection via Poppler | map_pdf |
| 7 Data check | Coincident XY on features 1 and 3 | duplicate_check_in_both_languages |
| 8 Resection | Example E=N=1000. Additional independent rays from (40,60) with 12° rotation | worked_resection, test_phase3c.FieldControls |
| 9 DEM | 42 − 35 = 7 m. NoData must not become zero | dem_comparison |
| 10 Repeat survey | All four states plus inclusive 3-4-5 cm and 2 cm vertical boundary | repeat_survey_dialog, json_repeat, test_workflow |
| 11 Traverse | Closed N100 E101 S100 W100 loop has +1 m E error. Each correction is −length/401 | traverse_dialog, test_phase3c.FieldControls |
| 12 Stations | Exact start, end and decimal intervals | alignment_stations, station_interval_at_decimal_endpoint |
| 13 Segments | (3,4) yields 5 m and atan(3/4) = 36.86989765° clockwise from north | segment_azimuths |
| 14 Corners | Four outer, three inner, no duplicated closing vertex | corner_schedule |
| 15 Stakeout | (10,20) plus 25 m east gives (35,20) | stakeout |
| 16 Offset | Perpendicular projection onto a right-angle alignment | chainage_and_offset |
| 17 Grades | Signed rise divided by horizontal distance, missing Z rejected | signed_grades, grade_rejects_missing_z |
| 18–19 Services and rates | Independent strict rectangle inclusion and equal-area squares, A–D counts 2/0/1/1. Zero and missing denominators yield no rate | neighborhood_services, service_boundaries_and_cancellation, atlas_against_independent_rectangles |
| Visual automation | Round trip every template, edit port references, undo and reject backward connections | builder_templates, builder_edit |
| Reports | All nine paths. Count CSV and JSON rows, check PDF trailer, 51 segments over three detail pages and a summary | reports, document_recovery |
| Atlas | Four pages, individual files, actual image marker runs per page, extents and unchanged original layout | atlas, atlas_against_independent_rectangles |

## Reproduction and limitations

Run commands from [AGENTS](../../../AGENTS.md). Use coverage.py with CI's existing omit pattern, the host run with --include='*/survey_tools/*' and separate COVERAGE_FILE locations. Combine the two data files with coverage combine, then coverage report -m. These are measured statements only. Run bash tests/desktop_cycles.sh 20 in the Linux QGIS environment with Xvfb, xauth and Poppler. Reinstall the ZIP into the isolated profile between launches. The 20 processes reuse one profile to surface persisted-state failures. The default and Night Mapping screenshots use real QGIS windows. QT_SCALE_FACTOR=1.5 simulates scaling in Xvfb. Physical displays and assistive reading software were not involved.

[An initial cycle failed](first-failure.txt) on the active-unload assertion. A nested event loop can defer outer-loop deleteLater messages. Drain already-posted deletes before waiting, retaining the original disposal and no-output assertions. The plugin also handles destruction without an executed signal. A separate controlled QObject disposal test exercises this fallback. The precise signal sequence in the earlier failure was not captured. No hard process exit is used on a successful desktop run. Failure exits remain nonzero. The stress log measures from cancellation request to event loop return for the synthetic 50k-row case, not latency of arbitrary native algorithms.

Fault injection covers read-only and full storage, permission denial and unavailable hard links. The child-process interruption test exits inside an isolated staged write. Forced interruption can leave temporary files. No actual physical volume was filled. Production storage, uncapped inputs, multi-process writers and actual laptop sessions are outside the automated assurance.
