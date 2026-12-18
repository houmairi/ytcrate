# ytcrate

Search YouTube, your own playlists, playlists by genre and tracks similar to a
song, download with a double-click, drag the track onto a Mixxx deck.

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
- **Followed playlists** (sidebar, under "My playlists"): "Follow" on a genre
  playlist (button above the tracks or right-click in the list) or on a pasted
  playlist link. They are kept in the app settings and download like genre
  playlists to `~/Music/Followed/<playlist>/`; "Download missing" fetches what
  the curator added since. Unfollow only takes it off the list, files stay.
- **Track index** `~/Music/ytcrate.sqlite`: every download with its title,
  channel, source playlist or search, genre, file, BPM and key. BPM and key
  come from Mixxx's library (`~/.mixxx/mixxxdb.sqlite`, opened read-only, safe
  while Mixxx runs) and show as columns; they are not computed by ytcrate.
- **Similar tracks** (right-click a track): a "song radio" of about 25 tracks,
  merged from YouTube's automatic mix of the track (`RD<video id>`) and the mixes
  of two tracks by other artists from it, at most 4 per channel, without the
  track itself. Takes about 4 s. For a file already in `~/Music`, drop it on the
  window (from Mixxx or a file manager) or paste its path into the search field:
  the video id comes from its `purl` tag. Downloads go to `~/Music/YouTube/`
  like search results.
- **Search results** go to `~/Music/YouTube/` and not into the archive, so a
  later playlist run still fetches the track into its playlist folder.
- "✓ ready" is found through the YouTube link in the FLAC tags (`purl`), so
  renamed or moved files are still recognised.
- YouTube refuses some downloads at random (HTTP 403). They are retried up to
  8 times. From 5 waiting tracks on there is a pause between downloads.
- The channel is set in `ytcrate/yt.py` (`CHANNEL`).
