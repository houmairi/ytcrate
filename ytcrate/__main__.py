"""`python3 -m ytcrate`, and the downloadable app's entry point (packaging/ytcrate.spec).

The app has no Python to run ytcrate's helper modules with, so it runs itself with an option
(system.helper): `--analyse …`, `--fetch-ytdlp …` and `--fetch-thumbs …` do that module's work, without a window.
`--self-check` is for the build (.github/workflows/build.yml); `--self-test` is the same and
prints the version first: an update runs it before it installs a new copy (release.py).
`--update` and `--finish-update` are the downloadable app's updates (release.py)."""

import sys
from pathlib import Path

from ytcrate import system


def self_check() -> int:
    """For the build: Qt starts and finds a platform, the app brings its ffmpeg, Jost and the cover drawings (prints what it found)."""
    import shutil

    system.setup_path()
    from PySide6.QtWidgets import QApplication

    import ytcrate.app  # noqa: F401 (everything the window needs is inside)
    from ytcrate import covers, theme

    qt = QApplication(sys.argv[:1])
    ffmpeg, bundle = shutil.which("ffmpeg"), system.bundle()
    font = theme.load_fonts()
    drawn = covers.drawn()
    print(f"platform {qt.platformName()}, ffmpeg {ffmpeg}, ffprobe {shutil.which('ffprobe')}, font {font},"
          f" covers {drawn}", flush=True)
    if font is None:
        print(f"Jost did not load from {theme.FONTS}", file=sys.stderr)
        return 1
    if drawn != len(covers.DRAWINGS) or drawn == 0:
        print(f"The cover drawings did not load from {covers.FOLDER}", file=sys.stderr)
        return 1
    if bundle is not None and not (ffmpeg and Path(ffmpeg).parent == bundle / "ffmpeg"):
        print("ffmpeg is not the app's own", file=sys.stderr)
        return 1
    return 0


def run(argv: list[str]):
    if argv and argv[0] == system.HELPERS["analyse"]:
        system.setup_path()
        from ytcrate import analyse
        analyse.main(argv[1:])
    elif argv and argv[0] in ("--self-check", "--self-test"):
        if argv[0] == "--self-test":
            print(f"ytcrate {system.app_version()}", flush=True)
        sys.exit(self_check())
    elif argv and argv[0] == system.HELPERS["release"]:
        from ytcrate import release
        sys.exit(release.main(argv[1:]))
    elif argv and argv[0] == "--finish-update":
        from ytcrate import release
        sys.exit(release.finish_main(argv[1:]))
    elif argv and argv[0] == system.HELPERS["ytdlp_fetch"]:
        from ytcrate import ytdlp_fetch
        sys.exit(ytdlp_fetch.main(argv[1:]))
    elif argv and argv[0] == system.HELPERS["thumbs"]:
        from ytcrate import thumbs
        sys.exit(thumbs.main(argv[1:]))
    else:
        from ytcrate.app import main
        main(argv)


if __name__ == "__main__":
    run(sys.argv[1:])
