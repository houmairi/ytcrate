# 24. Track panel: the record with BPM and key, and what mixes with it

**Why:** The vinyl shows the data that matters for the next track, and what fits
it is one glance away instead of behind a right-click. Picture:
`design/crate.png`, on the right.

**What**
- A panel right of the track list for the selected track (the last one clicked
  if several are selected).
- **The record:** black with grooves; on its label, half honey, half cream, the
  Camelot code large, "122 BPM" and the length. "?" and "BPM ?" if not known.
  One record is one track. It does not turn.
- Title, channel and genre; buttons Similar tracks, Add to crate (menu of the
  crates and "New crate…"), Set genre, Write tags (= "Write BPM and key into
  file"), Open on YouTube. Only what is possible for the track, as in the
  right-click menu; Download in honey if it is not there yet.
- **Mixes with this track:** the tracks of the open list that fit (`mix.fits`),
  in list order, with BPM and code. A click selects the track in the list.
  Under it, "1 track without BPM or key left out" if there are any.
- Without BPM or key: "Find BPM and key" and a line that says why.
- Nothing selected: a record with a blank label and "Select a track".
- The filter from the right-click menu stays.

**Done when** the panel follows the selection by mouse and keyboard, and updates
when BPM and key are found or a download ends; it shows the same tracks as the
filter does; its text is readable for screen readers (the record has a
description with key, BPM and length).
