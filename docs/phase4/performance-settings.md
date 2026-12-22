# Resource controls

Low memory is initial. Profiles set chunk and buffer values. Custom accepts 8–1024 MiB and 1–16384 records. Limit preview size independently. QGIS layers, native renderers, geometry unions and GDAL allocations remain outside that budget. Avoid large combined regions and repeated PBF decoding. Use prefiltered local datasets for very large extracts.

Cache manager verifies entries, shows versions, size, dates, location and free space. Removal requires confirmation. Enable refresh and repeat the chosen request to replace cached inputs. Partial transfers can resume through the original request when validators permit. To work offline, fetch all required catalogs, levels and feature archives in advance, clear refresh and replay with Offline checked. A saved preset is not a backup of cached data.
