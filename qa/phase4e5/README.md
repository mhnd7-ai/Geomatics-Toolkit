# E5 · Height, offline collections and coverage

Use Point height under Output CRS. Enter longitude, latitude and metres. EPSG 4979 ↔ 9707 uses the locally installed EGM96 grid. Missing grids stop the operation. The number of displayed decimals does not convey survey accuracy. Atlas layers still use horizontal reprojection only.

In cache management use Pin / unpin with one group per line (up to 20). Blank removes all memberships. Export a group into a new directory. Use trusted data only and respect provider licences. The resulting directory is a standalone Cache root. For another profile, with QGIS closed, copy the contents into an empty survey-tools/atlas-v1 cache directory at the path shown by cache management. Enable offline mode and repeat the same requests with appropriate size limits. Include all required catalogues and datasets in the group. Derived indexes, user settings, local inputs and PROJ grids are separate. Export verifies copied data and never overwrites an existing directory.

Coverage uses hierarchical unions in batches of up to 64. Native operations within a batch can still take time. The tests verify geometry across batches, without a general memory or speed claim. Initial PBF decoding is unchanged.
