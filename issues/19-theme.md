# 19. Theme: colours, Jost and the look of buttons, fields and menus

**Why:** Everything else in the redesign (18) builds on one place for colours,
type and edges.

**What**
- `ytcrate/theme.py`: the colours, radii and sizes from 18 as constants, one
  style sheet made from them, and `apply(app)`: Qt's Fusion style, a palette
  with our colours (so nothing falls back to the system's light or dark
  theme), the font and the style sheet. `main()` calls it before the first
  window, the legal notice included.
- Jost as font files in `ytcrate/assets/fonts/` (400, 500, 600, 700, from
  [indestructible-type/Jost](https://github.com/indestructible-type/Jost), OFL
  with its licence file), loaded with `QFontDatabase`. If that fails, the
  system's sans-serif and no crash.
- Styled: buttons (main = honey, second = raised, outline), text fields, menus,
  tooltips, scroll bars, table header, check marks, dialogs, message boxes,
  progress bar, status bar.
- The colours `GREEN`, `RED`, `GREY` in `app.py` come from the theme.
- `packaging/ytcrate.spec` puts `assets` into the app, `packaging/licences.py`
  the font's licence; `--self-test` checks that the font loads.

**Done when** today's window, its menus and all dialogs show in the new
colours and in Jost on Windows and Linux with the system in light and in dark
mode; keyboard focus is visible on every control; text has a contrast of at
least 4.5:1 (a test works it out from the constants); the built app has the
font and its licence.
