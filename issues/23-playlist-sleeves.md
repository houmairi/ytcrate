# 23. Playlists and genres as sleeves

**Why:** Playlists are found by looking, not by reading a table. Picture:
`design/genres.png`.

**What**
- One grid of sleeves for My playlists, Followed and genre results: cover,
  title, channel, number of tracks. As many columns as fit, at least 220 px
  each. Covers from 21.
- Genre results and followed playlists have a "Follow" / "Following" button on
  the sleeve; "Following" unfollows, files stay.
- **Genres tab:** all genres (`yt.GENRES`) as buttons on top, the chosen one in
  honey, then the fields "Other genre" and "Extra words"; the title block in
  honey with the genre and "10 playlists from other channels". Before one is
  chosen: "Pick a genre".
- Counts come in one by one as today ("…", then the number, "?" if not found).
- A click or Return opens the playlist, "← Playlists" goes back to the grid at
  the same scroll position. Arrow keys move between sleeves. Right-click menu
  as today.

**Done when** all three tabs show sleeves as in the picture; following from a
sleeve shows in Followed at once; loading, nothing found and an error each say
so in the grid; 100 playlists scroll smoothly.
