# 6. Genre tag in downloaded files

**Why:** Mixxx can sort and search by genre, but downloaded tracks have no
genre tag. Tracks found through the genre browser already have one.

**What**
- When a track is downloaded from a genre playlist (issue 1), write that genre
  to the FLAC `GENRE` tag (yt-dlp `--parse-metadata` or
  `--replace-in-metadata`, or `metaflac` afterwards).
- Context menu "Set genre…" for files already in `~/Music`, several at once.
- Never overwrite an existing genre without asking.

**Done when** the genre column in Mixxx shows the genre after a rescan.
