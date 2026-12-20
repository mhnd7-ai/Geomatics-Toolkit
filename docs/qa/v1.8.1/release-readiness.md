# Promotion gates

- [x] Dedicated branch from main after PR #40. Runtime [commit and digest](candidate.txt) frozen. Experimental flag retained.
- [x] Desktop provider, original dialogs, templates, reports and project regression probes on Linux. [Coverage](coverage.md), [security](security.md) and [performance](performance.md).
- [ ] Confirm final push, PR checks, downloadable artifacts and conflict status on the current GitHub head. Use the live PR for post-commit evidence.
- [ ] One Windows QGIS 3.44.16 and Excel session using the [blank checklist](FINAL_ACCEPTANCE_CHECKLIST.xlsx).
- [ ] Review the remaining [constraints](limitations.md), especially local recovery, dense maps and high-DPI behavior, and obtain explicit owner approval.

Never infer release authorization from CI. No stable publication, automatic merge, marketplace action or tag. A changed runtime requires a new archive digest and focused retesting.
