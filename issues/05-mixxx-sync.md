# 5. Crates and playlists show up in Mixxx

**Why:** In rekordbox, streaming playlists appear right in the library
sidebar. Mixxx has no plugin API for library sources, so ytcrate has to put
its playlists into Mixxx itself.

**Options to investigate**
1. **M3U import (manual):** Mixxx → Library → Playlists → Import. Works
   today, but is a manual step and does not update.
2. **Write to Mixxx's database:** `~/.mixxx/mixxxdb.sqlite` has `crates` /
   `crate_tracks` and `Playlists` / `PlaylistTracks` tables. ytcrate could
   create or update a crate per ytcrate crate/playlist. Risk: Mixxx overwrites
   or crashes if the database changes while it runs; only write when Mixxx is
   closed, and back the file up first. Tracks must exist in `library` /
   `track_locations` (Mixxx adds them on its library rescan).
3. **Folder per playlist:** already the case for own playlists
   (`~/Music/<playlist>/`), visible in Mixxx under Computer → Music. No crate
   features, but zero risk.

**Done when** a ytcrate crate appears as a Mixxx crate with the same tracks
and order after starting Mixxx, without manual import, and Mixxx's own crates
are never touched.
