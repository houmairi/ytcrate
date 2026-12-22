"""Updates: ytcrate runs from its git checkout, an update is a fast-forward to origin/main.
(The downloadable app has no git: it updates from GitHub's releases, see release.py.)

`python3 -m ytcrate.update` checks and installs. The window runs the same in the background and
reads the output: the status on the first line, then a message. Keep that format: after an
update, a window still running the old code reads the output of the new one. This module must
not import the rest of ytcrate, so that it still works when the app itself does not start.
"""

import io
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRANCH = "main"
CURRENT, UPDATED, HELD, FAILED = "current", "updated", "held", "failed"
FETCH_TIMEOUT = 60
# The new version has to get this far before it is installed
TRIAL = "import ytcrate.app"


class Error(Exception):
    pass


def command() -> list[str]:
    """To be run in ROOT."""
    return [sys.executable, "-m", "ytcrate.update"]


def parse(output: str) -> tuple[str, str]:
    """Output of command() -> (status, message)"""
    # \r\n from a process on Windows
    status, _, message = output.replace("\r\n", "\n").strip().partition("\n")
    if status not in (CURRENT, UPDATED, HELD, FAILED):
        return FAILED, "no answer from the update check"
    return status, message


def _git(root: Path, *args, timeout=30) -> bytes:
    # never ask for a password, neither in a terminal nor in a window
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": ""}
    try:
        result = subprocess.run(
            ["git", *args], cwd=root, env=env, timeout=timeout,
            stdin=subprocess.DEVNULL, capture_output=True,
        )
    except FileNotFoundError:
        raise Error("git not found") from None
    except subprocess.TimeoutExpired:
        raise Error(f"git {args[0]} took too long") from None
    if result.returncode:
        lines = result.stderr.decode("utf-8", "replace").strip().splitlines()
        raise Error(lines[0] if lines else f"git {args[0]} failed")
    return result.stdout


def _text(root: Path, *args) -> str:
    return _git(root, *args).decode("utf-8", "replace").strip()


def _problem(root: Path, commit: str) -> str:
    """Why this version does not start here (e.g. a package is missing), "" if it does."""
    with tempfile.TemporaryDirectory(prefix="ytcrate-update-") as folder:
        with tarfile.open(fileobj=io.BytesIO(_git(root, "archive", "--format=tar", commit))) as tar:
            tar.extractall(folder, filter="data")
        try:
            result = subprocess.run(
                [sys.executable, "-B", "-c", TRIAL], cwd=folder, timeout=60,
                stdin=subprocess.DEVNULL, capture_output=True,
            )
        except subprocess.TimeoutExpired:
            return "it takes too long to start"
    if not result.returncode:
        return ""
    lines = result.stderr.decode("utf-8", "replace").strip().splitlines()
    return lines[-1] if lines else "unknown error"


def update(root: Path = ROOT) -> tuple[str, str]:
    """Fetch, and install if there is something new -> (status, message)"""
    try:
        if Path(_text(root, "rev-parse", "--show-toplevel")).resolve() != Path(root).resolve():
            raise Error(f"{root} is not a git checkout of its own")
        _git(root, "fetch", "--quiet", "origin", BRANCH, timeout=FETCH_TIMEOUT)
        new = _text(root, "rev-parse", f"refs/remotes/origin/{BRANCH}")
        changes = _text(root, "log", "--format=%s", f"HEAD..{new}").splitlines()
        if not changes:
            return CURRENT, "ytcrate is up to date (" + _text(
                root, "log", "-1", "--format=%h, %cd", "--date=short") + ")"

        # Only a plain copy of main is touched, never somebody's work in progress
        branch = _text(root, "branch", "--show-current")
        if branch != BRANCH:
            return HELD, f"Update not installed: {root} is on {branch or 'no branch'}, not {BRANCH}"
        if _text(root, "status", "--porcelain", "--untracked-files=no"):
            return HELD, f"Update not installed: there are changed files in {root}"
        if _text(root, "log", "--format=%h", f"{new}..HEAD"):
            return HELD, f"Update not installed: {BRANCH} in {root} has commits that are not on GitHub"
        problem = _problem(root, new)
        if problem:
            return HELD, f"Update not installed, the new version does not start here: {problem}"

        _git(root, "merge", "--quiet", "--ff-only", new)
        return UPDATED, "\n".join(changes)
    except Error as e:
        return FAILED, f"Could not check for updates: {e}"


if __name__ == "__main__":
    result, text = update()
    print(result, text, sep="\n")
    sys.exit(result == FAILED)
