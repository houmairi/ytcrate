#!/bin/bash
# Start ytcrate with the system Python (needs python3-pyside6, python3-mutagen and ffmpeg; yt-dlp is set up at first start).
cd "$(dirname "$(readlink -f "$0")")" && exec /usr/bin/python3 -m ytcrate "$@"
