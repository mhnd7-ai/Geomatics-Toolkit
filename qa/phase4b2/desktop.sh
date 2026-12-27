#!/usr/bin/env bash
# Fresh Desktop profiles. Keep going after a failure to preserve the denominator.
set -eu
export QT_QPA_PLATFORM=xcb OPENBLAS_NUM_THREADS=1
mkdir -p evidence
failed=0
for mode in none 0 1 2 5 3 1 2 0 4 3 stress; do
  profile=$(mktemp -d)
  mkdir -p "$profile/profiles/default/python/plugins"
  export VERSION=1.10.1 MODE="$mode"
  script=probe
  if [[ $mode == none ]]; then
    VERSION=none
    MODE=1
  else
    unzip -q dist/survey_tools-1.10.1.zip -d "$profile/profiles/default/python/plugins"
  fi
  if [[ $mode == stress ]]; then
    [[ $SHARD == 1 ]] || continue
    script=stress
  fi
  file=$(mktemp "evidence/XXXXXXXX-$mode.log")
  status=0
  export ATLAS_PROBE="$PWD/qa/phase4b1/$script.py"
  HOME="$profile" timeout -k 5 65 xvfb-run -a qgis --nologo --noversioncheck --profiles-path "$profile" --code "$PWD/qa/phase4b2/ready.py" >"$file" 2>&1 || status=$?
  mark='unloaded [0-9]'
  if [[ $mode == stress ]]; then mark='cycle 50 drawing'; fi
  if ! grep -Eq "$mark" "$file" || [[ $status != 0 ]]; then
    failed=1
    tail -n 15 "$file"
  fi
  echo "C_RESULT $mode $status $(grep -E "$mark" "$file" | tail -1)" | tee -a evidence/summary
done
exit "$failed"
