#!/bin/bash
# Start ytcrate with the system Python (needs python3-pyside6, yt-dlp, ffmpeg).
cd "$(dirname "$(readlink -f "$0")")" && exec /usr/bin/python3 -m ytcrate "$@"
