#!/usr/bin/env python3
"""Stands in for yt-dlp: fails with the messages in $FAKE_ERRORS first, then works."""
import os
import sys
from pathlib import Path

args = sys.argv[1:]
if "-J" in args:
    print('{"entries": []}')
    sys.exit()
home = next(a for a in args if a.startswith("home:"))[5:]
state = Path(home, "errors.txt")
errors = state.read_text().splitlines() if state.exists() else []
if errors:
    state.write_text("\n".join(errors[1:]))
    sys.exit(errors[0])
file = Path(home, args[-1][-11:] + ".flac")
file.write_bytes(b"fLaC")
print("ytcrate-progress  50.0%")
print(f"ytcrate-file {file}")
