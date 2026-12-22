# 17. Crates in Traktor Pro (playlist NML)

**Why:** Traktor imports playlists from NML files, its own XML format. That
gets ytcrate's crates into Traktor without touching `collection.nml`.
Decided in 15.

**What**
- A "DJ software" setting "Traktor (NML file)", off by default.
- ytcrate keeps `~/Music/ytcrate-traktor.nml` up to date like the rekordbox
  XML (12): rewritten at start, a few seconds after a change and on quit, only
  when its bytes change, through a temp file, safe while Traktor runs.
- Contents: `COLLECTION` with one `ENTRY` per downloaded crate track (title,
  artist, genre, `LOCATION` with `VOLUME`, `DIR` in `/:a/:b/:` form, `FILE`;
  `TEMPO BPM`, `MUSICAL_KEY`/key text, `INFO PLAYTIME`), and `PLAYLISTS` with a
  folder "ytcrate" and one playlist per crate in crate order
  (`PRIMARYKEY TYPE="TRACK" KEY="<volume><dir><file>"`). Windows: drive letter
  in `VOLUME`, never in `DIR`. Not downloaded tracks are left out.
- README how-to: drag `ytcrate-traktor.nml` onto "Playlists" in Traktor's
  browser (or right-click → Import Playlist); after a change, import again.
- Check by hand with Traktor Pro 4 whether a second import replaces the
  playlists or adds copies; if it adds copies, say in the how-to to delete the
  old ones first (or write one NML per crate if that imports cleaner).
- `collection.nml` is never written.

**Done when** in Traktor Pro 4 (checked by hand at least once) importing the
file gives the crates under "ytcrate" with the right tracks, order, BPM and
key, playable on Windows and macOS paths, and a changed crate shows its
changes after a re-import; tests cover the file (parsed back, paths on
Windows and macOS, order, escaping).
