# 22. Window: tabs on top, crates as a shelf, title block

**Why:** Four lists squeezed into one sidebar become one place each. The crates,
the heart of the app, are always one click away. Picture: `design/crate.png`.

**What**
- **Top bar:** "ytcrate", the tabs Crates, My playlists, Followed and Genres,
  the search field, Options (same menu as today). The sidebar goes.
- **Crates tab:** a shelf of sleeves (cover 112 px, name, number of tracks), the
  open one with a record looking out on the right, "New crate" at the end.
  More crates than fit scroll sideways (wheel, arrow keys); the open one is
  always in view.
- The shelf does what the crate list does today: tracks dropped on a sleeve are
  added to it, dropped on "New crate" or beside the sleeves make a new one; the
  sleeve under the mouse is marked. While tracks are dragged in another tab,
  the shelf slides in at the top, so they can be dropped from anywhere.
  Right-click: New, Rename, Delete, Open folder.
- **My playlists, Followed, Genres tabs:** today's lists and the genre results
  in the content area until 23 makes sleeves of them. Without a channel, My
  playlists says so with a button to set it.
- **Title block** above the tracks: name, "12 tracks, 1 h 17 min, 120 to 126
  BPM" (what is known), the buttons that fit the list ("Find BPM and key",
  "Download missing (3)", "Follow", "← Playlists") and the five bars. Colour by
  place, see 18. Long names end in "…" with the full name in the tooltip.
- **Foot line:** the status messages, Mixxx and Rekordbox state and "Updated:
  restart" from today's status bar.
- ytcrate remembers window size, tab and open crate.
- Smaller windows as written in 18.

**Done when** everything reachable from the sidebar, toolbar and status bar
today is reachable in the new window, by mouse and by keyboard; dropping tracks
onto crates works from every tab; at 1000 × 650 at least 6 tracks show; the
tests that used the sidebar are adapted, not removed.
