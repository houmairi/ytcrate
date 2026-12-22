"""`python3 -m ytcrate`, and the downloadable app's entry point (packaging/ytcrate.spec).

The app has no Python to run ytcrate's helper modules with, so it runs itself with an option
(system.helper): `--analyse …` and `--fetch-ytdlp …` do that module's work, without a window."""

import sys

from ytcrate import system


def run(argv: list[str]):
    if argv and argv[0] == system.HELPERS["analyse"]:
        system.setup_path()
        from ytcrate import analyse
        analyse.main(argv[1:])
    elif argv and argv[0] == system.HELPERS["ytdlp_fetch"]:
        from ytcrate import ytdlp_fetch
        sys.exit(ytdlp_fetch.main(argv[1:]))
    else:
        from ytcrate.app import main
        main(argv)


if __name__ == "__main__":
    run(sys.argv[1:])
