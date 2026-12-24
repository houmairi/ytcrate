# 20. Track list: lines, records for the status, key chips

**Why:** The list is where DJs spend their time. Actions that hide in the
right-click menu should be visible in it. Picture: `design/crate.png`.

**What**
- Rows 37 px high with a line between them, no alternating colours; the
  selected row in "raised".
- Columns: number (position in the crate or playlist), title (semi-bold),
  channel, length, BPM, key, genre, status (now last). Numbers right-aligned.
- **Status** as a small sign and a word: a honey record "Ready", a ring that
  fills with "62 %", an empty ring "Waiting", an arrow "Download", a crossed
  ring "Retry" in the error colour (reason in the tooltip), muted
  "Unavailable". A click on "Download" or "Retry" does that. Sign and word sit
  on the same middle line (in the design page the sign is 2 px too high).
- **Key** as a chip with the Camelot code (`8A`); the key's name (`Am`) in the
  tooltip. Chips of tracks that fit the selected track (`mix.fits`), and its
  own, are filled honey, the others outlined.
- **BPM**: "Find" where it is missing and can be found (`without_bpm`), "…"
  while it is analysed.
- Painted by item delegates, not by one widget per cell: a list of 1000 tracks
  scrolls smoothly.
- Stays as it is: the right-click menu, double-click, Return, Del, Ctrl+↑/↓,
  Ctrl+A, dragging rows out as files, onto crates and to reorder, the bar of
  the "Mixes with this track" filter.

**Done when** the list looks like `design/crate.png`; every status is told
apart without colour; the clicks above work and do not start a drag; the
existing table tests pass (adapted to the new column order) and new ones cover
the clicks and which chips are filled.
