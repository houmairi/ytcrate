"""Updates of the downloadable app from GitHub releases, against local folders: no network."""
import hashlib
import json
import subprocess
import sys
import zipfile
from io import BytesIO
from pathlib import Path

import pytest

from ytcrate import release, system, update
from ytcrate.release import APPIMAGE, FOLDER, Install

OLD, NEW, NEWER = "2026.12.22.1", "2026.12.22.2", "2026.12.22.3"
IMAGE = "ytcrate-linux.AppImage"
ZIP = "ytcrate-windows.zip"


def publish(folder: Path, version: str, files: dict[str, bytes], sums: dict[str, bytes] | None = None) -> str:
    """A release like GitHub's in folder: the files, SHA256SUMS and the API's answer.
    sums: the content each file is listed with (default: its own). Returns the API URL."""
    folder.mkdir(parents=True, exist_ok=True)
    listed = {**files, **(sums or {})}
    (folder / release.SUMS).write_text(
        "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in listed.items()))
    for name, data in files.items():
        (folder / name).write_bytes(data)
    assets = [{"name": f.name, "browser_download_url": f.as_uri()} for f in folder.iterdir() if f.name != "api.json"]
    (folder / "api.json").write_text(json.dumps({"tag_name": version, "assets": assets}))
    return (folder / "api.json").as_uri()


def windows_zip(content: bytes) -> bytes:
    """ytcrate-windows.zip as the build makes it: the folder ytcrate with ytcrate.exe."""
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("ytcrate/ytcrate.exe", content)
        archive.writestr("ytcrate/_internal/version.txt", content)
    return buffer.getvalue()


def passes(program, version):
    return ""


@pytest.fixture
def linux(tmp_path, monkeypatch):
    """(data folder, the installed AppImage)"""
    monkeypatch.setattr(release, "asset", lambda name=None: IMAGE)
    apps = tmp_path / "Applications"
    apps.mkdir()
    image = apps / IMAGE
    image.write_bytes(b"old")
    return tmp_path / "data", Install(APPIMAGE, image, image)


@pytest.fixture
def windows(tmp_path, monkeypatch):
    """(data folder, the installed folder with ytcrate.exe)"""
    monkeypatch.setattr(release, "asset", lambda name=None: ZIP)
    target = tmp_path / "Downloads" / "ytcrate"
    (target / "_internal").mkdir(parents=True)
    (target / "ytcrate.exe").write_bytes(b"old")
    return tmp_path / "data", Install(FOLDER, target, target / "ytcrate.exe")


def test_version_comparison():
    assert release.version_key("2026.12.22.1") == (2026, 12, 22, 1)
    assert release.version_key("v2026.12.22.1") == (2026, 12, 22, 1)
    assert release.newer("2026.12.22.10", "2026.12.22.9")
    assert release.newer("2026.12.23.1", "2026.12.22.40")
    assert release.newer("2027.01.01.1", "2026.12.31.3")
    assert not release.newer("2026.12.22.1", "2026.12.22.1")
    assert not release.newer("2026.12.21.5", "2026.12.22.1")
    assert not release.newer("", "2026.12.22.1")
    assert not release.newer("latest", "2026.12.22.1")


def test_asset_for_each_system():
    assert release.asset("Linux") == "ytcrate-linux.AppImage"
    assert release.asset("Windows") == "ytcrate-windows.zip"
    assert release.asset("Darwin") == "ytcrate-macos.dmg"
    assert release.asset("FreeBSD") is None


def test_where_the_app_is_installed():
    found = release.installed("Linux", "/tmp/.mount_x/usr/bin/ytcrate", {"APPIMAGE": "/home/u/ytcrate.AppImage"})
    assert found == Install(APPIMAGE, Path("/home/u/ytcrate.AppImage"), Path("/home/u/ytcrate.AppImage"))
    assert release.installed("Linux", "/opt/ytcrate/ytcrate", {}) is None  # the folder build: no updates
    found = release.installed("Darwin", "/Applications/ytcrate.app/Contents/MacOS/ytcrate", {})
    assert found.kind == release.BUNDLE and found.target == Path("/Applications/ytcrate.app")
    assert release.installed("Darwin", "/usr/local/bin/ytcrate", {}) is None
    found = release.installed("Windows", "C:/Users/u/ytcrate/ytcrate.exe", {})
    assert found.kind == FOLDER and found.target == Path("C:/Users/u/ytcrate")
    assert release.program_in(FOLDER, Path("x")) == Path("x/ytcrate.exe")
    assert release.program_in(release.BUNDLE, Path("y.app")) == Path("y.app/Contents/MacOS/ytcrate")


def test_parse_release():
    found = release.parse_release({"tag_name": "v1.2", "assets": [
        {"name": "a", "browser_download_url": "https://x/a"}, {"name": 3}, "junk"]})
    assert found == release.Release("1.2", {"a": "https://x/a"})
    with pytest.raises(release.Error):
        release.parse_release({"message": "Not Found"})


def test_checksum_is_checked(tmp_path):
    api = publish(tmp_path / "r", NEW, {IMAGE: b"new"}, sums={IMAGE: b"something else"})
    with pytest.raises(release.Error, match="does not match"):
        release.download(release.latest(api), IMAGE, tmp_path / "d")
    api = publish(tmp_path / "r2", NEW, {IMAGE: b"new"})
    assert release.download(release.latest(api), IMAGE, tmp_path / "d2").read_bytes() == b"new"


def test_linux_update_and_go_back(tmp_path, linux):
    data, install = linux
    api = publish(tmp_path / "r", NEW, {IMAGE: b"new", ZIP: b"other"})
    tested = []
    status, message = release.update(data, OLD, install, api, test=lambda p, v: tested.append((p.read_bytes(), v)) or "")
    assert (status, message) == (update.UPDATED, f"ytcrate {NEW}")
    assert install.target.read_bytes() == b"new"
    assert tested == [(b"new", NEW)]  # the new file was started before it went in
    assert release.previous_version(data) == OLD
    assert release.kept(data, release.PREVIOUS).read_bytes() == b"old"
    assert not (release.folder(data) / "download").exists()
    # Until a restart the running copy is still OLD: a later check must not download NEW again
    # nor keep NEW as the previous version
    status, message = release.update(data, OLD, install, api, test=lambda p, v: 1 / 0)
    assert (status, message) == (update.UPDATED, f"ytcrate {NEW}")
    assert release.kept(data, release.PREVIOUS).read_bytes() == b"old"
    assert release.previous_version(data) == OLD
    release.cleanup(data, OLD)  # still waiting for the restart
    assert release.update(data, OLD, install, api, test=lambda p, v: 1 / 0)[0] == update.UPDATED
    # After the restart the new one runs
    release.cleanup(data, NEW)
    assert not (release.folder(data) / "installed.json").exists()
    assert release.update(data, NEW, install, api, test=passes)[0] == update.CURRENT

    assert release.go_back(data, install) == OLD
    assert install.target.read_bytes() == b"old"
    assert release.previous_version(data) == ""
    # gone back: automatic checks leave that version out
    status, message = release.update(data, OLD, install, api, skip=NEW, test=passes)
    assert status == update.CURRENT and "went back" in message
    assert install.target.read_bytes() == b"old"
    # "Check for updates now" installs it again
    assert release.update(data, OLD, install, api, test=passes)[0] == update.UPDATED
    assert install.target.read_bytes() == b"new"


def test_two_releases_before_a_restart_keep_the_running_one(tmp_path, linux):
    data, install = linux
    api = publish(tmp_path / "r", NEW, {IMAGE: b"new"})
    assert release.update(data, OLD, install, api, test=passes)[0] == update.UPDATED
    api = publish(tmp_path / "r2", NEWER, {IMAGE: b"newer"})
    status, message = release.update(data, OLD, install, api, test=passes)  # still running OLD
    assert (status, message) == (update.UPDATED, f"ytcrate {NEWER}")
    assert install.target.read_bytes() == b"newer"
    assert release.kept(data, release.PREVIOUS).read_bytes() == b"old"  # NEW never ran
    assert release.previous_version(data) == OLD
    assert release.update(data, OLD, install, api, test=lambda p, v: 1 / 0)[0] == update.UPDATED
    release.cleanup(data, NEWER)
    assert release.go_back(data, install) == OLD
    assert install.target.read_bytes() == b"old"


def test_failed_self_test_installs_nothing(tmp_path, linux):
    data, install = linux
    api = publish(tmp_path / "r", NEW, {IMAGE: b"new"})
    status, message = release.update(data, OLD, install, api, test=lambda p, v: "No module named 'numpy'")
    assert status == update.HELD
    assert "does not start here: No module named 'numpy'" in message
    assert install.target.read_bytes() == b"old"
    assert release.previous_version(data) == ""


@pytest.mark.skipif(system.WINDOWS, reason="runs a shell script as the new AppImage")
def test_self_test_runs_the_new_copy(tmp_path):
    program = tmp_path / "ytcrate"
    program.write_text(f'#!/bin/sh\n[ "$1" = --self-test ] && [ "$QT_QPA_PLATFORM" = offscreen ] && echo "ytcrate {NEW}"\n')
    program.chmod(0o755)
    assert release.self_test(program, NEW) == ""
    assert release.self_test(program, "2026.12.22.3") == "it is not version 2026.12.22.3"
    program.write_text("#!/bin/sh\necho 'ImportError: libEGL.so.1' >&2\nexit 1\n")
    assert release.self_test(program, NEW) == "ImportError: libEGL.so.1"
    assert "does not start" in release.self_test(tmp_path / "missing", NEW)


def test_held_and_failed(tmp_path, linux):
    data, install = linux
    api = publish(tmp_path / "r", NEW, {IMAGE: b"new"}, sums={IMAGE: b"tampered"})
    status, message = release.update(data, OLD, install, api, test=passes)
    assert status == update.FAILED and "does not match" in message
    assert install.target.read_bytes() == b"old"

    api = publish(tmp_path / "r2", NEW, {"ytcrate-macos.dmg": b"x"})
    status, message = release.update(data, OLD, install, api, test=passes)
    assert status == update.FAILED and f"has no {IMAGE}" in message

    status, message = release.update(data, OLD, install, (tmp_path / "nothing.json").as_uri(), test=passes)
    assert status == update.FAILED and message.startswith("Could not check for updates")

    assert release.update(data, "", install, api, test=passes)[0] == update.HELD  # built by hand
    assert release.update(data, OLD, None, api, test=passes)[0] == update.HELD  # not an AppImage
    assert install.target.read_bytes() == b"old"


def test_windows_update_waits_for_quit(tmp_path, windows):
    data, install = windows
    api = publish(tmp_path / "r", NEW, {ZIP: windows_zip(b"new")})
    tested = []
    status, _ = release.update(data, OLD, install, api, test=lambda p, v: tested.append(p.name) or "")
    assert status == update.UPDATED and tested == ["ytcrate.exe"]
    assert (install.target / "ytcrate.exe").read_bytes() == b"old"  # it is running: later
    assert release.staged_version(data) == NEW
    assert release.update(data, OLD, install, api, test=lambda p, v: 1 / 0)[0] == update.UPDATED  # no second download

    command = release.finish_command(data, install, start=["/music"])
    staged = release.kept(data, release.STAGED)
    assert command[:3] == [str(staged / "ytcrate.exe"), release.FINISH, str(data)]
    assert command[4:] == ["update", str(install.target), "--start", "/music"]
    assert release.finish_command(data, install, back=True) is None  # nothing kept before
    assert release.finish_command(data, release.installed("Linux", "x", {"APPIMAGE": "/a"})) is None

    ended = subprocess.Popen([sys.executable, "-c", ""])
    ended.wait()
    release.finish(data, ended.pid, False, install.target, wait=5)
    assert (install.target / "ytcrate.exe").read_bytes() == b"new"
    assert (install.target / "_internal" / "version.txt").exists()
    assert release.staged_version(data) == "" and release.previous_version(data) == OLD
    assert release.finish_command(data, install) is None

    # Go back: the previous copy puts itself in place when ytcrate quits
    command = release.finish_command(data, install, back=True)
    assert command[0] == str(release.kept(data, release.PREVIOUS) / "ytcrate.exe") and "back" in command
    release.finish(data, ended.pid, True, install.target, wait=5)
    assert (install.target / "ytcrate.exe").read_bytes() == b"old"
    assert release.previous_version(data) == ""
    release.cleanup(data, OLD)
    assert not (release.folder(data) / release.PREVIOUS).exists()


def test_finish_puts_the_old_copy_back_when_copying_fails(tmp_path, windows, monkeypatch):
    data, install = windows
    publish_api = publish(tmp_path / "r", NEW, {ZIP: windows_zip(b"new")})
    release.update(data, OLD, install, publish_api, test=passes)

    def broken(source, target):
        Path(target).mkdir()
        raise OSError("disk full")

    monkeypatch.setattr(release, "_copy_tree", broken)
    ended = subprocess.Popen([sys.executable, "-c", ""])
    ended.wait()
    assert release.finish_main([str(data), str(ended.pid), "update", str(install.target)]) == 1
    assert (install.target / "ytcrate.exe").read_bytes() == b"old"
    assert "disk full" in (release.folder(data) / "finish.log").read_text()
    assert release.staged_version(data) == NEW  # tried again at the next quit


def test_cleanup(tmp_path, windows):
    data, install = windows
    api = publish(tmp_path / "r", NEW, {ZIP: windows_zip(b"new")})
    release.update(data, OLD, install, api, test=passes)
    (release.folder(data) / "download").mkdir()
    release.cleanup(data, OLD)  # still waiting for the quit
    assert release.staged_version(data) == NEW
    assert not (release.folder(data) / "download").exists()
    release.cleanup(data, NEW)  # in place by now
    assert release.staged_version(data) == ""
    assert not (release.folder(data) / release.STAGED).exists()


def test_command_line(tmp_path, linux, monkeypatch, capsys):
    data, _ = linux
    monkeypatch.setenv("YTCRATE_RELEASES_API", publish(tmp_path / "r", NEW, {IMAGE: b"new"}))
    monkeypatch.setattr(system, "app_version", lambda: "")
    assert release.main([str(data)]) == 0
    assert update.parse(capsys.readouterr().out)[0] == update.HELD  # built by hand: no version
    assert release.main([]) == 2
    assert release.finish_main(["x"]) == 2


def test_app_version(tmp_path, monkeypatch):
    assert system.app_version() == ""  # a checkout
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert system.app_version() == ""
    (tmp_path / "version.txt").write_text(NEW + "\n")
    assert system.app_version() == NEW
    monkeypatch.setenv("LD_LIBRARY_PATH", "/bundle")
    monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", "/usr/lib")
    monkeypatch.setenv("_PYI_APPLICATION_HOME_DIR", "/bundle")
    environment = system.clean_environment({"QT_QPA_PLATFORM": "offscreen"})
    assert environment["LD_LIBRARY_PATH"] == "/usr/lib" and "LD_LIBRARY_PATH_ORIG" not in environment
    assert "_PYI_APPLICATION_HOME_DIR" not in environment
    assert environment["PYINSTALLER_RESET_ENVIRONMENT"] == "1" and environment["QT_QPA_PLATFORM"] == "offscreen"
