# F7.4 · Diagnostics and automatic recovery

Run **Inspect health and manage cache** (surveytools:geo_cache) in QGIS
with default options and a fresh output folder. Leave clear unset to avoid
deleting any entries. Open metadata.json and review cache_health and
session_health. The latter counts the last 256 events in this Python process.
Each Processing algorithm contributes a result. Some runs contribute several
events, such as a repair followed by success. Restarting clears the session
counters. The counters contain no exception text, input paths, IDs or geometry.
The ordinary cache entries and tool outputs can still contain provenance.
Keep them private.

| Symptom | Automatic action | Stop condition |
|---|---|---|
| Busy file or short Windows sharing lock | Retry the individual file operation after 50, 150 and 400 ms, respecting cancellation where available | Permission failure, full disk, persistent lock or existing exclusive destination |
| Late error writing survey CSV, CAD exchange or comparison report | Remove the staged file and leave the destination alone | Invalid data or publication failure |
| Interrupted atlas cache commit | At the next locked access, finish pending metadata only when the blob, size, key and digest match | A mismatch discards incomplete metadata. Invalid entries need a fresh download |
| Malformed provider failure counter | Reset that local counter. Preserve valid rate limits and cooldowns | Linked control files or unreadable storage |
| Stale atlas cache and failed request or invalid response | Recheck the same URL, kind, version, size, digest and supported format. Mark the receipt verified_fallback and stale | Explicit refresh, mismatched version, corrupt backup or unavailable entry. OSM/PBF follow their own route policy |
| geoBoundaries catalogue wrapper or column spelling changes | Accept a single data wrapper, case and underscore differences. Keep source bytes unchanged | Missing or ambiguous fields. Reject invalid responses before replacing a healthy copy |

The [census recovery rules](source-choice.md#f73--discovery-and-recovery)
continue to apply independently. OSM alternative providers require the
existing fallback options. A recovered stale layer is unsuitable for a
claim of current coverage until refreshed. If a cloud submission is uncertain,
check the recorded task ID before resuming. No automatic second submission
or whole workflow replay occurs.

Coverage includes the Survey Tools Processing entry points, shared Python
publication and cache helpers, workflow checkpoints, standalone survey exports
and layout PDF publication. The native AutoCAD commands, external services
and third-party applications are outside the recovery runtime. No patches
are downloaded or executed. Unknown schemas, invalid coordinates and
inconsistent counts still require review.

Run python -m unittest discover and tests/qgis_workflows.py in the matching
Python environments. The packaged --world run in qa/phase4c4/host.py also
injects a changed six-country catalogue, an outage and a missing metadata
rename in a private test directory. It separately exercises live census
downloads and administrative joins.
