# Retry scope

[Final package test](retry.txt) injected one group failure and a separate category failure. Both attempts were marked failed. Retrying the failed subset in a new directory left the earlier successful file unchanged. [Simulated 502](replay.txt) and [actual 502](overpass.txt) are distinct. User choice is required for fallback. No universal mid-GDAL resume or automatic validation of every disconnected dependency. Never infer success from an orphaned partial file.
