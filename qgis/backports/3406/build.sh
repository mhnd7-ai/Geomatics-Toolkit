#!/usr/bin/env bash
# Build into a NEW private prefix, never replace system QGIS.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
repo=${1:?Pass a QGIS Git checkout containing tag final-3_40_6}
output=${2:?Pass a new output directory}
mkdir "$output"
out=$(cd "$output" && pwd)
git -C "$repo" worktree add --detach "$out/source" refs/tags/final-3_40_6
cd "$out/source"
file=src/core/auth/qgsauthconfigurationstoragedb.cpp
echo "ab1a2dd2005189da34fa1ec4c1838ef6b7daff1ebc3717d94d2831d400964288  $file" | sha256sum -c -
git apply "$here/auth-exit.patch"
echo "2eac729278d6ff921d2f7a05d49393058ea5254a251c834ecb30806db12640c2  $file" | sha256sum -c -
cmake -S . -B "$out/build" -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$out/install" -DWITH_BINDINGS=ON -DWITH_DESKTOP=ON
cmake --build "$out/build" --parallel "${JOBS:-2}"
cmake --install "$out/build"
