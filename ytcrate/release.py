"""Updates of the downloadable app (system.frozen()): a new GitHub release, not git (update.py).

Every push to main that passes the tests and builds on all three systems becomes a release
(.github/workflows/build.yml): version YYYY.MM.DD.N, the three app files and SHA256SUMS.
`ytcrate --update DATA [--skip VERSION]` (the window runs it in the background) looks at
the latest release; if it is newer it downloads the file for this system, checks its SHA-256,
starts it once with --self-test and only then installs it:

- Linux: the AppImage is replaced at once; the running one stays mounted until it quits.
- Windows (a running .exe cannot be replaced) and macOS (the running app loads files from its
  bundle): the new copy waits in DATA/update/staged. When ytcrate quits it starts that copy
  with --finish-update, which waits for the old one to end, moves it to DATA/update/previous,
  puts itself in its place and, after "Updated: restart", starts it.

The installed version before is kept in DATA/update/previous for "Go back to the previous
version". Output as update.py's (status line, then a message). Keep the options (--update,
--finish-update, --self-test) as they are: an old copy runs a new one with them and back.
No Qt in here, nothing but the standard library (and certifi in the app).
"""

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

from . import system
from .update import CURRENT, FAILED, HELD, UPDATED
from .ytdlp_fetch import CHUNK, Error, parse_sums, verify

PROJECT = "houmairi/ytcrate"
API = f"https://api.github.com/repos/{PROJECT}/releases/latest"
SUMS = "SHA256SUMS"
ASSETS = {"Linux": "ytcrate-linux.AppImage", "Windows": "ytcrate-windows.zip", "Darwin": "ytcrate-macos.dmg"}
SELF_TEST, UPDATE, FINISH = "--self-test", "--update", "--finish-update"
TIMEOUT = 30  # seconds without an answer from GitHub
SELF_TEST_TIMEOUT = 120
WAIT_FOR_QUIT = 60  # seconds the finishing copy waits for the old one to end
STAGED, PREVIOUS = "staged", "previous"  # in DATA/update: the new copy, the one before
INSTALLED = "installed"  # DATA/update/installed.json (Linux): the version in place, running after a restart
APPIMAGE, BUNDLE, FOLDER = "appimage", "app", "folder"


@dataclass
class Install:
    """Where this copy of ytcrate lives."""
    kind: str  # APPIMAGE (Linux), BUNDLE (macOS .app) or FOLDER (Windows: ytcrate.exe and _internal)
    target: Path  # what an update replaces
    program: Path  # what starts it


@dataclass
class Release:
    version: str
    assets: dict[str, str]  # file name -> download URL


def version_key(version: str) -> tuple[int, ...]:
    """Versions are dates and a number: 2026.12.22.1 < 2026.12.22.10 < 2026.12.23.1."""
    return tuple(int(part) for part in re.findall(r"\d+", version or ""))


def newer(candidate: str, current: str) -> bool:
    return bool(version_key(candidate)) and version_key(candidate) > version_key(current)


def asset(name: str | None = None) -> str | None:
    """The release file for a system (platform.system()'s name), None if there is none."""
    return ASSETS.get(platform.system() if name is None else name)


def program_in(kind: str, target: Path) -> Path:
    """What starts the copy of ytcrate at target."""
    if kind == BUNDLE:
        return Path(target) / "Contents" / "MacOS" / "ytcrate"
    if kind == FOLDER:
        return Path(target) / "ytcrate.exe"
    return Path(target)


def installed(name: str | None = None, executable: str | None = None, environ=None) -> Install | None:
    """This copy of the downloadable app; None if it cannot be updated (not an AppImage, say)."""
    name = platform.system() if name is None else name
    executable = Path(sys.executable if executable is None else executable)
    environ = os.environ if environ is None else environ
    if name == "Linux":
        image = environ.get("APPIMAGE")
        return Install(APPIMAGE, Path(image), Path(image)) if image else None
    if name == "Darwin":
        app = executable.parents[2] if len(executable.parents) > 2 else None
        if app is None or app.suffix != ".app" or executable.parent != app / "Contents" / "MacOS":
            return None
        return Install(BUNDLE, app, executable)
    if name == "Windows":
        return Install(FOLDER, executable.parent, executable)
    return None


