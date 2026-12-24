# 25. How the set moves: tempo and key of a crate on a radio dial

**Why:** A crate is a set. The dial shows how the tempo moves and where two
tracks in a row do not fit, before the gig instead of during it. Picture:
`design/crate.png`, the cream strip.

**What**
- In crates only (playlists of others have no set order), between title block
  and track list; from 2 tracks with BPM on.
- One dot per track in crate order with its Camelot code, higher = faster.
  BPM lines with numbers on the left, the scale fits the crate's range (steps
  of 1, 2, 5 or 10). Tick marks at the top and bottom edge as on a radio.
- Between neighbours: a solid line if they mix (`mix.fits`), a dashed rust line
  if not, a dotted brown one if BPM or key of one is missing. Such a track is
  "?" at the height between its neighbours.
- The red needle stands at the selected track; its dot is rust, those that mix
  with it are dark, the others sand.
- Heading "How the set moves" and on the right what to look at: "4 changes to
  check, 1 track without BPM and key"; "Everything mixes" if so.
- A click on a dot selects the track. Hovering a dashed line says why ("9B to
  10A: keys do not fit", "tempo 11 % apart").
- Dots are at least 44 px apart; longer sets scroll sideways, the needle stays
  in view. Reordering, adding, removing and new BPM or key update it at once.
- The strip is centred (in the design page it has more room on the right).
- A click on the heading folds it; that is remembered.
- The numbers behind it (positions, scale, lines, reasons) without Qt in
  `ytcrate/setline.py`.

**Done when** the dial matches the picture for a crate of 12, is usable with 2
and with 100 tracks, and follows a drag in the list; tests cover the scale,
the three kinds of lines, tracks without data and half or double tempo.
