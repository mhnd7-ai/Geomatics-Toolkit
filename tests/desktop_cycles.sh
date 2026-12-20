#!/usr/bin/env bash
# Run from the repository root on Linux with QGIS, xvfb, unzip and Poppler.
set -euo pipefail
cycles=${1:-20}
[[ "$cycles" =~ ^[1-9][0-9]*$ ]] || exit 2
scratch=$(mktemp -d)
echo "Isolated profiles and evidence: $scratch"
export QA_ROOT="$PWD" QT_QPA_PLATFORM=xcb
export PYTHONPATH="/usr/lib/python3/dist-packages${PYTHONPATH:+:$PYTHONPATH}"
version=$(sed -n 's/^version=//p' survey_tools/metadata.txt)
export QA_PLUGIN="$scratch/profile/profiles/default/python/plugins/survey_tools"
mkdir -p "$(dirname "$QA_PLUGIN")"
echo "cycle seconds exit cases" >"$scratch/cycles.txt"
for ((i=1; i<=cycles; i++)); do
    export QA_EVIDENCE="$scratch/run-$i"
    mkdir "$QA_EVIDENCE"
    if [[ -d "$QA_PLUGIN" ]]; then
        mv "$QA_PLUGIN" "$scratch/previous-$i"
    fi
    start=$(date +%s)
    unzip -q "dist/survey_tools-$version.zip" -d "$(dirname "$QA_PLUGIN")"
    timeout 90 xvfb-run -a qgis --nologo --noversioncheck --profiles-path "$scratch/profile" \
        --code "$QA_ROOT/tests/qgis_desktop.py" >"$QA_EVIDENCE/qgis.log" 2>&1
    grep -Fq 'Unloaded plugin. PASSED' "$QA_EVIDENCE/desktop.txt"
    count=$(awk '/Ran .*tests/{print $2}' "$QA_EVIDENCE/desktop.txt")
    [[ "$count" -gt 0 ]]
    echo "$i $(($(date +%s)-start)) 0 $count" | tee -a "$scratch/cycles.txt"
done
