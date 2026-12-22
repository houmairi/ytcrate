# 10. Audio format: M4A (AAC) by default, no re-encoding

**Why:** Today `-f ba -x --audio-format flac` takes YouTube's best audio
(usually Opus around 130 kbps) and stores it as FLAC. The file is 5-6× bigger
and not better: FLAC keeps the decoded lossy audio exactly, it cannot bring
back what YouTube's encoder threw away. DJ software then shows it as lossless
(1411 kbps-ish), which is misleading.

**Formats (setting "File format", per new download)**
| Format | How | Plays in | Size |
|---|---|---|---|
| **M4A (AAC), default** | YouTube's AAC stream as it is (`-f "ba[ext=m4a]/ba" -x --audio-format m4a`, no re-encoding when it is already AAC). With YouTube Music Premium cookies, the 256 kbps stream is picked | Rekordbox, Serato, Traktor, Mixxx, Engine DJ, djay, CDJs/XDJs | ~1 MB/min |
| Opus (original) | YouTube's best stream as it is | Mixxx; not Rekordbox or CDJs | ~1 MB/min |
| MP3 320 | re-encoded: a second lossy step (small loss) | everything, also old players | ~2.4 MB/min |
| AIFF | decoded, uncompressed: no further loss, no quality gained | everything incl. old CDJs | ~10 MB/min |
| FLAC | decoded, lossless: as today | most software, CDJ-2000NXS2 and newer | ~5-6 MB/min |

If a video has no AAC stream, the best one is converted to AAC (256 kbps).

**What has to change** (everything assumes FLAC today)
- `library.py`: scan finds every format, reads the video id (`purl`) from
  each. Check where yt-dlp `--embed-metadata` puts the link in M4A / MP3 /
  AIFF / Opus; if it does not, write it ourselves.
- Tag reading/writing for all formats: use **mutagen** (GPL-2+, pure Python)
  instead of the own FLAC writer, keeping its rules (never a half-written file,
  padding).
- `crates.py`, `mixxx_sync.py` (`flac_info`: duration, sample rate),
  `app.py` (dropped or pasted files, `.flac` checks), "Set genre…",
  `--embed-thumbnail` for each format.
- Existing FLAC files stay and keep working: a library can mix formats.

**Done when** a new download is `.m4a` with the codec and bitrate of the
source (ffprobe), plays in Rekordbox and Mixxx, and "✓ ready", genre, crates,
Mixxx sync, "Similar tracks" from a file and BPM/key work for every format.
