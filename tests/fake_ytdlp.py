#!/usr/bin/env python3
"""Stands in for yt-dlp: fails with the messages in $FAKE_ERRORS first, then works."""
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
urls = args[args.index("--") + 1 :]
if "-O" in args:  # playlist track counts; "PLbroken…" fails
    for url in urls:
        pid = url.split("list=")[1]
        if pid.startswith("PLbroken"):
            print(f"ERROR: [youtube:tab] {pid}: not found", file=sys.stderr)
        else:
            print(f"ytcrate-count {pid} {len(pid)}", flush=True)
    sys.exit()
if "-J" in args:
    entries = []
    if "search_query=" in urls[0]:  # playlist search: 25 playlists, one broken
        entries = [
            {"_type": "url", "id": pid, "url": f"https://www.youtube.com/playlist?list={pid}",
             "title": f"Mix {n}", "channel": "Curator"}
            for n, pid in enumerate([f"PL{n:03d}" for n in range(24)] + ["PLbroken"])
        ]
    elif "list=" in urls[0]:
        entries = [{"id": f"{n:011d}", "title": f"Track {n}"} for n in range(1, 4)]
        pid = urls[0].split("list=")[1]
        print(json.dumps({"id": pid, "title": f"List {pid}", "channel": "Curator", "entries": entries}))
        sys.exit()
    print(json.dumps({"entries": entries}))
    sys.exit()
home = next(a for a in args if a.startswith("home:"))[5:]
state = Path(home, "errors.txt")
errors = state.read_text().splitlines() if state.exists() else []
if errors:
    state.write_text("\n".join(errors[1:]))
    sys.exit(errors[0])
folder = Path(home, os.path.dirname(args[args.index("-o") + 1]))
folder.mkdir(parents=True, exist_ok=True)
file = folder / (args[-1][-11:] + ".flac")
file.write_bytes(b"fLaC")
print("ytcrate-progress  50.0%")
print(f"ytcrate-file {file}")
