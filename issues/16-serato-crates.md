# 16. Crates in Serato DJ Pro (.crate files)

**Why:** Serato is one of the most used DJ programs, and its crate files are
also read by VirtualDJ, djay Pro and Engine DJ. Decided in 15.

**What**
- **First, by hand** (Serato DJ Pro 5, macOS or Windows): with Serato closed,
  put a `ytcrate%%Test.crate` (made with serato-tools) into
  `~/Music/_Serato_/Subcrates/`, start Serato, check the crate shows up under
  a "ytcrate" parent with its tracks in order, quit, start again: still there,
  unchanged? If Serato 5 ignores or drops it, stop and note it in 15 (never
  write `master.sqlite`).
- A "DJ software" setting "Serato (crates)", off by default, next to Mixxx and
  Rekordbox (12).
- `ytcrate/serato.py` writes one `ytcrate%%<crate>.crate` per crate into
  `<music drive's _Serato_>/Subcrates/` (`~/Music/_Serato_` for the home
  folder), with the downloaded tracks in crate order; paths relative to the
  drive root, UTF-16 BE, as Serato writes them. Not downloaded tracks are left
  out. A deleted or renamed crate removes its old `ytcrate%%…` file.
- Only while Serato is closed (same check and status bar text as Mixxx);
  at start, a few seconds after a change and on quit, as for Mixxx. Before the
  first change of a session, `Subcrates` is zipped into
  `_Serato_/ytcrate-backups/` (the last 5, plus the first one kept for good).
- Never touches other crates, smart crates, `database V2` or `master.sqlite`.
- Files are only rewritten when their bytes change, through a temp file.
- README: how-to, and whether VirtualDJ and djay show the crates.

**Done when** in Serato DJ Pro (checked by hand at least once) the ytcrate
crates show up under "ytcrate" with the right tracks in order, survive a
Serato quit and restart, change after a ytcrate change and a Serato restart,
and nothing but `ytcrate%%…` files and the backups is written; tests cover
the file format (round trip against serato-tools' reader or a known file),
paths on Windows and macOS, and the closed-only rule.
