# 18. Redesign: tortoiseshell and a 50s/60s jazz sleeve (overview)

**Why:** ytcrate works, but looks like plain Qt. It should attract DJs in
general, with vinyl as a subtle theme that does a job instead of decorating.

**The design** is in `design/`: a picture and a page to open in a browser for
each screen (`crate`, `genres`, `search`, `empty-crate`, `first-start`,
`icon`), the six drawn covers and the icon as SVG. The pages have the exact
sizes and colours. Track, channel and playlist names in them are invented.

**Decided**
- Colours:

  | Name | Colour | For |
  |---|---|---|
  | shell | `#211712` | window ground |
  | panel | `#2f211a` | panels, fields, buttons on the ground |
  | raised | `#473328` | selected row, active tab, second buttons |
  | ink / muted | `#f6ece2` / `#cdb5a3` | text / second text |
  | line / strong line | `#4a362b` / `#8d705d` | between rows / borders, header line |
  | honey | `#e0a557` | accent: main button, ready, fitting keys |
  | fog, cream, rust | `#a9cdd3`, `#f1e2c6`, `#b5532a` | title blocks, covers, dial |
  | dark | `#1f1510` | text on honey, fog and cream |
  | error | `#ffa793` | failed |
  | wax / groove | `#0f0a08` / `#46342a` | records |

- Typeface: Jost (400, 500, 600, 700) everywhere.
- Edges: panels 14 px, buttons and fields 6 px, covers 4 px, key chips 3 px.
- No sidebar: tabs on top, crates as a shelf of sleeves.
- The title block's colour says where you are: fog for crates and playlists,
  honey for genres, cream for searches and track radios.
- One dark look, whatever the system's theme is.
- Not wanted: several tracks as rings on one record, starbursts, boomerangs,
  handwriting (too much), a tonearm (not for now).

**In a smaller window** (the design is drawn at 1440 × 1100, the app opens at
1280 × 860 and goes down to 1000 × 650) the track list comes first and always
keeps at least 6 rows. Below 900 px height the title block is one line without
bars and the shelf's covers are 64 px; below 760 px "How the set moves" is
folded to its heading. Below 1200 px width the track panel is folded, a button
at the right edge opens it.

**Parts:** 19-28. Every push to `main` becomes a release that installed apps
update to, so each part must leave a complete, usable app: nothing that works
today may be missing in between.

**Done when** 19-28 are done, every screen looks like its picture in `design/`
next to it, everything the README describes still works, and the README has a
new screenshot.
