#!/bin/sh
# Builds XPPLab-Linux-x86_64.AppImage from the install tree that the
# Linux tarball is made of (the CMake "app" component).
#
# usage: tools/make_appimage.sh BUILD_DIR [OUTPUT_DIR]
#   BUILD_DIR   a finished build (cmake --build), made on the oldest supported
#               system (Ubuntu 22.04): the AppImage has the same glibc baseline
#               as the tarball. OUTPUT_DIR defaults to BUILD_DIR.
# Needs: cmake, curl, sha256sum and desktop-file-validate (desktop-file-utils).
# Runs appimagetool with --appimage-extract-and-run, so FUSE is not needed.
set -eu

# appimagetool, pinned. To update: download the new file, compute its
# SHA-256 yourself, and change both lines.
APPIMAGETOOL_VERSION=1.9.0
APPIMAGETOOL_SHA256=46fdd785094c7f6e545b61afcfb0f3d98d8eab243f644b4b17698c01d06083d1
APPIMAGETOOL_URL=https://github.com/AppImage/appimagetool/releases/download/$APPIMAGETOOL_VERSION/appimagetool-x86_64.AppImage
RUNTIME_VERSION=20251108
RUNTIME_SHA256=2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d
RUNTIME_URL=https://github.com/AppImage/type2-runtime/releases/download/$RUNTIME_VERSION/runtime-x86_64

[ $# -ge 1 ] && [ $# -le 2 ] || { echo "usage: $0 BUILD_DIR [OUTPUT_DIR]" >&2; exit 2; }
src=$(cd "$(dirname "$0")/.." && pwd)
build=$(cd "$1" && pwd)
out=${2:-$build}
mkdir -p "$out"
out=$(cd "$out" && pwd)
[ "$(uname -m)" = x86_64 ] || { echo "only x86_64 is supported" >&2; exit 1; }
command -v desktop-file-validate >/dev/null || {
    echo "install desktop-file-utils to validate the AppImage desktop entry" >&2
    exit 1
}

work=$(mktemp -d)
trap 'rm -rf "$work"' 0
appdir=$work/XPP_Lab.AppDir

# The same files as the tarball, in one folder: the binaries find the engine,
# SDL, examples/ and python/ beside themselves.
cmake --install "$build" --component app --prefix "$appdir/usr/lib/xpplab"
test -x "$appdir/usr/lib/xpplab/xpplab"
mkdir -p "$appdir/usr/bin" "$appdir/usr/share/mime/packages" \
         "$appdir/usr/share/applications" "$appdir/usr/share/icons/hicolor/512x512/apps"
ln -s ../lib/xpplab/xpplab "$appdir/usr/bin/xpplab"

cp "$src/packaging/linux/AppRun" "$appdir/AppRun"
chmod +x "$appdir/AppRun"
cp "$src/packaging/linux/xpplab.desktop" "$appdir/xpplab.desktop"
cp "$src/packaging/linux/xpplab.desktop" "$appdir/usr/share/applications/xpplab.desktop"
cp "$src/packaging/linux/xpplab.xml" "$appdir/usr/share/mime/packages/xpplab.xml"
cp "$src/app/resources/icon.png" "$appdir/xpplab.png"
cp "$src/app/resources/icon.png" "$appdir/.DirIcon"
cp "$src/app/resources/icon.png" "$appdir/usr/share/icons/hicolor/512x512/apps/xpplab.png"

tool=$work/appimagetool.AppImage
runtime=$work/runtime-x86_64
curl -fsSL --retry 3 "$APPIMAGETOOL_URL" -o "$tool"
curl -fsSL --retry 3 "$RUNTIME_URL" -o "$runtime"
printf '%s  %s\n' "$APPIMAGETOOL_SHA256" "$tool" "$RUNTIME_SHA256" "$runtime" | sha256sum -c -
chmod +x "$tool"

file=$out/XPPLab-Linux-x86_64.AppImage
ARCH=x86_64 "$tool" --appimage-extract-and-run --runtime-file "$runtime" "$appdir" "$file"
echo "$file"
