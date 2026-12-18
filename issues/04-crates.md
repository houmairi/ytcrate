# 4. Own crates in ytcrate

**Why:** Build your own set lists from any source (own playlists, genre
playlists, search, track radio) without touching YouTube.

**What**
- "New crate" in the sidebar; add tracks by drag and drop or context menu
  "Add to crate".
- Tracks not yet downloaded can be added; "Download missing" fetches them.
- Reorder, remove, rename, delete crate (files stay).
- Stored as M3U files in `~/Music/Playlists/<crate>.m3u` with relative
  paths, so other players can read them too. Video ids kept in
  `#EXTINF`-style comments for tracks not downloaded yet.

**Done when** a crate with tracks from three different sources can be created,
restored after restart, and downloaded completely.
