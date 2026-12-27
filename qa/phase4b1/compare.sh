export PATH=/tmp/q16/x/usr/bin:/usr/bin:/bin PYTHONPATH=/usr/lib/python3/dist-packages QT_QPA_PLATFORM=xcb
for VERSION in "$@"; do
 export VERSION
 for MODE in 0 1 2 5 3 1 2 0 4 3; do
 export MODE
 f=$(mktemp -d)
 p=$f/profiles/default/python/plugins
 mkdir -p "$p"
 if [[ $VERSION != none ]]; then unzip -q dist/survey_tools-$VERSION.zip -d "$p"; fi
 start=$SECONDS
 timeout 90 xvfb-run -a qgis --nologo --noversioncheck --profiles-path "$f" --code "$PWD/qa/phase4b1/probe.py" >"$f/log" 2>&1
 echo "$VERSION $MODE $((SECONDS-start)) $? $f $(grep unloaded $f/log |tail -1)"|tee -a runs.log
 done
done
