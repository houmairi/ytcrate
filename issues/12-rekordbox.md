# 12. Crates in Rekordbox (rekordbox XML)

**Why:** Mixxx is the only DJ program that gets ytcrate's crates (issue 5).
Rekordbox is the most used one. Its own database (`master.db`, encrypted
since v6) must not be written to.

**What**
- The supported way: a **rekordbox XML** file. Rekordbox shows it in the
  sidebar under "rekordbox xml" (Preferences → View → Layout → rekordbox xml,
  and Preferences → Advanced → Database → Imported Library: the file).
  From there, playlists are dragged or imported into the collection.
- ytcrate keeps `~/Music/ytcrate-rekordbox.xml` up to date after every change
  (written to a temp file and moved: never half written). Rekordbox reads it
  only when it is refreshed, so it is safe while Rekordbox runs.
- Contents: `COLLECTION` with one `TRACK` per downloaded crate track (`Name`,
  `Artist`, `Genre`, `Kind`, `TotalTime`, `AverageBpm`, `Tonality`, `Location`
  as `file://localhost/…` URI, also `C:/` paths on Windows), and a `PLAYLISTS`
  folder "ytcrate" with one playlist per crate in crate order.
  Not downloaded tracks are left out (as in Mixxx).
- **DJ software setting:** Options → "DJ software": Mixxx (crates into its
  library, as today), Rekordbox (XML), each on or off, with a short how-to for
  Rekordbox. Others follow in issue 15.
- Check with Rekordbox 6 and 7 that a re-read picks up changed crates and
  their order.

**Done when** in Rekordbox on Windows and macOS the crates show up under
"rekordbox xml" with the right tracks, order, BPM and key, a changed crate
shows its changes after a refresh, and ytcrate never touches Rekordbox's own
database.
