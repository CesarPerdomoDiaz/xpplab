#!/bin/sh
# Run with an X11 display (for example, xvfb-run -a sh tests/appimage_check.sh ...).
set -eu

image=$(realpath "$1")
model=$(realpath "$2")
work=$(mktemp -d)
trap 'rm -rf "$work"' 0
chmod +x "$image"
cd "$work"

"$image" --appimage-extract >/dev/null
payload=squashfs-root/usr/lib/xpplab
test -x "$payload/xpplab"
test -x "$payload/xpplab-batch"
test -f "$payload/libxppe.so"
test -f "$payload/LICENSE"
test -f "$payload/examples/lecar.ode"
test -f "$payload/python/xpplab/__init__.py"
test -f squashfs-root/xpplab.desktop
test -f squashfs-root/usr/share/mime/packages/xpplab.xml

mkdir "Modelos ñandú"
external_model="$work/Modelos ñandú/mi modelo.ode"
cp "$model" "$external_model"

run_app() {
    XPPLAB_DOCUMENTS="$work" "$image" "$@" "$external_model" \
        --cmd run --cmd "auto steady iapp" --log "$work/app.log" \
        --screenshot "$work/app.bmp" --frames 10
    test -s "$work/app.bmp"
    grep -F 'Loaded mi modelo.ode:' "$work/app.log"
    grep -E 'AUTO computed [1-9][0-9]* points\.' "$work/app.log"
}

run_app --appimage-extract-and-run
if [ -r /dev/fuse ] && [ -w /dev/fuse ]; then
    rm "$work/app.bmp" "$work/app.log"
    run_app
else
    echo "FUSE mount unavailable; tested the AppImage through extraction."
fi
