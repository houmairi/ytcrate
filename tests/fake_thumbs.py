#!/usr/bin/env python3
"""Stands in for `python -m ytcrate.thumbs FOLDER URL…` without network: the real fetch_all,
with answers from here. An address with "good" in it gets the picture in $FAKE_THUMB, one with
"big" more than thumbs.MAX_BYTES, every other one fails like a lost connection."""
import io
import os
import sys
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ytcrate import thumbs  # noqa: E402


def opener(url):
    if "good" in url:
        return io.BytesIO(Path(os.environ["FAKE_THUMB"]).read_bytes())
    if "big" in url:
        return io.BytesIO(b"\xff\xd8\xff" + b"0" * thumbs.MAX_BYTES)
    raise urllib.error.URLError("no internet")


thumbs.fetch_all(sys.argv[2:], Path(sys.argv[1]), opener, report=lambda line: print(line, flush=True))
