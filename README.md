# ytcrate

A crate and library manager for DJs. It keeps your YouTube playlists, playlists
curated by others and your own set lists (crates) in one place, finds BPM and
key, tags genres and puts the crates into Mixxx and Rekordbox. It uses
[yt-dlp](https://github.com/yt-dlp/yt-dlp) to download; see [Legal](#legal)
for what you may download.

## Download

One file for Windows and Linux, with everything inside (Python, Qt,
ffmpeg); no installation of anything else. yt-dlp is not inside: at the first
start ytcrate offers to download it (see below). yt-dlp also needs
[Deno](https://deno.com) or [Node.js](https://nodejs.org) for YouTube; ytcrate
says so when neither is installed. There is no macOS file for now (GitHub had no
macOS build machine for it); on a Mac, start ytcrate from the git checkout (below).

The files come from the [releases](https://github.com/houmairi/ytcrate/releases)
(the newest is at the top; each lists the SHA-256 of its files in `SHA256SUMS`).

**ytcrate is not signed** (signing costs money every year), so Windows warns
before the first start. This is what to do once:

- **Windows 10/11**: `ytcrate-windows.zip` → right-click → "Extract all", then
  start `ytcrate.exe` in the extracted folder (keep the folder together).
  SmartScreen says "Windows protected your PC" (unknown publisher): click
  **More info** → **Run anyway**.
- **Linux (x86-64, glibc 2.39 or newer: Ubuntu 24.04, Fedora 40, Debian 13 …)**:
  make it executable and start it:

      chmod +x ytcrate-linux.AppImage
      ./ytcrate-linux.AppImage

  If it says something about FUSE, start it with
  `./ytcrate-linux.AppImage --appimage-extract-and-run` or install your
  distribution's `fuse` package.

The downloaded app updates itself (see "Updates" below). Your music folder,
crates and settings stay where they are. The
licences of everything inside are in its `licenses` folder (in the `_internal`
folder on Windows and Linux, `Contents/Resources` on macOS).

## From the git checkout

For development, and on Linux with the system's Python:

    ./ytcrate.sh            # uses ~/Music
    ./ytcrate.sh ~/other    # another music folder
    ./ytcrate.sh --sync-mixxx   # only write the crates into Mixxx (while it is closed)
    python3 -m ytcrate.update   # only update ytcrate
    python3 -m pytest       # tests

Needs PySide6, [mutagen](https://github.com/quodlibet/mutagen) (tags; GPL-2+, e.g.
`python3-mutagen` or `pip install mutagen`) and ffmpeg, and numpy for BPM and key
(`pip install -r requirements.txt`). On Windows and macOS: `python -m ytcrate`.
The app files are built by PyInstaller (`packaging/`, see
`.github/workflows/build.yml`, which runs the tests on all three systems first).
The app icon is `design/icon.svg` (`design/icon-small.svg` up to 32 px); after a
change, `python3 packaging/make_icons.py` draws the icon files kept in the repository.

## How it works

- **First start:** after the legal notice, one screen asks for the two things
  ytcrate needs, yt-dlp and your YouTube channel; "Start" opens the window once
  the channel is saved or skipped (yt-dlp can wait). It comes back as long as
  yt-dlp is missing or the channel was neither saved nor skipped, so closing
  ytcrate half-way leaves nothing half set up.
- **yt-dlp** is not part of ytcrate. If none is found at the first start,
  ytcrate offers to download it: the standalone binary for your system
  (`yt-dlp.exe`, `yt-dlp_macos`, `yt-dlp_linux`) from yt-dlp's official
  releases on [GitHub](https://github.com/yt-dlp/yt-dlp/releases), checked
  against the release's `SHA2-256SUMS`, into ytcrate's data folder
  (`~/.local/share/ytcrate/bin/` on Linux, `%LOCALAPPDATA%\ytcrate\bin` on
  Windows, `~/Library/Application Support/ytcrate/bin` on macOS). Nothing is downloaded before you
  click "Download yt-dlp" ("Details" says which file and where it goes); Options → "Set up yt-dlp…" does it again later. A yt-dlp you
  installed yourself ([how](https://github.com/yt-dlp/yt-dlp/wiki/Installation))
  is used when there is none from ytcrate or when yours is newer.
- **yt-dlp updates:** YouTube breaks old yt-dlp versions every few weeks, and
  ytcrate runs yt-dlp with `--no-update`. So ytcrate looks for a new release of
  its own copy at start when the last look is more than 3 days old, and right
  after a download fails the way an old yt-dlp fails ("Unable to extract",
  "nsig extraction failed", "Requested format is not available" …, at most once
  an hour); a new one is checked against `SHA2-256SUMS` like the first. A yt-dlp
  you installed yourself is yours to update: after such a failure the foot line
  says how (`yt-dlp -U`, pip, winget, brew).
- yt-dlp needs a **JavaScript runtime** for YouTube: [Deno](https://deno.com)
  or [Node.js](https://nodejs.org). ytcrate says so when neither is installed.
- **Covers:** playlists show their thumbnail, which ytcrate loads from
  YouTube's image servers (`i.ytimg.com`, over https, at most 2 MB each) in the
  background and keeps in its data folder (`covers/`, at most 50 MB, the oldest
  go first). Until a thumbnail is there, or without internet, a playlist shows
  one of ytcrate's own drawings; crates always do (an empty crate is plain
  cream).
- Everything runs on your computer: no server, no account, no telemetry. ytcrate
  only talks to YouTube (through yt-dlp, and for the playlist thumbnails), to
  GitHub for its own updates and, once you confirm, for yt-dlp.

- **The window:** tabs on top (Crates, My playlists, Followed, Genres; Ctrl+1
  to Ctrl+4), the search field (Ctrl+L) and Options. Above the tracks, the
  title block has the list's name, what is known about it ("12 tracks, 1 h 17
  min, 120 to 126 BPM") and the buttons that fit it ("Find BPM and key",
  "Download missing", "Follow", "← Playlists", Alt+←). The foot line has the
  messages, the Mixxx and Rekordbox state and "Updated: restart". ytcrate
  remembers the window's size, the tab and the open crate. Below 900 px height
  the title block is one line and the crate covers are smaller.
- **Sleeves:** My playlists, Followed and a genre's playlists show as a grid of
  sleeves (cover, title, channel, number of tracks), as many columns as fit. A
  click or Return opens one, the arrow keys move between them, right-click has
  its menu; "← Playlists" goes back to the grid where you left it. Track counts
  come in one by one ("…" while asked, "?" if YouTube does not say).

- **My playlists** are the playlists of your own YouTube channel. At the first
  start ytcrate asks for it once, on the first start screen: its `@handle` (e.g. `@Roktoru`), a link to the
  channel or to its playlists page. "Skip" uses ytcrate without one: then no
  channel is asked for its playlists at all, and "My playlists" says so, with a
  button to set one. Options → "My YouTube channel…" (or right-click the sleeves) changes it
  later and reloads the list; files already downloaded stay where they are.
- **Cookies**: Options → "Use cookies from" (none by default) lets yt-dlp sign
  in to YouTube with the cookies of Firefox, Chrome, Edge, Brave, Safari …, for
  private playlists or when YouTube asks to sign in. It applies to downloads,
  lists and "Find BPM and key". Chrome-based browsers on Windows may refuse
  (app-bound encryption); Firefox works there.
- **File format** (Options → "File format", for new downloads): see
  [File formats](#file-formats). M4A by default.
- **Playlist tracks** go to `~/Music/<playlist>/NNN - Title.m4a` and into
  `~/Music/archive.txt`: same layout and archive as the yt-dlp playlist command,
  so both can be mixed.
- **Genres** (tab): pick a genre from the buttons on top (or type one under
  "Other genre") for the playlists other channels curate, found by YouTube's
  "Type: Playlist" search filter; "Extra words" (e.g. `2026`, `melodic`) are
  added to the search. Their tracks go to `~/Music/Followed/<playlist>/` and
  not into the archive, which stays for your own playlists.
- **Followed playlists** (tab "Followed"): "Follow" on a genre playlist's
  sleeve (or in its title block, or right-click) or on a pasted playlist link;
  "Following" on a sleeve unfollows. They are kept in the app settings and download like genre
  playlists to `~/Music/Followed/<playlist>/`; "Download missing" fetches what
  the curator added since. Unfollow only takes it off the list, files stay.
- **Track index** `~/Music/ytcrate.sqlite`: every download with its title,
  channel, source playlist or search, genre, file, BPM and key. BPM and key
  come from Mixxx's library (`~/.mixxx/mixxxdb.sqlite`, opened read-only, safe
  while Mixxx runs) and show as columns. On Windows Mixxx keeps it in
  `%LOCALAPPDATA%\Mixxx\`, on macOS in
  `~/Library/Containers/org.mixxx.mixxx/Data/Library/Application Support/Mixxx/`
  (Flatpak: `~/.var/app/org.mixxx.Mixxx/.mixxx/`); ytcrate looks there.
- **BPM and key before downloading**: click "Find" in a track's BPM column, or
  select tracks (Ctrl+A for all), right-click, "Find BPM and key". ytcrate fetches the audio a download would get, analyses it
  and keeps only the result; about 2-3 s per track, one at a time, with pauses from
  5 waiting tracks on. It does what Mixxx does with its default settings
  (`ytcrate/analyse.py`, a port of Mixxx's GPL code): on 1060 tracks, 99% had the
  same BPM and key as in Mixxx (2026-12-18). Once Mixxx has analysed the file, its
  values are shown. Tracks over 20 minutes are left out.
- **The track panel**, right of the list, shows the selected track (the last one
  clicked if several are) as a record: its Camelot code, BPM and length on the
  label ("?" and "BPM ?" while they are not known). Under it: Download (if the
  file is not there yet), Find BPM and key, Similar tracks, Add to crate, Set
  genre and Write tags (for files), Open on YouTube; and "Mixes with this track":
  the tracks of the open list that fit it, in list order, the same ones the
  filter below keeps. A click on one selects it in the list. Below 1200 px window
  width the panel is folded; the button at the right edge opens it.
- **Mixes with this track** (right-click a track with BPM and key): only the
  tracks in the list that fit it stay; "Show all" or opening another list brings
  back the rest. A track fits when its key is the same, the relative major/minor
  or one step around the Camelot wheel (12 is next to 1), and its BPM is within
  ±6 % of the track's, of half or of double it. Tracks without BPM or key are not
  guessed: the bar above the list says how many were left out, and its "Find BPM
  and key" button analyses them (they show up if they fit). The Key column shows
  the Camelot code as a chip (`8A`, the key's name `Am` in its tooltip); the chips
  of the tracks that fit the selected one, and its own, are filled. Ctrl+A, "Download missing" and moving rows in
  a crate act on the tracks that show.
- **Similar tracks** (right-click a track): a "song radio" of about 25 tracks,
  merged from YouTube's automatic mix of the track (`RD<video id>`) and the mixes
  of two tracks by other artists from it, at most 4 per channel, without the
  track itself. Takes about 4 s. For a file already in `~/Music`, drop it on the
  window (from Mixxx or a file manager) or paste its path into the search field:
  the video id comes from its YouTube link tag. Downloads go to `~/Music/YouTube/`
  like search results.
- **Crates** (tab): your own set lists from any source, as a shelf of sleeves
  (more than fit scroll sideways with the wheel or the arrow keys, Enter opens
  one). "New crate" (Ctrl+N), then drag tracks onto its sleeve or right-click
  them, "Add to crate"; dropped on "New crate" or beside the sleeves: a new one.
  While tracks are dragged in another tab, the shelf slides in at the top. Tracks not downloaded yet can be added; "Download missing"
  fetches them into the folder of their source (playlist folder, `Followed/`,
  `YouTube/`). In a crate: drag rows or Ctrl+↑/↓ to reorder, Del removes.
  Rename (F2) and delete (Del) by right-click or on the shelf; deleting a crate keeps its files. Stored as
  `~/Music/Playlists/<crate>.m3u` with paths relative to it, so other players
  read them too; each track has a `#YTCRATE:{…}` comment with its video id and
  source, which is all a track not downloaded yet has (players skip it).
  Entries other tools put in the file are kept at the end.
- **How the set moves**, above a crate's tracks (from 2 tracks with BPM on):
  the crate in order on a dial, one dot per track with its Camelot code, higher
  is faster. Between two tracks in a row: a solid line if they mix, a dashed one
  if not (the mouse on it says why: "9B to 10A: keys do not fit", "tempo 11 %
  apart"), a dotted one if BPM or key of one is missing (that one is "?").
  A track at half or double the set's tempo stands where it is played. On the
  right: what to check. The red needle is the selected track, dark dots mix
  with it; a click on a dot (or ←/→ on the dial) selects a track. Longer sets
  scroll sideways. A click on the heading folds it (kept); below 760 px window
  height it starts folded.
- **Crates in Mixxx**: every crate shows up in Mixxx as a crate *and* a playlist
  named `ytcrate: <crate>` (Mixxx crates have no order, the playlist keeps it),
  with its downloaded tracks. ytcrate writes them into `~/.mixxx/mixxxdb.sqlite`
  only while Mixxx is closed (Mixxx keeps its library in memory): at start, a
  few seconds after a change and on quit; while Mixxx runs, the foot line says
  so and the crates go in as soon as Mixxx is closed. Before each change the
  database is backed up to `~/.mixxx/ytcrate-backups/` (the last 5, plus
  `mixxxdb-before-ytcrate.sqlite` from the first time, kept for good). Only
  crates and playlists named `ytcrate: …` are created, changed or deleted, never
  Mixxx's own; edit them in ytcrate (edits made in Mixxx are overwritten). Files
  Mixxx has not scanned yet are added to its library right away; Mixxx reads their
  tags when it loads them and adds BPM and key when it analyses them. Without
  the window: `./ytcrate.sh --sync-mixxx` (e.g. before starting Mixxx).
- **Crates in Rekordbox**: turn it on under Options → "DJ software" →
  "Rekordbox (XML file)". ytcrate then keeps `~/Music/ytcrate-rekordbox.xml` (in
  the music folder) up to date: a rekordbox XML file with the downloaded tracks
  of every crate (name, artist, genre, length, BPM, key, file) and a folder
  "ytcrate" with one playlist per crate, in the crate's order. Tracks not
  downloaded yet are left out. Rekordbox's own database is never touched. The
  file is rewritten at start, a few seconds after a change and on quit (a new
  file moved over the old one, so it is never half written), and Rekordbox
  reads it only when you refresh it, so this works while Rekordbox runs.
  Once in Rekordbox 6 or 7:
  1. Preferences → View → Layout: tick **rekordbox xml**.
  2. Preferences → Advanced → Database → rekordbox xml → **Imported Library**:
     choose `ytcrate-rekordbox.xml`.

  The crates are then in the sidebar under rekordbox xml → ytcrate. After a
  change in ytcrate, refresh rekordbox xml (the refresh icon next to it, or a
  right-click). From there, drag tracks or a playlist into the collection, or
  right-click a playlist → "Import Playlist". Rekordbox does not play Opus:
  pick M4A, MP3, AIFF or FLAC as the file format. *Not checked by hand in
  Rekordbox yet* (the file follows Rekordbox's documented XML format).
  "DJ software" → "Mixxx" (on by default) turns the Mixxx crates off: then
  nothing is written into Mixxx's database.
- **Other DJ programs** get the crates through the files above (*not checked
  by hand yet*; see `issues/15-more-dj-software.md`):
  - **Engine DJ**: turn on the Rekordbox XML file, then in Engine DJ's
    rekordbox library pick `ytcrate-rekordbox.xml` and right-click a playlist →
    "Import as Playlist". After a change, delete the imported playlists and
    import again. ytcrate never writes Engine DJ's database.
  - **VirtualDJ**: add `~/Music/Playlists` as a favourite folder; the crates'
    M3U files show up in it.
  - **djay Pro**: drag a crate's M3U file into Apple Music, then the playlist
    into djay.
  - **Serato** and **Traktor**: planned (`.crate` files, a playlist NML file).
- **Genre tag**: a track from a genre playlist (or a followed playlist found
  under a genre, or a crate entry from one) gets that genre in its genre tag
  when it is downloaded. Right-click files, "Set genre…" for several at
  once (pick or type one). yt-dlp itself puts the YouTube category ("Music",
  "Entertainment" …) there, which counts as no genre; a file with a real genre
  of its own is only overwritten after asking. The Genre column shows the tag.
  Mixxx does not read the tags of tracks it knows again on a rescan, so the
  genres also go into Mixxx's library with the crates (while it is closed),
  over an empty genre, a YouTube category or the genre ytcrate replaced, never
  over one set in Mixxx.
- **Artist, title, BPM and key in the files** (see "Tags in the files" below):
  every download gets artist and title, genre, and BPM and key, so any DJ program
  sees them on import. Each download is analysed from its file (a few seconds, one
  at a time) unless "Find BPM and key" or Mixxx already knows the values. For files
  already there: right-click, "Write BPM and key into files" (from Mixxx, the index,
  or a new analysis). Options → "Key notation in files": `Am` (default) or the
  Camelot code `8A`.
- **Search results** go to `~/Music/YouTube/` and not into the archive, so a
  later playlist run still fetches the track into its playlist folder.
- **Status** (last column): a record and "Ready", a ring that fills while it
  downloads ("62 %"), an empty ring "Waiting", an arrow "Download" and a crossed
  ring "Retry" (the reason in its tooltip); a click on "Download" or "Retry" does it.
- "Ready" is found through the YouTube link in the file's tags (`purl`, in M4A
  the comment, which yt-dlp's `--embed-metadata` writes; ytcrate adds a `purl` to
  every download, M4A too), so renamed or moved files are still recognised, in any format.
- YouTube refuses some downloads at random (HTTP 403). They are retried up to
  8 times. From 5 waiting tracks on there is a pause between downloads.
- **Updates of the downloaded app:** every push to `main` that passes the tests
  and builds on Windows and Linux becomes a
  [release](https://github.com/houmairi/ytcrate/releases) (version
  `YYYY.MM.DD.N`, e.g. `2026.12.22.1`, with the app files and `SHA256SUMS`).
  At start and every 6 hours the app asks GitHub for the latest release (no
  login). If it is newer, it downloads the file for its system, checks its
  SHA-256 and starts it once with `--self-test`; only if that works is it
  installed: on Linux the AppImage file is replaced; on Windows and macOS the new
  copy waits in ytcrate's data folder and takes the old one's place when ytcrate
  quits. Then ytcrate asks once whether to restart now (while downloads or
  BPM/key analyses run, once they are done); "Later" leaves "Updated: restart"
  at the bottom right, and otherwise the next start runs the new version. The version before is kept: Options → "Go back
  to the previous version" (automatic updates then leave out the version you
  went back from; "Check for updates now" installs it). Options: "Update
  automatically" (on by default) and "Check for updates now". Not updated: the
  Linux app when it is not started as the AppImage file, and a macOS app that
  macOS runs from a read-only place (start it from Applications). The version
  is in About ytcrate.
- **Updates of the git checkout:** ytcrate runs from this git checkout. At start and every 6 hours it
  fetches `main` from GitHub in the background and installs what is new (a
  fast-forward) and asks whether to restart now, like the downloaded app. Before installing, the new version is tried in
  a temporary folder; if it does not start here (e.g. a package is missing), the
  old one stays. Nothing is installed while the checkout is on another branch or
  has changed files or own commits; the foot line says so. Options: "Update
  automatically" (on by default) and "Check for updates now".

## File formats

YouTube streams lossy audio: AAC (about 128 kbps, 256 kbps with YouTube Music
Premium cookies) and Opus (about 130 kbps). No format can bring back what YouTube's
encoder removed: FLAC or AIFF from YouTube keep the decoded lossy audio exactly, at
5-10 times the size, and DJ software then shows it as lossless (1411 kbps). So
ytcrate keeps YouTube's AAC stream as it is by default, without re-encoding.

| Format | How | Plays in | Size |
|---|---|---|---|
| **M4A (AAC)**, default | YouTube's AAC stream as it is; a video without one is converted to AAC 256 kbps | Rekordbox, Serato, Traktor, Mixxx, Engine DJ, djay, CDJs/XDJs | ~1 MB/min |
| Opus (original) | YouTube's best stream as it is | Mixxx; not Rekordbox or CDJs | ~1 MB/min |
| MP3 320 | re-encoded: a second lossy step (small loss) | everything, also old players | ~2.4 MB/min |
| AIFF | decoded, uncompressed: no further loss, no quality gained; no cover | everything, also old CDJs | ~10 MB/min |
| FLAC | decoded, lossless (what ytcrate did before) | most software, CDJ-2000NXS2 and newer | ~5-6 MB/min |

The setting applies to new downloads. Files already there stay as they are and keep
working: a music folder can mix formats ("Ready", genres, crates, Mixxx, "Similar
tracks" and BPM/key work for each). Tags are read and written with mutagen; a tag
change goes into a copy that then replaces the file, so a file is never half written.

## Tags in the files

| Format | Artist, title, genre | BPM | Key |
|---|---|---|---|
| FLAC, Opus | `ARTIST`, `TITLE`, `GENRE` | `BPM` (123.97) | `INITIALKEY` |
| MP3, AIFF (ID3) | `TPE1`, `TIT2`, `TCON` | `TBPM` (123.97) | `TKEY` |
| M4A | `©ART`, `©nam`, `©gen` | `tmpo` (whole numbers: 124) | `----:com.apple.iTunes:initialkey` |

- **Artist and title**: YouTube's own artist and track when it has them (YouTube
  Music releases, "Artist - Topic" channels); else "Artist - Title" is split from the
  video title (also at `–` and `—`), without "(Official Video)", "[HD]", "(Lyrics)",
  "(Free Download)", "| Official Music Video" and the like; "(Extended Mix)",
  "(feat. …)" or remixes stay. Without a dash the channel is the artist ("Artist -
  Topic" and "…VEVO" shortened). The full video title and the link go into the
  comment (a `COMM` frame in ID3), the link also into `purl`.
- **Never overwritten**: artist, title, BPM and key are only written where the file
  has none, or where it still holds what ytcrate wrote there before. ytcrate notes
  what it wrote in a `YTCRATE` tag (TXXX in ID3, free-form in M4A), as JSON. A value
  Mixxx, Mixed In Key, Traktor or you put there differs from that note and stays.

What each DJ program does with them (as far as checked, 2026-12-22):

- **Mixxx 2.4/2.5**: reads all of them when it first adds a track, before it
  analyses it (checked in Mixxx's source: a BPM from the tag becomes a beat grid,
  a key from the tag is kept unless "Re-analyze key when settings change" is on).
  Its beat analysis may still move the grid. Tracks Mixxx knows already are not read
  again on a rescan: Library → Metadata → "Import From File Tags". Write the tags
  before dragging a track into Mixxx: a download is analysed in the seconds after it
  finished ("…" in the BPM column).
- **Rekordbox 6/7**: *not checked by hand yet.* Right-click → "Reload Tag" reads a
  file's tags again; Mixed In Key's guide uses it to bring in key and BPM, and forum
  answers say Rekordbox's own analysis sets the BPM and grid. Whether a new import
  shows BPM and key from the tags before analysis, and whether it reads a Camelot
  `8A` in `TKEY`, is open. Rekordbox does not play Opus.
- **Serato DJ**: reads `TBPM` and `TKEY` from MP3 (Mixed In Key's workflow); its
  analysis with "Set BPM" / "Set Key" on overwrites them. Not checked for FLAC and
  M4A. No Opus.
- **Traktor Pro**: reports say it reads them on import, but its import analysis
  replaces BPM and key unless those are deselected (or the track is locked). No Opus.

## Legal

This is not legal advice.

- **You are responsible** for having the right to download what you download
  with ytcrate: your own uploads, Creative Commons music, free downloads the
  artist offers, or tracks you have permission for. At the first start ytcrate
  asks you to confirm this ("I understand"); the About box (Options) says it too.
- **YouTube's terms** apply to what you do on YouTube, also through ytcrate and
  yt-dlp. They do not allow downloading unless YouTube shows a download button
  or the rights holder allows it.
- **Playing tracks in public** (clubs, bars, streams, events) needs the usual
  licences from the collecting society where you play (e.g. GEMA in Germany,
  AKM in Austria, SUISA in Switzerland, PRS in the UK).
- **No warranty**: ytcrate comes without any warranty and without liability of
  its authors, as the GPL says (sections 15 and 16).
- ytcrate contains no yt-dlp code. yt-dlp is a separate program under its own
  licences (Unlicense for yt-dlp itself), downloaded from its own project
  when you ask for it.

## Licence

ytcrate is free software under the GNU General Public License, version 3 or (at
your option) any later version: see [LICENSE](LICENSE). `ytcrate/analyse.py` is
a port of GPL v2-or-later code from Mixxx and qm-dsp.

The typeface [Jost](https://github.com/indestructible-type/Jost) in
`ytcrate/assets/fonts` is under the SIL Open Font License 1.1 (its `OFL.txt` is
next to the font files).
