# 15. More DJ software: Serato, Traktor, Engine DJ, VirtualDJ (later)

**Why:** ytcrate should sit next to any DJ program. With file tags (11) every
program already gets BPM, key and genre; this is about crates.

**Options per program** (each one a "DJ software" setting from issue 12)
- **Serato:** crates are binary `.crate` files in `_Serato_/Subcrates/` (in
  the music folder's drive or the home folder). The format is known from
  open-source tools. Serato reads them at start.
- **Traktor:** `collection.nml` (XML). Like Mixxx: write only while Traktor
  is closed, back it up first. Or a playlist `.nml` to import by hand.
- **Engine DJ:** an SQLite library (`Engine Library/Database2/m.db`). Like
  Mixxx: only while Engine DJ is closed, with a backup.
- **VirtualDJ, djay and others:** M3U crates (already there) or folders.

**Done when** decided per program which way to go; one issue per program then.
