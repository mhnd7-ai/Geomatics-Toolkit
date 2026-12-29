# Geomatics Toolkit contributor guide

اقرأ [خطة الأتمتة](ROADMAP.md) عند العمل على المحرك. استخدم بيانات تجريبية واحفظ الملفات الأصلية. وضّح للمراجع ما اختبرته فعليًا داخل كل برنامج.

## Find the right code

- Start with [CONTRIBUTING.md](CONTRIBUTING.md), [usage examples](USAGE.md) and the relevant tests. Check the current branch and local changes before editing. Keep unrelated work intact.
- Survey Tools lives in `survey_tools/`. Keep QGIS imports behind the host boundary. The lazy import in `survey_tools/__init__.py` lets ordinary Python tests import survey calculations without Qt or QGIS.
- Reuse `survey_tools/survey_records.py`, `repeat_survey.py` and `traverse.py` for survey logic. The plugin dialog in `survey_tools/plugin.py` dispatches by stable tool ID. Keep historical Home IDs compatible. Check field visibility, labels and action order in both languages after UI changes.
- Standalone QGIS console scripts live under `qgis/`. They can import root modules that are absent from the installed plugin. Test imports against the packaged plugin.
- AutoCAD source, UI, help and the package manifest live in `autocad/`. Check `PackageContents.xml` before describing a command as bundled. Follow [the review checklist](autocad/MARKETPLACE.md) for installation, ribbon and F1 checks.
- For automation work, use [ROADMAP.md](ROADMAP.md) to identify the requested milestone. Future items are proposals.

## Protect survey data

- Use synthetic or anonymized fixtures. Keep credentials, publisher details and private coordinates out of commits, logs and screenshots. Follow [SECURITY.md](SECURITY.md) for private reports.
- Preserve IDs, precision, field order and Z where supported. Distinguish the plugin's `id,x,y` format from numbered survey records with elevation and headerless CAD XYZ. Document any intentional dimensional conversion.
- Validate the CRS and units required by each operation. Confirm a common vertical datum before comparing heights. Preserve the distinction between missing and zero values.
- Keep originals intact. Validate destinations, write through temporary files where practical and clean up after errors or cancellation. Preserve existing overwrite prompts in interactive tools.

## Verify changes from the repository root

Use an isolated Python environment. CI exercises Python 3.10 and 3.12.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -v
```

Add regression cases for changed behavior. Select additional checks by scope.

| Change | Verification |
| --- | --- |
| Large file exchange | `python tests/large_exchange.py` checks exported rows. Treat timings as observations. |
| Tk window | `python tests/field_exchange_window.py` requires a graphical session. |
| QGIS | Run `python tests/qgis_workflows.py` with QGIS Python and Processing available. For packaged Desktop checks use [the CI setup](.github/workflows/tests.yml), including its fresh profile and environment variables. |
| AutoCAD bundle | `python -m unittest -v test_autocad_marketplace` checks package structure. Record actual AutoCAD version and manual results separately. |
| Release tooling | `python -m unittest -v test_plugin_package test_release_automation` and [release rehearsal](docs/github-automation.md). Use an empty staging directory. |

## Packaging and review

- The plugin builder collects top-level Python files in `survey_tools/` and selected metadata. New subdirectories or assets need explicit builder and package-test support. For plugin source changes, keep metadata and the tracked ZIP aligned using `python scripts/build_plugin.py dist`. Check the resulting diff because `dist/` is ignored for new files.
- Follow the [GitHub automation guide](docs/github-automation.md) for scans and releases. Keep QGIS and AutoCAD versions independent. Documentation-only changes do not require a new package.
- Use a focused branch and the [PR template](.github/pull_request_template.md). Report commands, results, host versions, skipped checks and remaining manual steps. Check CI on the latest commit. Leave merge and publication to the maintainer unless explicitly authorized.

For Phase 3, keep one executor in survey_tools/workflow.py and the scripts.workflow compatibility entry point. Pass a per-run registry to the planner. Workers must own their layers and contexts. Exercise the packaged editor, cancellation, duplicate destinations and both languages using the [batch guide](docs/batch.md).

For Phase 3D use [the host guide](docs/phase3d.md). Keep builder edits on the same v1 document and task runner. Test output recovery, filtered atlas pages and layout preservation. Ensure test-owned OGR layers close before provider shutdown. Capture screenshots only with synthetic data. Update [the ledger](docs/qa/phase3d/progress.md).
