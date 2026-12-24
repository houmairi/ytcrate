"""What differs between Windows, macOS, Linux and the downloadable (frozen) app. No Qt in here.

From a git checkout ytcrate runs its helpers as `python -m ytcrate.<module>`. The app built by
PyInstaller has no Python to run modules with: it runs itself with an option instead
(`ytcrate --analyse …`, `ytcrate --fetch-ytdlp …`, `ytcrate --fetch-thumbs …`, see __main__.py). It also brings its own
ffmpeg, which goes first on PATH so that yt-dlp and the analysis find it.
"""

import os
import ssl
import subprocess
import sys
from pathlib import Path

WINDOWS = sys.platform == "win32"
MACOS = sys.platform == "darwin"
# The options the frozen app runs its helpers with, and the modules they stand for
HELPERS = {"analyse": "--analyse", "ytdlp_fetch": "--fetch-ytdlp", "release": "--update", "thumbs": "--fetch-thumbs"}
VERSION_FILE = "version.txt"  # in the frozen app's bundle: the release it is (the build writes it)


def frozen() -> bool:
    """The downloadable app (PyInstaller), not a checkout."""
    return bool(getattr(sys, "frozen", False))


def helper(module: str, *args: str) -> list[str]:
    """Command line that runs one of ytcrate's helper modules (HELPERS) in a process of its own."""
    if frozen():
        return [sys.executable, HELPERS[module], *args]
    return [sys.executable, "-m", f"ytcrate.{module}", *args]


def bundle() -> Path | None:
    """The folder with the frozen app's files (PyInstaller's _MEIPASS), None from a checkout."""
    folder = getattr(sys, "_MEIPASS", None)
    return Path(folder) if folder and frozen() else None


def app_version() -> str:
    """The frozen app's version (a release: 2026.12.22.1), "" from a checkout or a build by hand."""
    folder = bundle()
    try:
        return (folder / VERSION_FILE).read_text().strip() if folder is not None else ""
    except OSError:
        return ""


def clean_environment(extra: dict | None = None) -> dict:
    """The environment to start another copy of the frozen app with: as its own program, not
    as a helper of this one (PyInstaller's and the AppImage runtime's settings are dropped)."""
    environ = dict(os.environ)
    for name in ("LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH"):  # PyInstaller keeps the original
        if f"{name}_ORIG" in environ:
            environ[name] = environ.pop(f"{name}_ORIG")
        elif frozen():
            environ.pop(name, None)
    for name in [n for n in environ if n.startswith("_PYI_") or n == "_MEIPASS2"]:
        del environ[name]
    environ["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return {**environ, **(extra or {})}


def setup_path():
    """Frozen app: its own ffmpeg first on PATH. macOS starts apps with a bare PATH, so the
    places Homebrew installs to (deno, node, a yt-dlp of the user's) come after it."""
    folders = []
    folder = bundle()
    if folder is not None and (folder / "ffmpeg").is_dir():
        folders.append(str(folder / "ffmpeg"))
    if MACOS:
        folders += ["/opt/homebrew/bin", "/usr/local/bin"]
    first = [f for f in folders if os.path.isdir(f)]
    rest = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p and p not in first]
    os.environ["PATH"] = os.pathsep.join(first + rest)


def ssl_context() -> ssl.SSLContext | None:
    """Frozen app: certifi's certificates. Its OpenSSL looks where the build machine keeps them,
    which may not exist here (another Linux, a Mac). None: the system's, as usual."""
    if not frozen():
        return None
    try:
        import certifi
    except ImportError:
        return None
    return ssl.create_default_context(cafile=certifi.where())


def mixxx_folders(home: Path | None = None, environ=None) -> list[Path]:
    """Where Mixxx keeps its settings and mixxxdb.sqlite on this system, most likely first."""
    home = Path.home() if home is None else Path(home)
    environ = os.environ if environ is None else environ
    if WINDOWS:
        local = environ.get("LOCALAPPDATA") or str(home / "AppData" / "Local")
        return [Path(local) / "Mixxx"]
    if MACOS:
        return [
            home / "Library" / "Containers" / "org.mixxx.mixxx" / "Data" / "Library"
            / "Application Support" / "Mixxx",
            home / "Library" / "Application Support" / "Mixxx",
        ]
    return [home / ".mixxx", home / ".var" / "app" / "org.mixxx.Mixxx" / ".mixxx"]  # Flatpak


def mixxx_db(home: Path | None = None, environ=None) -> Path:
    """Mixxx's library database: the first that exists, else where a new Mixxx puts it."""
    folders = mixxx_folders(home, environ)
    return next(
        (folder / "mixxxdb.sqlite" for folder in folders if (folder / "mixxxdb.sqlite").is_file()),
        folders[0] / "mixxxdb.sqlite",
    )


def mixxx_path(path: str) -> str:
    """A file path the way Mixxx stores it: Qt's, with / on Windows too."""
    return path.replace("\\", "/") if WINDOWS else path


def mixxx_paths(path: str) -> list[str]:
    """The forms a file may have in Mixxx's library: Mixxx's own, as given, behind symlinks."""
    real = os.path.realpath(path)
    return list(dict.fromkeys([mixxx_path(path), path, mixxx_path(real), real]))


def utf8_output():
    """A helper's output is read as UTF-8; on Windows a pipe would get the ANSI code page."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def no_window() -> dict:
    """subprocess options: on Windows no console window pops up for a helper program."""
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}


def process_running(name: str) -> bool:
    """Is a program of this name running (Linux: /proc, Windows: tasklist, else pgrep)?
    name without .exe. In doubt: yes."""
    proc = Path("/proc")
    if not WINDOWS and proc.is_dir():
        for pid in proc.iterdir():
            if pid.name.isdigit():
                try:
                    if (pid / "comm").read_text().strip() == name:
                        return True
                except OSError:
                    pass
        return False
    try:
        if WINDOWS:
            out = subprocess.run(
                ["tasklist", "/FI", f"IMAGENAME eq {name}.exe", "/FO", "CSV", "/NH"],
                capture_output=True, text=True, errors="replace", timeout=30, **no_window(),
            ).stdout
            return f'"{name}.exe"'.lower() in out.lower()
        return subprocess.run(["pgrep", "-x", name], capture_output=True, timeout=30).returncode != 1
    except (OSError, subprocess.SubprocessError):
        return True


def restart_command(root: Path, args: list[str]) -> list[str]:
    """How to start ytcrate again after an update (from a checkout)."""
    launcher = Path(root) / "ytcrate.sh"
    if not WINDOWS and launcher.is_file():
        return [str(launcher), *args]
    return [sys.executable, "-m", "ytcrate", *args]
