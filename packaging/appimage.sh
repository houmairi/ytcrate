#!/bin/sh
# dist/ytcrate (PyInstaller, Linux) -> dist/ytcrate-linux.AppImage.
# Needs appimagetool: APPIMAGETOOL=/path/to/appimagetool packaging/appimage.sh
set -eu
cd "$(dirname "$0")/.."
appdir=build/AppDir
rm -rf "$appdir"
mkdir -p "$appdir/usr/bin"
cp -a dist/ytcrate/. "$appdir/usr/bin/"
# The icon: the SVG for appimagetool and big sizes, the drawn PNGs (packaging/make_icons.py) for menus
# and task bars that integrate the AppImage; up to 32 px they show the simpler picture
cp packaging/ytcrate.desktop "$appdir/"
cp design/icon.svg "$appdir/ytcrate.svg"
cp ytcrate/assets/icons/ytcrate-256.png "$appdir/.DirIcon"
for png in ytcrate/assets/icons/ytcrate-*.png; do
    size=${png##*-}; size=${size%.png}
    mkdir -p "$appdir/usr/share/icons/hicolor/${size}x$size/apps"
    cp "$png" "$appdir/usr/share/icons/hicolor/${size}x$size/apps/ytcrate.png"
done
mkdir -p "$appdir/usr/share/icons/hicolor/scalable/apps"
cp design/icon.svg "$appdir/usr/share/icons/hicolor/scalable/apps/ytcrate.svg"
cat > "$appdir/AppRun" <<'RUN'
#!/bin/sh
# The app runs itself for its helpers (--analyse …): $APPDIR stays mounted while it runs
exec "$APPDIR/usr/bin/ytcrate" "$@"
RUN
chmod +x "$appdir/AppRun"
ARCH=x86_64 "${APPIMAGETOOL:-appimagetool}" --no-appstream "$appdir" dist/ytcrate-linux.AppImage
