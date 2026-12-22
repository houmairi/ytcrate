#!/bin/sh
# dist/ytcrate (PyInstaller, Linux) -> dist/ytcrate-linux.AppImage.
# Needs appimagetool: APPIMAGETOOL=/path/to/appimagetool packaging/appimage.sh
set -eu
cd "$(dirname "$0")/.."
appdir=build/AppDir
rm -rf "$appdir"
mkdir -p "$appdir/usr/bin"
cp -a dist/ytcrate/. "$appdir/usr/bin/"
cp packaging/ytcrate.desktop packaging/ytcrate.svg "$appdir/"
cp packaging/ytcrate.svg "$appdir/.DirIcon"
cat > "$appdir/AppRun" <<'RUN'
#!/bin/sh
# The app runs itself for its helpers (--analyse …): $APPDIR stays mounted while it runs
exec "$APPDIR/usr/bin/ytcrate" "$@"
RUN
chmod +x "$appdir/AppRun"
ARCH=x86_64 "${APPIMAGETOOL:-appimagetool}" --no-appstream "$appdir" dist/ytcrate-linux.AppImage
