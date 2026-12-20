# GitHub automation | أتمتة GitHub

## Continuous integration

`tests.yml` keeps the existing Python 3.10/3.12, QGIS 3.44.16 and Windows jobs, and also runs on manual dispatch and weekly (Monday 02:30 UTC). Python 3.12 reports line coverage for modules actually exercised by the ordinary Python unit suite. The `python-unit-coverage` artifact is not a QGIS, AutoCAD runtime or whole-project coverage measurement. No arbitrary coverage threshold is imposed before measuring a baseline.

`security.yml` runs on PRs, main pushes, manual dispatch and weekly (Monday 03:15 UTC). Bandit fails on medium/high severity findings with at least medium confidence in production Python sources; pip-audit checks the resolved runtime dependencies (including transitives) against its advisory service and emits a CycloneDX JSON software bill of materials (SBOM). Reports are retained as workflow artifacts even if a scan finds issues. A scan failure must be investigated; a clean result is not a guarantee of security. AutoLISP is not covered by Bandit. The AutoCAD builder accepts only its checked-in UTF-8 CUI XML and rejects DTD/entity declarations; the single B314 suppression is scoped to this guarded standard-library parse.

Dependabot is configured to propose weekly Python and GitHub Actions updates. Review those PRs rather than enabling automatic merges. If Dependabot is disabled in repository settings, enable it separately.

## Release workflow

For every PR, the release workflow builds assets and verifies checksums without creating a release or requiring write permissions. Review the `release-assets` artifact. For a release:

1. Update the QGIS metadata version and changelog, rebuild its tracked ZIP, and merge the approved PR.
2. Create a new `vX.Y.Z` tag pointing to an approved commit in main history. The tag must match the version in `survey_tools/metadata.txt`. Do not move or reuse existing published tags.
3. The tag workflow rebuilds and checks both packages, runs the reusable full test and security workflows, then creates a draft GitHub Release with the ZIP assets, SHA256SUMS.txt and release notes from the metadata plus GitHub-generated changes. Failures block draft creation. Existing releases are not overwritten.
4. Review the draft, checksums, release notes and desktop QA evidence manually before publishing it on GitHub.

AutoCAD packaging rebuilds and compares each member (including nested CUIX members) with the checked-in review package, then stages the exact checked-in ZIP bytes rather than depending on operating-system-specific ZIP metadata. The AutoCAD ZIP is the separately versioned **unsigned review bundle**, not a signed installer or proof of AutoCAD 2027 runtime testing. QGIS plugin repository submission and Autodesk Marketplace publication remain manual; this workflow has no store credentials. Release tag creation and release publication are maintainer actions.

To rehearse packaging locally (without any publishing or credentials), run:

```sh
python -m scripts.prepare_release --tag v1.6.0 --output /tmp/geomatics-release
cd /tmp/geomatics-release
sha256sum -c SHA256SUMS.txt
```

Use the current metadata version instead of the example when it changes. The destination must be new or empty.

## بالعربية

تُشغّل الاختبارات الحالية تلقائياً، مع تقارير تغطية بايثون وفحوص أمنية وجدولة أسبوعية. يُجهّز طلب الدمج حزم الإصدار للتحقق فقط. عند إنشاء وسم إصدار مطابق لبيانات QGIS ومن تاريخ الفرع الرئيسي، تُبنى الحزم ويُتحقق منها وتُشغّل الاختبارات والفحوص ثم يُنشأ إصدار **مسودة** للمراجعة. النشر النهائي في GitHub ومتاجر QGIS وAutodesk قرار يدوي. حزمة AutoCAD الحالية غير موقعة ومخصصة للمراجعة، وليست مثبت المتجر.
