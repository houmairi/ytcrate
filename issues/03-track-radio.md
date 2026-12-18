# 3. Track radio: similar tracks from a song

**Why:** The Spotify "song radio" feature: start from one track, get a list of
similar ones to dig through. Great for finding the next track in a set.

**What**
- Context menu on any track: "Similar tracks". Opens a list in the table, with
  download and drag as usual.
- Also works for files already in `~/Music` (the video id is in the `purl` tag).

**How (checked 2026-12-18)**
YouTube builds an automatic "Mix" playlist for every video, id `RD<video id>`:

    yt-dlp --flat-playlist --print '%(title)s' \
      'https://www.youtube.com/watch?v=<ID>&list=RD<ID>'

For "Fred again.. – Delilah" it returned related Fred again.. tracks. Results
lean towards the same artist; mixing in the radio of 2–3 seed tracks may give
more variety.

**Done when** "Similar tracks" lists about 25 tracks, the seed track is not
repeated, and the list can be saved as a crate (issue 4).
