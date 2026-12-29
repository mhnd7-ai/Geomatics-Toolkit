# QGIS 3.40.6 native shutdown backport

[Upstream QGIS change 7ccba1e](https://github.com/qgis/QGIS/commit/7ccba1eeb96337bef318b37203409aeb8f4a7c7b) by David Koňařík, GPL-2.0-or-later. The exact upstream diff binds the direct thread-finished handler to the lifetime of the storage it captures. Qt disconnects the handler when the storage dies. The original destructor already attempts explicit disconnection. This change does not rule out other exit races or prove the cause of historical crashes.

## Linux build

This is a host source patch. Installing Survey Tools cannot update a native QGIS library. Use an isolated build machine with the official QGIS Git tag and its [build prerequisites](https://github.com/qgis/QGIS/blob/final-3_40_6/INSTALL.md). From this directory run

```sh
bash build.sh /path/to/QGIS /path/to/new-build
```

The script uses a separate Git worktree, verifies both source hashes and builds Desktop with Python bindings into new-build/install. Keep the stock installation separate. Use the complete matching installation and a disposable profile for acceptance. Do not copy individual libraries into another QGIS install. QGIS 3.44.16 already contains the receiver change.

## Narrow regression test

On Debian trixie x86-64 with matching libqgis-dev 3.40.6, qtbase5-dev, qtbase5-dev-tools, libqt5sql5-sqlite, libqca-qt5-2-dev, Git and g++, run

```sh
bash verify.sh /path/to/QGIS/src/core/auth/qgsauthconfigurationstoragedb.cpp
```

The input must be the unmodified source. Only a temporary copy is patched. The two executables link the original or corrected translation unit against the same QGIS core and use in-memory SQLite. The first check disconnects the specific receiver to observe Qt's connection registration. Separate cases let the owner or worker finish first. To test a complete installed build instead, set CHECK_INSTALLED=1 and use matching development files and runtime library paths.

Local result on Linux with QGIS 3.40.6 and Qt 5.15.15 development files: the original receiver check failed as expected. Patched code passed 100 receiver checks, 100 owner-first and 100 worker-first exits. These are native component checks. The full Desktop build and the F7.7 shutdown matrix on this backport remain unverified. The plugin ZIP is unchanged.
