# ytcrate

Search YouTube, your own playlists and playlists by genre, download with a double-click, drag the
track onto a Mixxx deck.

    ./ytcrate.sh            # uses ~/Music
    ./ytcrate.sh ~/other    # another music folder
    python3 -m pytest       # tests

Needs PySide6, yt-dlp and ffmpeg. Node is used by yt-dlp if present.

- **Playlist tracks** go to `~/Music/<playlist>/NNN - Title.flac` and into
  `~/Music/archive.txt`: same layout and archive as the yt-dlp playlist command,
  so both can be mixed.
- **Genres** (sidebar) list playlists other channels curate, found by YouTube's
  "Type: Playlist" search filter; "Extra words" (e.g. `2026`, `melodic`) are
  added to the search. Their tracks go to `~/Music/Followed/<playlist>/` and
  not into the archive, which stays for your own playlists.
- **Search results** go to `~/Music/YouTube/` and not into the archive, so a
  later playlist run still fetches the track into its playlist folder.
- "✓ ready" is found through the YouTube link in the FLAC tags (`purl`), so
  renamed or moved files are still recognised.
- YouTube refuses some downloads at random (HTTP 403). They are retried up to
  8 times. From 5 waiting tracks on there is a pause between downloads.
- The channel is set in `ytcrate/yt.py` (`CHANNEL`).
