# PyInstaller: the downloadable app (folder build). From the repository root, after
# packaging/get_ffmpeg.py: python -m PyInstaller --noconfirm packaging/ytcrate.spec
# Out: dist/ytcrate/ (Windows, Linux), dist/ytcrate.app (macOS). See .github/workflows/build.yml.
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT / "packaging"))
import licences  # noqa: E402

ffmpeg = ROOT / "build" / "ffmpeg"
if not ffmpeg.is_dir():
    sys.exit("No build/ffmpeg: run packaging/get_ffmpeg.py first")
licence_folder = licences.collect(ROOT / "build" / "licenses", ROOT / "build" / "ffmpeg-licence")
# The release this build becomes (written by the workflow); without it the app does not update itself
version = ROOT / "build" / "version.txt"
# The icon files come from packaging/make_icons.py (design/icon.svg); the window icon is in ytcrate/assets
icon = ROOT / "packaging" / "ytcrate.ico"
icns = ROOT / "packaging" / "ytcrate.icns"
datas = [(str(licence_folder), "licenses"), (str(ROOT / "ytcrate" / "assets"), "ytcrate/assets")]  # assets: Jost (theme.py), window icon (app.window_icon), cover drawings (covers.py)
datas += [(str(version), ".")] if version.is_file() else []

a = Analysis(
    [str(ROOT / "packaging" / "ytcrate_main.py")],
    pathex=[str(ROOT)],
    # ffmpeg and ffprobe as binaries: on macOS they get signed like the rest
    binaries=[(str(f), "ffmpeg") for f in sorted(ffmpeg.iterdir())],
    datas=datas,
    # the helpers run through __main__.run, imported only when asked for
    hiddenimports=["ytcrate.app", "ytcrate.analyse", "ytcrate.ytdlp_fetch", "ytcrate.thumbs", "ytcrate.release", "certifi"],
    excludes=["tkinter", "unittest", "pydoc", "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ytcrate",
    console=False,  # a window app; the helpers' output still goes to the pipes QProcess gives them
    upx=False,
    target_arch=None,
    icon=str(icon) if sys.platform == "win32" else None,  # the .exe in the Explorer and the task bar
)
coll = COLLECT(exe, a.binaries, a.datas, name="ytcrate", upx=False)
if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="ytcrate.app",
        bundle_identifier="io.github.houmairi.ytcrate",
        icon=str(icns),
        info_plist={
            "CFBundleName": "ytcrate",
            "CFBundleDisplayName": "ytcrate",
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "12.0",
        },
    )
