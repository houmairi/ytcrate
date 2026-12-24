import subprocess
import sys
import time

import pytest
from PySide6.QtWidgets import QApplication

from test_app import window  # noqa: F401 (fixture)
from ytcrate import update, yt


def git(folder, *args):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "-c", "commit.gpgsign=false", *args],
        cwd=folder, check=True, capture_output=True,
    )


def commit(folder, message, code="", name="app.py"):
    (folder / "ytcrate").mkdir(exist_ok=True)
    (folder / "ytcrate" / name).write_text(code)
    git(folder, "add", "-A")
    git(folder, "commit", "--allow-empty", "-m", message)


@pytest.fixture
def repos(tmp_path):
    """(where new versions are pushed, the installed copy)"""
    source, installed = tmp_path / "source", tmp_path / "installed"
    source.mkdir()
    git(source, "init", "-b", "main")
    commit(source, "first", "VERSION = 1")
    git(tmp_path, "clone", str(source), str(installed))
    return source, installed


def version(installed):
    return (installed / "ytcrate" / "app.py").read_text()


def test_nothing_new(repos):
    status, message = update.update(repos[1])
    assert status == update.CURRENT
    assert "up to date" in message


def test_new_version_is_installed(repos):
    source, installed = repos
    commit(source, "second", "VERSION = 2")
    commit(source, "third", "VERSION = 3")
    assert update.update(installed) == (update.UPDATED, "third\nsecond")
    assert version(installed) == "VERSION = 3"
    assert update.update(installed)[0] == update.CURRENT


def test_untracked_files_do_not_matter(repos):
    source, installed = repos
    (installed / "notes.txt").write_text("mine")
    commit(source, "second", "VERSION = 2")
    assert update.update(installed)[0] == update.UPDATED
    assert (installed / "notes.txt").read_text() == "mine"


def test_version_that_does_not_start_is_not_installed(repos):
    source, installed = repos
    commit(source, "broken", "import no_such_package")
    status, message = update.update(installed)
    assert status == update.HELD
    assert "no_such_package" in message
    assert version(installed) == "VERSION = 1"
    commit(source, "fixed", "VERSION = 3")
    assert update.update(installed)[0] == update.UPDATED


def test_changed_files_are_left_alone(repos):
    source, installed = repos
    commit(source, "second", "VERSION = 2")
    (installed / "ytcrate" / "app.py").write_text("my edit")
    status, message = update.update(installed)
    assert (status, "changed files" in message) == (update.HELD, True)
    assert version(installed) == "my edit"


def test_other_branch_is_left_alone(repos):
    source, installed = repos
    commit(source, "second", "VERSION = 2")
    git(installed, "switch", "-c", "feature")
    status, message = update.update(installed)
    assert (status, "feature" in message) == (update.HELD, True)
    assert version(installed) == "VERSION = 1"


def test_own_commits_are_left_alone(repos):
    source, installed = repos
    commit(source, "second", "VERSION = 2")
    commit(installed, "mine", "x = 1", name="mine.py")
    status, message = update.update(installed)
    assert (status, "not on GitHub" in message) == (update.HELD, True)
    assert version(installed) == "VERSION = 1"


def test_unreachable_server_and_no_checkout(repos, tmp_path):
    installed = repos[1]
    git(installed, "remote", "set-url", "origin", str(tmp_path / "gone"))
    assert update.update(installed)[0] == update.FAILED
    plain = installed / "copy"  # inside another checkout: that one must not be updated
    plain.mkdir()
    assert update.update(plain)[0] == update.FAILED


# ---- in the window -------------------------------------------------------


def answer(monkeypatch, status, message):
    code = f"print({status!r}, {message!r}, sep='\\n')"
    monkeypatch.setattr(update, "command", lambda: [sys.executable, "-c", code])


def check(window, quiet):
    window.statusBar().showMessage("before")
    window.check_updates(quiet=quiet)
    window.wait(lambda: window.update_process is None)
    return window.statusBar().currentMessage()


