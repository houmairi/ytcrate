# 11. BPM, key, artist and title in the files

**Why:** BPM and key only live in ytcrate's index and Mixxx's database. Tags
in the file are the one thing every DJ program reads on import, so they are
the quickest way to make ytcrate useful outside Mixxx. Depends on 10 (tags
for every format).

**What**
- **BPM and key:** every download is analysed (`analyse.py`, 2-3 s, already
  there) unless "Find BPM and key" already did it; the result goes into the
  file. Setting "Key notation": `Am` (default) or Camelot `8A`.
  | Format | BPM | Key |
  |---|---|---|
  | FLAC, Opus | `BPM` | `INITIALKEY` |
  | MP3, AIFF (ID3) | `TBPM` | `TKEY` |
  | M4A | `tmpo` (whole numbers only) | `----:com.apple.iTunes:initialkey` |
- **Artist and title:** use yt-dlp's `artist` / `track` when YouTube has them
  (YouTube Music tracks). Otherwise split "Artist - Title" (also `–`, `—`),
  strip "(Official Video)", "[HD]", "(Lyrics)" and the like; for
  "Artist - Topic" channels the artist is the channel name without " - Topic".
  The full video title stays in the comment, together with the link.
- **Genre:** as today (issue 6), in every format.
- **Never overwrite:** BPM, key, artist and title are only written when empty
  or written by ytcrate before. Mixxx (when it writes tags) and Mixed In Key
  win.
- **Existing files:** right-click, "Write BPM and key into files" (from the
  index, Mixxx or a new analysis).
- **Check per program** (not settled yet): Rekordbox may only take BPM/key
  from tags when it imports a track, or with "Reload tag"; Serato, Traktor and
  Mixxx read `TBPM`/`TKEY`. Write down what each one does in the README.

**Done when** a fresh download imported into Rekordbox and Mixxx shows
artist, title, genre, BPM and key before either program analyses it (or the
README says why not for that program), with tests for each format.
