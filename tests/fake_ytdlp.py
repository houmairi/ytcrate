#!/usr/bin/env python3
"""Stands in for yt-dlp: fails with the messages in $FAKE_ERRORS first, then works.

Searches (ytsearch…) list 5 videos search00000…search00004 by "Finder", none for "Nothing…",
and fail for "Broken…". A playlist search
finds 25 playlists, none for "Nothing…", and fails for "Broken…". A channel's
playlists page (…/@handle/playlists) lists 2 playlists "<handle> 1", "<handle> 2".
Playlists come with thumbnails whose addresses tests/fake_thumbs.py knows.
Downloads are real files (tests/audio.py) of the format asked for, with the title and
artist of $FAKE_META. With $FAKE_LOG set, each call appends its arguments to that file as a JSON line."""
import hashlib
import json
import os
import sys
from pathlib import Path

import audio

args = sys.argv[1:]
urls = args[args.index("--") + 1 :]
if os.environ.get("FAKE_LOG"):
    with open(os.environ["FAKE_LOG"], "a") as log:
        log.write(json.dumps(args) + "\n")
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
    if "search_query=Nothing" in urls[0]:  # a genre without playlists
        entries = []
    elif "search_query=Broken" in urls[0]:
        sys.exit("ERROR: [youtube:search] Unable to download webpage: HTTP Error 429: Too Many Requests")
    elif "search_query=" in urls[0]:  # playlist search: 25 playlists, one broken
        entries = [
            {"_type": "url", "id": pid, "url": f"https://www.youtube.com/playlist?list={pid}",
             "title": f"Mix {n}", "channel": "Curator",
             "thumbnails": [{"url": f"https://i.ytimg.com/vi/good{n}/hq720.jpg", "width": 720, "height": 404}]}
            for n, pid in enumerate([f"PL{n:03d}" for n in range(24)] + ["PLbroken"])
        ]
    elif urls[0].endswith("/playlists"):  # a channel's own playlists
        handle = urls[0].split("/")[-2]
        entries = [
            {"_type": "url", "id": f"PL{handle[1:]}{n}", "url": f"https://www.youtube.com/playlist?list=PL{handle[1:]}{n}",
             "title": f"{handle} {n}",
             # the first one's picture loads (tests/fake_thumbs.py), the second one's fails
             "thumbnails": [{"url": f"https://i.ytimg.com/pl_c/{'good' if n == 1 else 'lost'}{handle}/a.jpg",
                             "width": 480, "height": 480}]}
            for n in (1, 2)
        ]
    elif urls[0].startswith("ytsearch"):  # a search: 5 videos, none for "Nothing…", fails for "Broken…"
        words = urls[0].split(":", 1)[1]
        if words.startswith("Broken"):
            sys.exit("ERROR: [youtube:search] Unable to download API page: HTTP Error 429: Too Many Requests")
        if not words.startswith("Nothing"):
            entries = [{"id": f"search{n:05d}", "title": f"Found {n}", "channel": "Finder"} for n in range(5)]
    elif "list=RD" in urls[0]:  # a mix: the seed, 12 by its artist, then 48 by others
        vid = urls[0].split("v=")[1][:11]
        if vid.startswith("broken"):
            sys.exit(f"ERROR: [youtube:tab] RD{vid}: This playlist type is unviewable.")
        tag = hashlib.md5(vid.encode()).hexdigest()[:4]  # ids of its own per mix
        limit = int(args[args.index("-I") + 1].lstrip(":")) if "-I" in args else 61
        entries = [{"id": vid, "title": f"Seed {vid}", "channel": f"Artist {vid}"}]
        entries += [{"id": f"{tag}s{n:06d}", "title": f"Same {vid} {n}", "channel": f"Artist {vid}"}
                    for n in range(12)]
        entries += [{"id": f"{tag}o{n:06d}", "title": f"Other {vid} {n}", "channel": f"Band {tag}{n}"}
                    for n in range(48)]
        print(json.dumps({"id": f"RD{vid}", "title": f"Mix - {vid}", "entries": entries[:limit]}))
        sys.exit()
    elif "list=" in urls[0]:
        entries = [{"id": f"{n:011d}", "title": f"Track {n}"} for n in range(1, 4)]
        pid = urls[0].split("list=")[1]
        thumbnails = [{"url": f"https://i.ytimg.com/pl_c/good{pid}/b.jpg", "width": 480, "height": 480}]
        print(json.dumps({"id": pid, "title": f"List {pid}", "channel": "Curator", "entries": entries,
                          "thumbnails": thumbnails}))
        sys.exit()
    print(json.dumps({"entries": entries}))
    sys.exit()
if args[args.index("-o") + 1] == "-":  # the audio itself: $FAKE_AUDIO
    errors = Path(os.environ["FAKE_AUDIO"] + ".errors")
    lines = errors.read_text().splitlines() if errors.exists() else []
    if lines:
        errors.write_text("\n".join(lines[1:]))
        sys.exit(lines[0])
    sys.stdout.buffer.write(Path(os.environ["FAKE_AUDIO"]).read_bytes())
    sys.exit()
home = next(a for a in args if a.startswith("home:"))[5:]
state = Path(home, "errors.txt")
errors = state.read_text().splitlines() if state.exists() else []
if errors:
    state.write_text("\n".join(errors[1:]))
    sys.exit(errors[0])
folder = Path(home, os.path.dirname(args[args.index("-o") + 1]))
folder.mkdir(parents=True, exist_ok=True)
kind = args[args.index("--audio-format") + 1] if "--audio-format" in args else args[args.index("--recode-video") + 1]
file = folder / f"{args[-1][-11:]}.{kind}"
# What YouTube knows of a video, from $FAKE_META (JSON by id): printed like yt-dlp's
# --print of ytcrate-meta, written like --embed-metadata (title: track or title, artist: artist or channel)
known = json.loads(Path(os.environ["FAKE_META"]).read_text()) if os.environ.get("FAKE_META") else {}
meta = known.get(args[-1][-11:], {})
tags = {"genre": "Music"}
if meta:
    tags |= {"title": meta.get("track") or meta["title"], "artist": meta.get("artist") or meta.get("channel", "")}
    print("ytcrate-meta " + json.dumps(meta))
# A real file of the asked format with YouTube's category as GENRE (and no link: the app writes it)
audio.make(file, tags)
print("ytcrate-progress  50.0%")
print(f"ytcrate-file {file}")
