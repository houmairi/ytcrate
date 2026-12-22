"""Small real audio files for tests, made by ffmpeg the way yt-dlp makes them.

Each format is made once (0.2 s of a tone) and kept in a cache folder; make() copies it
and writes the tags like yt-dlp's --embed-metadata does, through ffmpeg."""

import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

CODECS = {
    "m4a": ["-c:a", "aac", "-b:a", "64k"],
    "opus": ["-c:a", "libopus", "-b:a", "32k"],
    "mp3": ["-c:a", "libmp3lame", "-b:a", "64k"],
    "aiff": ["-c:a", "pcm_s16be", "-write_id3v2", "1"],
    "flac": ["-c:a", "flac"],
}
USER = os.getuid() if hasattr(os, "getuid") else os.environ.get("USERNAME", "user")  # Windows: no uid
CACHE = Path(tempfile.gettempdir()) / f"ytcrate-test-audio-{USER}"


def make(path, tags: dict[str, str] | None = None, seconds: float = 0.2) -> Path:
    """An audio file of the format its suffix names, with these tags (ffmpeg's names)."""
    path = Path(path)
    kind = path.suffix.lstrip(".").lower()
    key = hashlib.md5(repr((kind, sorted((tags or {}).items()), seconds)).encode()).hexdigest()
    cached = CACHE / f"{key}.{kind}"
    if not cached.exists():
        CACHE.mkdir(exist_ok=True)
        temp = CACHE / f".{key}.{os.getpid()}.{kind}"
        metadata = [arg for k, v in (tags or {}).items() for arg in ("-metadata", f"{k}={v}")]
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
             "-ar", "48000", "-ac", "2", *CODECS.get(kind, []), *metadata, str(temp)],
            check=True,
        )
        os.replace(temp, cached)
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(cached, path)
    return path