# ---- what is kept in DATA/update ---------------------------------------------------------


def folder(data: Path) -> Path:
    return Path(data) / "update"


def _read(data: Path, which: str) -> dict:
    try:
        found = json.loads((folder(data) / f"{which}.json").read_text())
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(data: Path, which: str, **values):
    path = folder(data) / f"{which}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values))


def _forget(data: Path, which: str):
    (folder(data) / f"{which}.json").unlink(missing_ok=True)


def kept(data: Path, which: str) -> Path | None:
    """The copy in DATA/update/<which> (STAGED or PREVIOUS), None if there is none."""
    name = _read(data, which).get("name")
    path = folder(data) / which / name if isinstance(name, str) and name else None
    return path if path is not None and path.exists() else None


def staged_version(data: Path) -> str:
    """The version waiting to be put in place when ytcrate quits, "" if none."""
    return str(_read(data, STAGED).get("version") or "") if kept(data, STAGED) else ""


def previous_version(data: Path) -> str:
    """The version "Go back to the previous version" goes back to, "" if none is kept."""
    return str(_read(data, PREVIOUS).get("version") or "") if kept(data, PREVIOUS) else ""


def cleanup(data: Path, current: str):
    """At start: remove what is left of earlier updates (a staged copy that is in place by now,
    a previous copy that was gone back to, half downloads)."""
    if not staged_version(data) or not newer(staged_version(data), current):
        _forget(data, STAGED)
        shutil.rmtree(folder(data) / STAGED, ignore_errors=True)
    if not newer(str(_read(data, INSTALLED).get("version") or ""), current):
        _forget(data, INSTALLED)
    if not previous_version(data):
        _forget(data, PREVIOUS)
        shutil.rmtree(folder(data) / PREVIOUS, ignore_errors=True)
    shutil.rmtree(folder(data) / "download", ignore_errors=True)


# ---- download and check --------------------------------------------------------------------


def _open(url: str, accept: str = ""):
    headers = {"User-Agent": "ytcrate"}
    if accept:
        headers["Accept"] = accept
    handlers = []
    context = system.ssl_context()
    if context is not None:
        handlers.append(urllib.request.HTTPSHandler(context=context))
    return urllib.request.build_opener(*handlers).open(urllib.request.Request(url, headers=headers), timeout=TIMEOUT)


def parse_release(data) -> Release:
    if not isinstance(data, dict) or not isinstance(data.get("tag_name"), str):
        raise Error("GitHub's answer has no release in it")
    assets = {
        a["name"]: a["browser_download_url"] for a in data.get("assets") or []
        if isinstance(a, dict) and isinstance(a.get("name"), str) and isinstance(a.get("browser_download_url"), str)
    }
    return Release(data["tag_name"].lstrip("v"), assets)


def latest(api: str = API) -> Release:
    try:
        with _open(api, "application/vnd.github+json") as answer:
            return parse_release(json.loads(answer.read().decode("utf-8", "replace")))
    except ValueError as e:
        raise Error(f"GitHub's answer is not readable: {e}") from None
    except OSError as e:
        raise Error(f"GitHub did not answer: {getattr(e, 'reason', None) or e}") from None


