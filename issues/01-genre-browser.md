# 1. Genre browser: find playlists by genre

**Why:** Today ytcrate only shows the @Roktoru playlists and single-track
search. To dig for music in a genre, you need playlists other people curate.

**What**
- A "Genres" section in the sidebar with presets (House, Deep House, Afro
  House, Tech House, Techno, Drum & Bass, Hip-Hop, R&B, Disco, …) and a field
  for a custom genre.
- Clicking a genre lists matching **playlists** (title, channel, track count).
  Clicking a playlist opens its tracks in the existing table, with the same
  download and drag behaviour as now.
- Optional extra words, e.g. year ("2026") or mood ("melodic", "old school").

**How (checked 2026-12-18)**
YouTube's playlist filter works with yt-dlp:

    yt-dlp --flat-playlist --print '%(title)s | %(url)s' \
      'https://www.youtube.com/results?search_query=deep+house&sp=EgIQAw%3D%3D'

returned 5 real playlists ("Deep House 2027", "OLD SCHOOL DEEP HOUSE", …).
`sp=EgIQAw%3D%3D` = filter "Type: Playlist". Add the function to `yt.py` next
to the track search; the result type is a playlist, not a track.

**Done when**
- A preset genre shows at least 20 playlists within a few seconds.
- Opening one and downloading a track puts it in `~/Music/<playlist>/` like
  your own playlists. Decide: archive or not (see issue 2).
- Tests for the new command line and parsing in `tests/test_yt.py`.
