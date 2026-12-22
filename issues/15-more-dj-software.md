# 15. More DJ software: Serato, Traktor, Engine DJ, VirtualDJ, djay

**Why:** ytcrate should sit next to any DJ program. With file tags (11) every
program already gets BPM, key and genre; this is about crates. Crates reach
Mixxx (database, 5) and Rekordbox (XML, 12); others only get the M3U files.

**Decided (2026-12-22, research only, nothing checked by hand yet).**
Rules for every way below: open formats before reverse-engineered databases;
a database is only written while its program is closed, after a backup, and
never touches the program's own crates (as for Mixxx).

| Program | Way | Risk | Effort | Follow-up |
|---|---|---|---|---|
| Serato DJ Pro | `.crate` files `ytcrate%%<crate>.crate` in `~/Music/_Serato_/Subcrates/`, only while Serato is closed | medium: reverse-engineered, Serato 4+ keeps crates in `master.sqlite` too | medium | yes, [16](16-serato-crates.md) |
| Traktor Pro | one playlist file `ytcrate-traktor.nml` (Traktor's own XML), imported by hand | low: `collection.nml` is never written | small | yes, [17](17-traktor-nml.md) |
| Engine DJ | its rekordbox import, pointed at `ytcrate-rekordbox.xml` (12) | none for ytcrate | how-to only | no; README |
| VirtualDJ | the M3U crates through a favourite folder; later also Serato crates (16) | none | how-to only | no; README |
| djay Pro | M3U only via Apple Music; "External Apps" reads Serato, Rekordbox, Traktor | none | none | no; check with 16 |

## Serato DJ Pro

- **Format:** a `.crate` file is a list of records: 4-byte ASCII tag, 4-byte
  big-endian length, data. `vrsn` (the version, UTF-16 BE text), `ovct`/`tvcn`
  (columns), then one `otrk` per track holding a `ptrk`: the track's path as
  UTF-16 BE text, relative to the root of the drive (no leading slash).
  Subcrates are files named `Parent%%Child.crate`, so a "ytcrate" parent with
  one child per crate is `ytcrate%%<crate>.crate`. Read and written by
  open-source tools: serato-tools (Python, 7.1.0 of 2026-12-03), triseratops
  (Rust, MPL-2.0, written to move Serato users to Mixxx), seratoparser (Go),
  and Mixxx itself reads Serato crates.
- **Where:** the `_Serato_` folder is per drive. The internal drive's one is
  `~/Music/_Serato_`. Every external drive Serato added music from has its own
  at its root, holding the crates of that drive's tracks; paths in a crate are
  relative to that drive. Smart crates (`.scrate`) only live on the internal
  drive. ytcrate's music folder is `~/Music`, so its crates go into
  `~/Music/_Serato_/Subcrates/`; a music folder on another drive would need
  `<drive>/_Serato_/Subcrates/`.
- **When Serato reads them:** at start. Serato keeps the library in memory and
  saves it over changes made while it runs (serato-tools: "Close Serato
  first"). Serato DJ Pro 4 moved the library into SQLite
  (`~/Library/Application Support/Serato/Library/master.sqlite`, Windows
  `%LOCALAPPDATA%\Serato\Library\`); on every quit it backs that up, zips the
  old crates into `_Serato_/Export Backups` and writes fresh `.crate` files,
  and on launch it reads `.crate` files copied into `Subcrates` while it was
  closed. That comes from one third-party guide (Crate Cleaner), not from
  Serato; a library tool that stopped writing `.crate` files for Serato 4 lost
  its users' crates in 2026. Serato DJ Pro 5.0 came out on 2026-10-20.
- **Decision:** write `ytcrate%%<crate>.crate` files only while Serato is
  closed, back up `Subcrates` first, never touch other crates or
  `master.sqlite`/`database V2`. First step of 16 is a check by hand with
  Serato 5 that a crate written this way shows up and survives a quit; if it
  doesn't, stop there (no write into `master.sqlite`).
- **Bonus:** VirtualDJ ("Serato" root in its browser), djay Pro ("External
  Apps") and Engine DJ (library import) read Serato crates too.
- **Not taken:** Serato's iTunes/Music library integration. Serato reads that
  XML only from its default place (a known issue on Windows), so ytcrate
  would have to overwrite the user's own library XML.

## Traktor Pro

- **Format:** NML is XML. `COLLECTION` holds one `ENTRY` per track with a
  `LOCATION` (`VOLUME`, `DIR` in `/:dir/:sub/:` form, `FILE`, `VOLUMEID`);
  `PLAYLISTS` holds `NODE TYPE="FOLDER"` and `NODE TYPE="PLAYLIST"` with
  `ENTRY`/`PRIMARYKEY TYPE="TRACK" KEY="<volume>/:dir/:…/:file"` in order.
  No official spec; read and written by traktor-nml (Ruby), traklister (R) and
  converters such as dj-data-converter. Wrong `VOLUME` values (drive letter in
  `DIR`) make tracks go missing, so paths need care on Windows.
- **collection.nml** (`Documents/Native Instruments/Traktor <version>/`):
  Traktor holds it in memory, rewrites the whole file on quit and keeps
  timestamped backups. Writing it while Traktor is closed would put the crates
  straight into Traktor, but means rewriting Traktor's whole collection
  (cues, grids, its own playlists) in a format without a spec, per Traktor
  version folder. Reports of corrupt or emptied collections are common.
  **Not taken** for now.
- **Playlist NML, imported by hand:** the manual's way: drag an `.nml` onto
  "Playlists" (or right-click → Import Playlist), and the playlists and their
  tracks are added to the collection. It is the format Traktor exports
  playlists in. M3U import works for some users and fails for others
  (encoding, paths), so NML is the safer file. After a change the user imports
  again (17 checks whether Traktor then replaces the playlist or adds a
  second one). **Taken:** follow-up 17.

## Engine DJ

- **Database:** `Engine Library/Database2/m.db` (SQLite, since Engine DJ 2.0;
  Engine Prime 1.x had `m.db`/`p.db` per library). Playlists are `Playlist`
  (title, `parentListId`, `nextListId` as a linked list) and `PlaylistEntity`
  (`listId`, `trackId`, `nextEntityId`, `databaseUuid`), tracks in `Track`;
  the `Information` table holds the schema version (3.x for Engine DJ 3/4).
  Engine DJ's own support page says the schema must not be changed or Engine
  DJ refuses the database, and suggests read-only access for tools.
  libdjinterop (Mixxx uses it for export) lists Engine DJ 1.0.3 to 4.3.3;
  Engine DJ is at 5.x now and a 5.0 export bug produced drives without
  playlists. Every version bump is a chance to break a user's library and their
  players' USB drives.
- **Decision:** no write into `m.db`. Engine DJ Desktop imports rekordbox XML,
  iTunes XML, Serato and Traktor libraries ("Update Library" per source;
  Denon: rekordbox XML import keeps playlists). ytcrate's
  `ytcrate-rekordbox.xml` (12) is the way in: in Engine DJ's rekordbox
  section, pick the file and "Import as Playlist". Re-importing after a change
  works but is meant as a migration (delete the old playlists first). How-to
  in the README; no follow-up issue.

## VirtualDJ

- **Lists:** since VirtualDJ 2024 playlists are XML lists (`.vdjfolder`) in
  `MyLists` (Windows `%APPDATA%\VirtualDJ\MyLists`, documented on the VirtualDJ
  wiki: `<song path=…>` with optional artist, title, bpm, key, `idx` for the
  order). M3U files are "legacy" playlists, shown when
  `browserShowLegacyM3UPlaylists` is on, or when the folder holding them is
  added as a favourite folder (M3U files dropped into `MyLists` were not read).
- **Third-party libraries:** VirtualDJ shows iTunes, Serato crates, Traktor
  playlists and Rekordbox in its browser (`seratoFolder`, `traktorFolder`
  options for other places). So the Serato crates (16) reach VirtualDJ too.
- **Decision:** the M3U crates already work: add `~/Music/Playlists` as a
  favourite folder. How-to in the README. Writing `.vdjfolder` files into
  VirtualDJ's own folder would add little over M3U plus Serato crates: not
  now.

## djay Pro (Algoriddim)

- No M3U or XML playlist import of its own; it reads the Apple Music/iTunes
  library (Windows: an exported iTunes XML) and folders. Since 5.4 "External
  Apps" reads Rekordbox, Serato and Traktor libraries (Serato only from
  `~/Music/_Serato_`).
- **Decision:** nothing of its own. Check with 16 whether djay shows the
  Serato crates; M3U via Apple Music (drag the `.m3u` in, then the playlist
  into djay) for the rest.

## Also looked at

- **iTunes/Music library XML** (read by Serato, Traktor, Engine DJ, VirtualDJ,
  djay): a single file for all of them, but most read it only from the
  default place, where the user's own Music library XML lives. Not taken.
- **OneLibrary** (AlphaTheta, for USB drives shared across brands): an export
  format for players, not for a desktop program's crates. Not taken.

## Sources

- Serato: [support: Subcrates folder](https://support.serato.com/hc/en-us/articles/204022904),
  [serato-tools](https://pypi.org/project/serato-tools/),
  [triseratops](https://docs.rs/triseratops),
  [crate format notes](https://pypi.org/project/pyserato/0.2.0/),
  [Serato 4 library and quit behaviour (Crate Cleaner)](https://cratecleaner.com/guides/serato-4-crates-missing-after-update/),
  [iTunes XML only from the default place](https://support.serato.com/hc/en-us/articles/360001114835-KNOWN-ISSUE-Serato-DJ-and-Serato-Studio-can-only-read-iTunes-library-from-the-default-location-on-Windows),
  [external drives (Serato forum)](https://serato.com/forum/discussion/1203057)
- Traktor: [manual: working with playlists](https://www.native-instruments.com/ni-tech-manuals/traktor-pro-manual/en/working-with-playlists),
  [restore the collection from a backup](https://support.native-instruments.com/support/solutions/articles/69000879494-how-to-restore-the-traktor-track-collection-from-a-backup),
  [traktor-nml](https://www.rubydoc.info/gems/traktor-nml/0.3.0),
  [M3U import reports](https://community.native-instruments.com/discussion/comment/37033),
  [VOLUME/DIR pitfall](https://community.native-instruments.com/discussion/comment/148068)
- Engine DJ: [support for third-party database tools](https://support.enginedj.com/en/support/solutions/articles/69000834165),
  [Mixxx wiki: Engine library format](https://github.com/mixxxdj/mixxx/wiki/Engine%20library%20format),
  [endjine](https://docs.rs/endjine), [libdjinterop](https://xsco.github.io/libdjinterop),
  [rekordbox 6 and Engine DJ](https://support.denondj.com/en/support/solutions/articles/69000793756-is-rekordbox-6-compatible-with-engine-dj-2-0-),
  [re-importing rekordbox playlists](https://community.enginedj.com/t/how-to-quickly-import-all-rekordbox-playlists-into-engine-dj/62755),
  [Engine DJ Desktop](https://enginedj.com/software/enginedj-desktop)
- VirtualDJ: [manual: playlists](https://www.virtualdj.com/manuals/virtualdj/interface/database/playlists/),
  [wiki: lists](https://virtualdj.com/wiki/Lists.html),
  [VirtualDJ 2024 library changes](https://virtualdj.com/forums/257949/General_Discussion/___IMPORTANT_CHANGES_IN_VIRTUALDJ_2024___.html),
  [M3U in VirtualDJ 2024](https://virtualdj.com/forums/257854/VirtualDJ_Technical_Support/Handling_m3u%27s_in_VDJ_2024.html)
- djay: [no M3U import](https://community.algoriddim.com/t/playlists-and-m3u-playlist-import/8600),
  [M3U via Apple Music](https://community.algoriddim.com/t/add-playlist-in-m3u-format-to-library/31151),
  [External Apps (5.4)](https://www.digitaldjtips.com/djay-pro-ddj-flx10-support/),
  [Windows manual: playlists](https://help.algoriddim.com/user-manual/djay-pro-windows/music-library/playlists)

**Done:** decided per program; follow-ups 16 (Serato, #35) and 17 (Traktor, #36).
