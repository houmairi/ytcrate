# 2. Follow playlists from other channels

**Why:** A good playlist found through the genre browser (issue 1) or pasted as
a link should stay in the sidebar, like a followed playlist in Spotify.

**What**
- "Follow" button / context menu on a playlist; followed playlists get their
  own sidebar section under "My playlists".
- Saved in the app settings (`QSettings`): URL, title, channel, optional genre.
- "Download missing" works for followed playlists as for your own, so new
  tracks the curator adds can be fetched later.
- Unfollow removes it from the list, never deletes files.

**Open question**
Folder for followed playlists: `~/Music/<playlist>/` (same as own) or
`~/Music/Followed/<playlist>/` to keep them apart? The second avoids name
clashes with own playlists.

**Done when** followed playlists survive a restart and "Download missing"
skips tracks already present (archive / `purl` tag).
