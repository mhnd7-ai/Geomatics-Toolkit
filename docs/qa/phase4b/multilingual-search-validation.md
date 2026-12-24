# Name and ID checks

Standalone tests exercise Arabic, English, French, Spanish, Portuguese, Italian, German, Turkish, Japanese, Chinese, Korean, Greek, Cyrillic and Hindi strings. They check key normalization and ordering, not the existence of all official aliases. GUI cases C and D used الرياض and 東京, case I used São Paulo, restart used Sao Paulo. The search indexes only available fields. No public geocoder or query uploads.

See [regional alias exceptions](international-validation.md). The harness records the typed request's hit count before resolving the provider-specific selection. QA aliases are not hardcoded into the product.
