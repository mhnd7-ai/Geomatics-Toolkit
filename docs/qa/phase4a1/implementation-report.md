# 1.9.1 Experimental

Started from c5b10a395ccaf1c4621d456e7221916bcb206cd3 (#42, merged). Post-merge [tests](https://github.com/mhnd7-ai/Geomatics-Toolkit/actions/runs/50751550946) and [security](https://github.com/mhnd7-ai/Geomatics-Toolkit/actions/runs/50751550924) succeeded. Local baseline 86 standalone and 77 PyQGIS passed. The previous selector lacked a review stage, the raster importer checked headers, interrupted transfers lost state, and cached PBFs still needed a national decode.

The existing operation registry owns execution, cancellation and workflow v1 schemas. Five additional Processing operations cover sites from local OSM, reference places, source reconciliation, duplicate and administrative review. Local polygon raster zoning also has a geo_zone workflow binding. [Usage and sample parameters](../../phase4/architecture.md). Geo checkpoints carry the new operation version to avoid silently reusing incompatible outcomes. Source files are read separately and results staged in new folders.

Data changes stay within the QGIS package. The program does not create a new scheduler, service, AI client or interactive selector. The review contract is an explicit source, date or version and scoped identifier plus alternatives. An unresolved parent must remain visible as a candidate.

Before depending on any provider, consult [provider evidence](provider-validation.md), [remaining limits](remaining-limitations.md) and [rights](../../phase4/data-licensing.md).
