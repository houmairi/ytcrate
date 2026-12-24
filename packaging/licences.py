"""Collects the licences of everything inside the app into one folder (used by ytcrate.spec)."""

import glob
import shutil
import sys
from importlib import metadata
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FONTS = ROOT / "ytcrate" / "assets" / "fonts"
# Python packages inside the app: distribution name -> (what it is, licence, source)
PACKAGES = {
    "PySide6_Essentials": ("Qt for Python and Qt 6", "LGPL-3.0 (see LGPL-3.0.txt and ytcrate's LICENSE for the GPL it builds on)",
                           "https://code.qt.io/cgit/pyside/pyside-setup.git, https://download.qt.io/official_releases/qt/"),
    "shiboken6": ("Shiboken, part of Qt for Python", "LGPL-3.0", "https://code.qt.io/cgit/pyside/pyside-setup.git"),
    "numpy": ("NumPy, for BPM and key", "BSD-3-Clause and others (see its files)", "https://github.com/numpy/numpy"),
    "mutagen": ("mutagen, reads and writes tags", "GPL-2.0-or-later", "https://github.com/quodlibet/mutagen"),
    "certifi": ("certifi, CA certificates for downloading yt-dlp", "MPL-2.0", "https://github.com/certifi/python-certifi"),
    "pyinstaller": ("PyInstaller bootloader, starts the app", "GPL-2.0-or-later with the bootloader exception",
                    "https://github.com/pyinstaller/pyinstaller"),
}


def _licence_files(dist) -> list[tuple[Path, Path]]:
    """(file, where it goes in the package's folder): their paths below the .dist-info folder."""
    found = []
    for file in dist.files or []:
        name = file.name.upper()
        if any(word in name for word in ("LICEN", "COPYING", "NOTICE")) and not name.endswith(".PY"):
            parts = Path(str(file)).parts
            inside = Path(*parts[1:]) if parts[0].endswith(".dist-info") and len(parts) > 1 else Path(file.name)
            if inside.parts[0] == "licenses" and len(inside.parts) > 1:
                inside = Path(*inside.parts[1:])
            found.append((Path(dist.locate_file(file)), inside))
    return found


def _python_licence() -> Path | None:
    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    for pattern in ("LICENSE.txt", f"lib*/python{version}/LICENSE.txt", f"Resources/LICENSE.txt"):
        for match in glob.glob(str(Path(sys.base_prefix) / pattern)):
            return Path(match)
    return None


def collect(target: Path, ffmpeg_licence: Path | None) -> Path:
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    lines = [
        "ytcrate and what it contains",
        "",
        "ytcrate: GPL-3.0-or-later, see ytcrate-LICENSE.txt. Source: https://github.com/houmairi/ytcrate",
        "yt-dlp is not part of ytcrate: the app downloads it from yt-dlp's own releases once you agree.",
        "",
    ]
    shutil.copyfile(ROOT / "LICENSE", target / "ytcrate-LICENSE.txt")
    python = _python_licence()
    lines.append(f"Python {sys.version.split()[0]}: PSF License"
                 + (", see Python/LICENSE.txt" if python else ", https://docs.python.org/3/license.html"))
    if python:
        (target / "Python").mkdir()
        shutil.copyfile(python, target / "Python" / "LICENSE.txt")
    for name, (what, licence, source) in PACKAGES.items():
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        folder = target / dist.metadata["Name"]
        folder.mkdir(exist_ok=True)
        for file, inside in _licence_files(dist):
            if file.is_file():
                (folder / inside).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(file, folder / inside)
        if name in ("PySide6_Essentials", "shiboken6"):
            shutil.copyfile(HERE / "LGPL-3.0.txt", folder / "LGPL-3.0.txt")
        lines.append(f"{what} {dist.version}: {licence}. Source: {source}")
    shutil.copytree(FONTS, target / "Jost", ignore=shutil.ignore_patterns("*.ttf"))
    lines.append("Jost typeface (ytcrate/assets/fonts): SIL Open Font License 1.1, see Jost/OFL.txt."
                 " Source: https://github.com/indestructible-type/Jost")
    if ffmpeg_licence is not None and ffmpeg_licence.is_dir():
        shutil.copytree(ffmpeg_licence, target / "FFmpeg")
        lines.append("FFmpeg (ffmpeg, ffprobe): GPL-3.0-or-later, see FFmpeg/README.txt. Source: https://ffmpeg.org")
    (target / "README.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


if __name__ == "__main__":
    print(collect(ROOT / "build" / "licenses", ROOT / "build" / "ffmpeg-licence"))
