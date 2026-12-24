# 26. Search results and empty crates

**Why:** The two places a new user reaches first. Pictures: `design/search.png`,
`design/empty-crate.png`.

**What**
- **Search:** title block in cream with the words searched and "10 tracks found
  on YouTube"; rows 48 px high with title, channel, length, status and an "Add
  to crate" button (menu of the crates and "New crate…"). The search field
  keeps the words and a honey border while its results show. No tab is active.
  BPM and key are not columns here, the panel (24) shows them.
- Track radios ("Similar tracks") look the same: "Similar to <title>".
- While searching, nothing found and errors: said in the list area, with "Try
  again" for errors.
- **Empty crate:** plain cream sleeve on the shelf; in the content area a dashed
  frame, a record with a white label (as on unreleased pressings), "Drop tracks
  here", "Browse genres" and "Open my playlists". The whole area takes dropped
  tracks. Without a channel the second button is "Set your YouTube channel".
- No crates at all: the same area with "Your first crate" and "New crate".

**Done when** both screens look like their pictures; a track can go from a
search into a new crate without a right-click; dropping onto the empty area
adds the tracks in order.
