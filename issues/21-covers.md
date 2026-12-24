# 21. Covers for crates and playlists

**Why:** Crates and playlists show as sleeves (22, 23), and ytcrate has no
covers yet.

**What**
- `ytcrate/covers.py`: `cover(crate or playlist, size)` gives a pixmap, sharp
  on high-DPI screens too.
- **Crates:** one of the six drawings in `design/covers/` (moved to
  `ytcrate/assets/covers/`), each also turned by 180°. A new crate gets the one
  used least; it is kept in the app settings, moves along when the crate is
  renamed and goes when it is deleted. An empty crate has a plain cream sleeve.
- **Playlists** (own, followed, genre results): their YouTube thumbnail, cropped
  to a square from the middle. The list yt-dlp already fetches should have its
  address (check it for all three lists; if one has none, leave it at the
  drawing). Until it is there, or if it fails, one of the drawings, chosen by
  the playlist's id so it is always the same.
- Thumbnails are fetched in the background by a helper process like
  `ytdlp_fetch` (the app is built without QtNetwork), a few at a time, only for
  playlists that show, only from YouTube's image servers over https, at most
  2 MB each. Kept in ytcrate's data folder, at most 50 MB, oldest out first.
- README: "How it works" says that thumbnails are loaded from YouTube.

**Done when** covers show for all crates and playlists, stay the same after a
restart and a rename; without internet everything works with the drawings;
the window never waits for a thumbnail; tests cover the choice of drawing, the
crop, the cache limit and a failed or oversized download (no real network).