def download(release: Release, name: str, to: Path) -> Path:
    """The release's file name, checked against its SHA256SUMS, in folder to."""
    for needed in (SUMS, name):
        if needed not in release.assets:
            raise Error(f"release {release.version} has no {needed}")
    to.mkdir(parents=True, exist_ok=True)
    path = to / name
    try:
        with _open(release.assets[SUMS]) as answer:
            sums = parse_sums(answer.read().decode("utf-8", "replace"))
        with _open(release.assets[name]) as answer, open(path, "wb") as file:
            for block in iter(lambda: answer.read(CHUNK), b""):
                file.write(block)
    except OSError as e:
        raise Error(f"Download of {name} failed: {getattr(e, 'reason', None) or e}") from None
    verify(path, sums, name)
    return path


def unpack(kind: str, path: Path, to: Path) -> Path:
    """The downloaded file -> the new copy of ytcrate (what target will be), in folder to."""
    to.mkdir(parents=True, exist_ok=True)
    if kind == APPIMAGE:
        path.chmod(0o755)
        return path
    if kind == FOLDER:
        with zipfile.ZipFile(path) as archive:
            archive.extractall(to)
        found = to / "ytcrate"
        if not program_in(FOLDER, found).is_file():
            raise Error(f"{path.name} has no ytcrate/ytcrate.exe")
        return found
    mount = Path(tempfile.mkdtemp(prefix="ytcrate-dmg-"))
    try:
        _run(["hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", str(mount), str(path)])
        try:
            _run(["ditto", str(mount / "ytcrate.app"), str(to / "ytcrate.app")])
        finally:
            subprocess.run(["hdiutil", "detach", str(mount), "-force"], capture_output=True, timeout=60)
    finally:
        shutil.rmtree(mount, ignore_errors=True)
    return to / "ytcrate.app"


def _run(command: list[str]):
    try:
        result = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=300)
    except (OSError, subprocess.SubprocessError) as e:
        raise Error(f"{command[0]} failed: {e}") from None
    if result.returncode:
        raise Error(f"{command[0]} failed: {(result.stderr.strip().splitlines() or ['?'])[-1]}")


def self_test(program: Path, version: str) -> str:
    """Start the new copy once; why it does not work here, "" if it does."""
    try:
        result = subprocess.run(
            [str(program), SELF_TEST], env=system.clean_environment({"QT_QPA_PLATFORM": "offscreen"}),
            stdin=subprocess.DEVNULL, capture_output=True, timeout=SELF_TEST_TIMEOUT, **system.no_window(),
        )
    except subprocess.TimeoutExpired:
        return "it takes too long to start"
    except OSError as e:
        return f"it does not start ({e})"
    out = result.stdout.decode("utf-8", "replace")
    if result.returncode == 0 and f"ytcrate {version}" in out.splitlines():
        return ""
    if result.returncode == 0:
        return f"it is not version {version}"
    lines = result.stderr.decode("utf-8", "replace").strip().splitlines()
    return lines[-1] if lines else f"its self-test failed (exit code {result.returncode})"


# ---- install ---------------------------------------------------------------------------------


def _put(source: Path, target: Path):
    """Copy a file to target in one step (the copy is written next to it, then renamed)."""
    part = target.with_name(f".{target.name}.part")
    try:
        shutil.copy2(source, part)
        os.replace(part, target)
    finally:
        part.unlink(missing_ok=True)


def _copy_tree(source: Path, target: Path):
    if platform.system() == "Darwin":  # ditto keeps all of a bundle (signature, attributes)
        _run(["ditto", str(source), str(target)])
    else:
        shutil.copytree(source, target, symlinks=True)


def _remove(path: Path):
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)


def _keep(data: Path, which: str, path: Path, name: str = "", **values):
    """Move path into DATA/update/<which> (as name, default its own), noted in <which>.json."""
    place = folder(data) / which
    name = name or path.name.removesuffix(".replaced")
    _forget(data, which)
    shutil.rmtree(place, ignore_errors=True)
    place.mkdir(parents=True)
    shutil.move(str(path), str(place / name))
    _write(data, which, name=name, **values)


