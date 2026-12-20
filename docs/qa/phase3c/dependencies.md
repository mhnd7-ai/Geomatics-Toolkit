# Dependency and security gate

Reviewed current open [bot revisions and check rollups](bot-heads.tsv), their changed constraints/actions and [previous release-note analysis with upstream links](../phase3b/dependencies.md). No PR edits. Existing CI runs belong to the bot commits. Action upgrades in combination and the tag-only execution remain untested.

| PR | Decision | Verification |
|---|---|---|
| #26 download-artifact 8 | Manual verification | Only the tag path downloads the named artifact. Check extraction and digest validation without a production tag. |
| #27 upload-artifact 7 | Manual verification | Existing audit failure was a timeout. Verify clean run and multi-file archive handling with #26. |
| #28 setup-python 7 | Safe to merge following current checks | Uses explicit pip installs. Prior Python matrix green. |
| #29 checkout 7 | Safe to merge following current checks | Standard events, no pull_request_target. Use current hosted runners. |
| #30 pyproj 3.8 | Incompatible as universal minimum | PyPI requires Python ≥3.12. Existing failures at 3.10. Keep 3.6 floor. Host QGIS uses its own PROJ. |
| #31 coverage 7.18 | Requires changes | PyPI ≥3.11. Use version markers or formally restrict development tools to 3.11+. |
| #32 pip-audit 2.10.1 | Safe to merge following current checks | PyPI ≥3.10. Runtime SBOM generated successfully. |
| #33 Bandit 1.9.4 | Safe to merge following current checks | PyPI ≥3.10. Existing medium/high threshold passes. |

Rechecked version-specific PyPI metadata. Isolated 3.12 environment with the four proposed Python versions passed pip check and 68 cases before adding kit tests. [Security and packaging output](security.txt) · [SBOM](sbom.json) · [Bandit](bandit.json). Known low-severity XML warnings in CAD build code remain. No changes to the CAD artifact or CI thresholds. Results do not attest system dependencies or third-party QGIS plugins.
