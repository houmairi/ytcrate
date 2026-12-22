import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from ytcrate import __main__ as entry
from ytcrate import system
from test_analyse import save, song

ROOT = Path(system.__file__).resolve().parents[1]


def test_helpers_from_a_checkout_and_from_the_app(monkeypatch):
    assert system.helper("analyse", "a.m4a") == [sys.executable, "-m", "ytcrate.analyse", "a.m4a"]
    assert not system.frozen() and system.bundle() is None
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert system.helper("analyse", "a.m4a") == [sys.executable, "--analyse", "a.m4a"]
    assert system.helper("ytdlp_fetch", "bin") == [sys.executable, "--fetch-ytdlp", "bin"]


def test_bundled_ffmpeg_goes_first_on_path(tmp_path, monkeypatch):
    (tmp_path / "ffmpeg").mkdir()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setenv("PATH", os.pathsep.join(["/somewhere", str(tmp_path / "ffmpeg")]))
    system.setup_path()
    path = os.environ["PATH"].split(os.pathsep)
    assert path[0] == str(tmp_path / "ffmpeg") and path.count(str(tmp_path / "ffmpeg")) == 1
    assert "/somewhere" in path
    system.setup_path()  # twice: nothing doubles
    assert os.environ["PATH"].split(os.pathsep).count(str(tmp_path / "ffmpeg")) == 1


def test_certifi_only_in_the_app(monkeypatch):
    assert system.ssl_context() is None
    pytest.importorskip("certifi")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert system.ssl_context() is not None


@pytest.mark.parametrize("platform", ["linux", "darwin", "win32"])
def test_mixxx_database_per_system(tmp_path, monkeypatch, platform):
    monkeypatch.setattr(system, "WINDOWS", platform == "win32")
    monkeypatch.setattr(system, "MACOS", platform == "darwin")
    environ = {"LOCALAPPDATA": str(tmp_path / "Local")}
    first = system.mixxx_folders(tmp_path, environ)[0]
    expected = {
        "linux": tmp_path / ".mixxx",
        "darwin": tmp_path / "Library/Containers/org.mixxx.mixxx/Data/Library/Application Support/Mixxx",
        "win32": tmp_path / "Local" / "Mixxx",
    }[platform]
    assert first == expected
    assert system.mixxx_db(tmp_path, environ) == expected / "mixxxdb.sqlite"  # none yet: the usual place
    if platform != "win32":  # Flatpak, Mixxx 2.2 and earlier on macOS
        other = system.mixxx_folders(tmp_path, environ)[1]
        other.mkdir(parents=True)
        (other / "mixxxdb.sqlite").touch()
        assert system.mixxx_db(tmp_path, environ) == other / "mixxxdb.sqlite"


def test_mixxx_paths_have_forward_slashes_on_windows(monkeypatch):
    assert system.mixxx_path("/home/a/Music/x.m4a") == "/home/a/Music/x.m4a"
    monkeypatch.setattr(system, "WINDOWS", True)
    assert system.mixxx_path(r"C:\Users\a\Music\x.m4a") == "C:/Users/a/Music/x.m4a"


def test_process_running():
    me = Path(sys.executable).stem if os.name == "nt" else None
    if me is None:
        comm = Path(f"/proc/{os.getpid()}/comm")
        me = comm.read_text().strip() if comm.is_file() else None
    if me:
        assert system.process_running(me)
    assert not system.process_running("no-such-program-ytcrate")


def test_restart_command(tmp_path):
    assert system.restart_command(tmp_path, ["m"]) == [sys.executable, "-m", "ytcrate", "m"]
    (tmp_path / "ytcrate.sh").touch()
    expected = [sys.executable, "-m", "ytcrate", "m"] if os.name == "nt" else [str(tmp_path / "ytcrate.sh"), "m"]
    assert system.restart_command(tmp_path, ["m"]) == expected


def test_entry_point_runs_the_helpers(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PATH", os.environ.get("PATH", ""))  # --analyse sets it up
    file = save(tmp_path / "a.wav", song(124, [57, 60, 64, 69]))
    entry.run(["--analyse", str(file)])
    assert json.loads(capsys.readouterr().out)["key"] == "Am"
    with pytest.raises(SystemExit) as stop:
        entry.run(["--fetch-ytdlp"])
    assert stop.value.code == 2  # usage
    started = []
    monkeypatch.setattr("ytcrate.app.main", lambda argv: started.append(argv))
    entry.run(["~/Music"])
    assert started == [["~/Music"]]


def test_python_m_ytcrate_analyse(tmp_path):
    file = save(tmp_path / "a.wav", song(124, [57, 60, 64, 69]))
    out = subprocess.check_output([sys.executable, "-m", "ytcrate", "--analyse", str(file)], cwd=ROOT)
    assert json.loads(out)["key"] == "Am"
