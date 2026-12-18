# ytcrate

Search YouTube and your own playlists, download with a double-click, drag the
track onto a Mixxx deck.

    ./ytcrate.sh            # uses ~/Music
    ./ytcrate.sh ~/other    # another music folder
    python3 -m pytest       # tests

Needs PySide6, yt-dlp and ffmpeg. Node is used by yt-dlp if present.

- **Playlist tracks** go to `~/Music/<playlist>/NNN - Title.flac` and into
  `~/Music/archive.txt`: same layout and archive as the yt-dlp playlist command,
  so both can be mixed.
- **Search results** go to `~/Music/YouTube/` and not into the archive, so a
  later playlist run still fetches the track into its playlist folder.
- "✓ ready" is found through the YouTube link in the FLAC tags (`purl`), so
  renamed or moved files are still recognised.
- YouTube refuses some downloads at random (HTTP 403). They are retried up to
  8 times. From 5 waiting tracks on there is a pause between downloads.
- The channel is set in `ytcrate/yt.py` (`CHANNEL`).