def update(data: Path, current: str, install: Install | None, api: str = API, skip: str = "",
           test=self_test) -> tuple[str, str]:
    """Look for a newer release and install it -> (status, message), see update.py."""
    if not current:
        return HELD, "Updates are off: this copy of ytcrate was built by hand (it has no version)"
    if install is None:
        return HELD, ("Updates are off for this copy of ytcrate: start the AppImage file (Linux)"
                      " or ytcrate in Applications (macOS) to get them")
    name = asset()
    if name is None:
        return HELD, f"There are no ytcrate builds for {platform.system()}"
    try:
        release = latest(api)
        if not newer(release.version, current):
            return CURRENT, f"ytcrate is up to date ({current})"
        if release.version == skip:
            return CURRENT, f"ytcrate {current}: you went back from {skip}"
        # Installed already, it runs after a restart (Linux: in place, Windows and macOS: staged)
        if release.version in (staged_version(data), _read(data, INSTALLED).get("version")):
            return UPDATED, f"ytcrate {release.version}"
        if not os.access(install.target.parent, os.W_OK):
            return HELD, f"Update to {release.version} not installed: ytcrate may not write to {install.target.parent}"
        work = folder(data) / "download"
        shutil.rmtree(work, ignore_errors=True)
        try:
            new = unpack(install.kind, download(release, name, work), work / "new")
            problem = test(program_in(install.kind, new), release.version)
            if problem:
                return HELD, f"Update to {release.version} not installed, it does not start here: {problem}"
            if install.kind == APPIMAGE:
                # An update that has not run yet (no restart since) is no previous version:
                # the one kept then (the running one) stays
                waiting = newer(str(_read(data, INSTALLED).get("version") or ""), current)
                if not (waiting and previous_version(data)):
                    previous = work / PREVIOUS
                    previous.mkdir()
                    shutil.copy2(install.target, previous / install.target.name)
                    _keep(data, PREVIOUS, previous / install.target.name, version=current)
                _put(new, install.target)
                _write(data, INSTALLED, version=release.version)
            else:
                _keep(data, STAGED, new, version=release.version, previous=current)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        return UPDATED, f"ytcrate {release.version}"
    except Error as e:
        return FAILED, f"Could not check for updates: {e}"
    except OSError as e:
        return FAILED, f"Update not installed: {e}"


def go_back(data: Path, install: Install) -> str:
    """Linux: put the previous AppImage in place now -> the version; it runs after a restart.
    (Windows and macOS: finish_command(…, back=True) when ytcrate quits.)"""
    version, path = previous_version(data), kept(data, PREVIOUS)
    if not version or path is None:
        raise Error("no previous version is kept")
    _forget(data, STAGED)
    _put(path, install.target)
    _forget(data, INSTALLED)
    _forget(data, PREVIOUS)
    shutil.rmtree(folder(data) / PREVIOUS, ignore_errors=True)
    return version


# ---- when ytcrate quits (Windows, macOS) ---------------------------------------------------


def finish_command(data: Path, install: Install | None, back: bool = False,
                   start: list[str] | None = None) -> list[str] | None:
    """What puts the staged copy (back: the previous one) in place once ytcrate has quit; it
    runs from that copy. None if there is nothing to do. start: ytcrate's arguments to start
    it with afterwards, None to leave it closed."""
    if install is None or install.kind == APPIMAGE:
        return None
    which = PREVIOUS if back else STAGED
    source = kept(data, which)
    if source is None or (not back and not staged_version(data)):
        return None
    command = [str(program_in(install.kind, source)), FINISH, str(data), str(os.getpid()),
               "back" if back else "update", str(install.target)]
    return command + (["--start", *start] if start is not None else [])


def _gone(pid: int) -> bool:
    if system.WINDOWS:
        import ctypes
        kernel = ctypes.windll.kernel32
        handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return True
        try:
            return kernel.WaitForSingleObject(handle, 0) == 0  # WAIT_OBJECT_0: it has ended
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except OSError:
        return False
    return False