def test_window_offers_a_restart_after_an_update(window, monkeypatch):
    answer(monkeypatch, update.UPDATED, "third\nsecond")
    check(window, quiet=True)
    assert not window.restart_button.isHidden()
    assert "third\nsecond" in window.restart_button.toolTip()
    answer(monkeypatch, update.CURRENT, "up to date")
    check(window, quiet=True)
    assert not window.restart_button.isHidden()  # still the old code in this window

    window.running["x"] = None  # a download: no restart now
    window.restart_updated()
    assert not window.restart
    window.running.clear()
    window.restart_updated()
    assert window.restart


def test_window_asks_to_restart_once_per_update(window, monkeypatch):
    asked = []
    window.ask_restart = lambda message: asked.append(message) or answers.pop(0)
    answers = [False]
    answer(monkeypatch, update.UPDATED, "third\nsecond")
    check(window, quiet=True)
    assert asked == ["third\nsecond"] and not window.restart  # "Later"
    assert not window.restart_button.isHidden()  # the button stays for later

    check(window, quiet=True)  # the downloaded app reports the installed version on every check
    assert asked == ["third\nsecond"]  # "Later" is not asked again every 6 hours
    answers = [False]
    check(window, quiet=False)  # "Check for updates now" asks again
    assert len(asked) == 2 and not window.restart

    answers = [True]
    answer(monkeypatch, update.UPDATED, "fourth")  # a newer one asks
    check(window, quiet=True)
    assert asked[-1] == "fourth" and window.restart  # "Restart now"


def test_restart_is_asked_for_when_downloads_and_analyses_are_done(window, monkeypatch):
    asked = []
    window.ask_restart = lambda message: asked.append(message) or True
    window.restart_timer.setInterval(10)
    window.queue.append(yt.Track(id="x", title="x"))  # a download waits when the update comes
    window.to_analyse.append(yt.Track(id="y", title="y"))  # and an analysis runs
    answer(monkeypatch, update.UPDATED, "new")
    window.check_updates(quiet=True)
    until(lambda: window.update_process is None)
    assert "when downloads and analyses are done" in window.statusBar().currentMessage()
    window.queue.clear()
    end = time.time() + 0.1  # several looks of the timer
    until(lambda: time.time() > end)
    assert asked == [] and not window.restart  # the analysis still runs
    window.to_analyse.clear()
    until(lambda: asked)
    assert asked == ["new"] and window.restart


def test_restart_is_not_asked_over_another_dialog(window, monkeypatch):
    from PySide6.QtWidgets import QDialog
    asked = []
    window.ask_restart = lambda message: asked.append(message) or False
    window.restart_timer.setInterval(10)
    dialog = QDialog(window)
    dialog.setModal(True)
    dialog.show()
    window.offer_restart("new")
    assert asked == []
    dialog.close()
    until(lambda: asked)
    assert asked == ["new"]


def until(condition):
    """window.wait() also waits for the downloads"""
    qt, end = QApplication.instance(), time.time() + 20
    while not condition():
        assert time.time() < end
        qt.processEvents()
        time.sleep(0.005)


def test_background_check_only_reports_updates(window, monkeypatch):
    for status in (update.CURRENT, update.FAILED):
        answer(monkeypatch, status, "message")
        assert check(window, quiet=True) == "before"
        assert check(window, quiet=False) == "message"
    answer(monkeypatch, update.HELD, "changed files")
    assert check(window, quiet=True) == "changed files"
    assert window.restart_button.isHidden()


def test_helper_that_does_not_start_or_answer(window, monkeypatch):
    for command in (["/nonexistent/python"], [sys.executable, "-c", "raise SystemExit(1)"]):
        monkeypatch.setattr(update, "command", lambda: command)
        assert check(window, quiet=False) == "no answer from the update check"


def test_automatic_updates_can_be_turned_off(window, monkeypatch):
    answer(monkeypatch, update.CURRENT, "up to date")
    window.auto_update.setChecked(False)
    window.auto_check()
    assert window.update_process is None
    window.auto_update.setChecked(True)
    window.auto_check()
    assert window.update_process is not None


def test_close_during_a_check(window, monkeypatch):
    monkeypatch.setattr(update, "command", lambda: [sys.executable, "-c", "import time; time.sleep(60)"])
    window.check_updates()
    window.update_process.waitForStarted()
    window.close()  # the fixture checks that the temporary folder is gone


def test_answer_with_windows_line_ends():
    assert update.parse("updated\r\nthird\r\nsecond\r\n") == (update.UPDATED, "third\nsecond")
