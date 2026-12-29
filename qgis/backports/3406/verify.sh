#!/usr/bin/env bash
# Test the exact backport against matching Linux QGIS 3.40.6 development files.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
source_file=${1:?Pass the original qgsauthconfigurationstoragedb.cpp}
dev=${DEV_ROOT:-/usr}
inc=$dev/include/qgis
qt=$dev/include/x86_64-linux-gnu/qt5
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/src/core/auth"
file=src/core/auth/qgsauthconfigurationstoragedb.cpp
cp "$source_file" "$tmp/$file"
cd "$tmp"
echo "ab1a2dd2005189da34fa1ec4c1838ef6b7daff1ebc3717d94d2831d400964288  $file" | sha256sum -c -
cp "$file" original.cpp
git apply "$here/auth-exit.patch"
echo "2eac729278d6ff921d2f7a05d49393058ea5254a251c834ecb30806db12640c2  $file" | sha256sum -c -
includes=(-I. -I"$inc" -I"$dev/include/Qca-qt5/QtCrypto" -I"$qt")
for module in Core Sql Gui Network Xml Widgets PrintSupport; do
  includes+=("-I$qt/Qt$module")
done
"$dev/lib/qt5/bin/moc" "${includes[@]}" "$inc/qgsauthconfigurationstoragedb.h" -o moc_qgsauthconfigurationstoragedb.cpp
libs=(-l:libqgis_core.so.3.40.6 -l:libQt5Core.so.5 -l:libQt5Sql.so.5 -l:libQt5Network.so.5 -l:libQt5Gui.so.5)
build() {
  g++ -std=c++17 -fPIC "${includes[@]}" "$here/lifetime.cpp" "$@" "${libs[@]}" -o probe
}
if [[ ${CHECK_INSTALLED:-0} == 1 ]]; then
  build
  ./probe
  exit 0
fi
build original.cpp
rc=0
./probe 2>control.log || rc=$?
if [[ $rc != 1 ]] || ! grep -Fxq 'Failed at iteration 0' control.log; then
  cat control.log >&2
  echo 'Unexpected negative control result' >&2
  exit 1
fi
echo 'Original implementation failed the receiver check as expected'
build "$file"
./probe