def _retry(action, until: float):
    """Windows may hold the files of a program a moment after it has ended."""
    while True:
        try:
            return action()
        except OSError:
            if time.monotonic() > until:
                raise
            time.sleep(0.5)


def finish(data: Path, pid: int, back: bool, target: Path, start: list[str] | None = None,
           wait: float = WAIT_FOR_QUIT):
    """Put the staged copy (back: the previous one) at target once process pid has ended; the
    copy at target becomes the previous one (back: is dropped). Raises OSError or Error."""
    until = time.monotonic() + wait
    while not _gone(pid) and time.monotonic() < until:
        time.sleep(0.2)
    which = PREVIOUS if back else STAGED
    source, values = kept(data, which), _read(data, which)
    if source is None:
        raise Error(f"nothing in {folder(data) / which}")
    # Renamed next to itself: one step on the same drive, nothing half moved if a file is held
    aside = target.with_name(f"{target.name}.replaced")
    _remove(aside)
    _retry(lambda: os.rename(target, aside), until + wait)
    try:
        _copy_tree(source, target)
    except (OSError, Error):
        _remove(target)
        os.rename(aside, target)
        raise
    _forget(data, STAGED)
    if back:
        _forget(data, PREVIOUS)  # cleanup() removes the copy this runs from at the next start
        _remove(aside)
    else:
        try:
            _keep(data, PREVIOUS, aside, version=values.get("previous") or "")
        except OSError:  # no way back then, but the new version is in place
            _forget(data, PREVIOUS)
        _remove(aside)
    if start is not None:
        launch(target, start)


def kind_of(target: Path) -> str:
    target = Path(target)
    return BUNDLE if target.suffix == ".app" else FOLDER if target.is_dir() else APPIMAGE


def launch(target: Path, args: list[str]):
    """Start the copy of ytcrate at target, on its own (this process may end)."""
    kind = kind_of(target)
    if kind == BUNDLE:
        detach(["open", "-n", str(target), "--args", *args])
    else:
        detach([str(program_in(kind, target)), *args])


def detach(command: list[str]):
    """Start a program that outlives this process (finish_command(), the new ytcrate)."""
    options = {"start_new_session": True} if not system.WINDOWS else {
        "creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
    subprocess.Popen(command, env=system.clean_environment(), stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, **options)


# ---- command line --------------------------------------------------------------------------


def main(argv: list[str]) -> int:
    """`ytcrate --update DATA [--skip VERSION]`: output as update.py's."""
    system.utf8_output()
    if not argv:
        print("usage: ytcrate --update DATA [--skip VERSION]", file=sys.stderr)
        return 2
    skip = argv[argv.index("--skip") + 1] if "--skip" in argv[:-1] else ""
    api = os.environ.get("YTCRATE_RELEASES_API") or API  # tests
    status, message = update(Path(argv[0]), system.app_version(), installed(), api, skip)
    print(status, message, sep="\n", flush=True)
    return status == FAILED


def finish_main(argv: list[str]) -> int:
    """`ytcrate --finish-update DATA PID update|back TARGET [--start ARGS…]`"""
    start = argv[argv.index("--start") + 1:] if "--start" in argv else None
    argv = argv[: argv.index("--start")] if "--start" in argv else argv
    try:
        data, pid, mode, target = Path(argv[0]), int(argv[1]), argv[2], Path(argv[3])
    except (IndexError, ValueError):
        print("usage: ytcrate --finish-update DATA PID update|back TARGET [--start ARGS…]", file=sys.stderr)
        return 2
    log = folder(data) / "finish.log"
    try:
        finish(data, pid, mode == "back", target, start)
    except (OSError, Error) as e:
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {mode} of {target} failed: {e}\n")
        if start is not None and target.exists():  # the copy that was there before, as asked
            launch(target, start)
        return 1
    log.unlink(missing_ok=True)
    return 0
