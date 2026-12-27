# E6 · Profile sessions and interrupted groups

Use Presets → Save profile session before starting. This optional single slot stores paths, fields and local polygons in plaintext QGIS profile settings (4 MiB document limit). Use Clear history to remove it. Exported atlas/1 presets remain separate. Restore profile session can relink a moved input with matching content. Restore the same boundary editions and explicitly recheck licenses and network mode.

For a trusted interrupted grouped output folder, restore the original selection, options and output path, then choose Resume interrupted groups. Each completed group has a file inventory checksum committed atomically under an advisory lock. Changed completed outputs or input signatures stop reuse. A partial group is recomputed in a new folder, retaining previous files. Completed runs with failures still use Retry failed groups. Ungrouped jobs and individual operations inside a group restart from scratch. The checkpoint verifies local files, selected boundaries and options. It cannot pin changing remote data or guarantee an identical external environment. Checksums detect accidental changes, not forged journals.

The packaged test interrupts the second group after an actual GeoPackage is written, checks refusal after edits, then counts calls on resume. It simulates interruption without killing QGIS.
