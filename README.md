<p align="center"><img src="design/icon.svg" width="112" alt="ytcrate icon"></p>

<h1 align="center">ytcrate</h1>

<p align="center"><b>Dig for music on YouTube and build DJ crates from it.</b><br>
ytcrate finds the BPM and key of every track, shows you what mixes with what,
and puts your crates into Mixxx and Rekordbox.</p>

<p align="center">
  <a href="https://github.com/houmairi/ytcrate/releases/latest/download/ytcrate-windows.zip"><b>Download for Windows</b></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/houmairi/ytcrate/releases/latest/download/ytcrate-linux.AppImage"><b>Download for Linux</b></a>
</p>

![ytcrate with a crate open: the tracks with BPM and key, the set on a dial, and the selected track as a record](docs/pictures/crate.png)

## What it does

- **All your music from YouTube in one place:** your own YouTube playlists,
  playlists other people put together, and a search.
- **Find playlists by genre:** pick Deep House, Techno, Amapiano and so on, and
  ytcrate shows playlists other channels have made for it. Follow the ones you
  like and get their new tracks.
- **BPM and key for every track**, even before you download it.
- **See what mixes:** click a track, and ytcrate lists the tracks that fit it
  in key and tempo.
- **Crates:** your own set lists, in the order you want to play them. "How the
  set moves" shows the tempo and key of the whole set at a glance, and where
  two tracks in a row don't fit.
- **Download with one click**, as M4A by default (also MP3, FLAC, AIFF), with
  artist, title, genre, BPM and key written into the files.
- **Your crates show up in your DJ software:** Mixxx and Rekordbox, and through
  them Engine DJ, VirtualDJ and djay.

![Click a track: the record shows its key and BPM, the needle moves on the dial and "Mixes with this track" lists what fits](docs/pictures/mixes.gif)

## Install

ytcrate is free. You download one file and start it. There is nothing else to
install.

**Windows 10 or 11**

1. Download [`ytcrate-windows.zip`](https://github.com/houmairi/ytcrate/releases/latest/download/ytcrate-windows.zip).
2. Right-click it → **Extract all**.
3. Open the extracted folder and start `ytcrate.exe`.
4. Windows says "Windows protected your PC", because ytcrate is not signed
   (signing costs money every year). Click **More info** → **Run anyway**.
   You only have to do this once.

**Linux**

1. Download [`ytcrate-linux.AppImage`](https://github.com/houmairi/ytcrate/releases/latest/download/ytcrate-linux.AppImage).
2. Right-click it → Properties → allow it to run as a program (or
   `chmod +x ytcrate-linux.AppImage` in a terminal).
3. Double-click it.

It runs on Ubuntu 24.04, Fedora 40, Debian 13 and newer.

ytcrate updates itself. When a new version is installed, it asks whether to
restart.

## The first start

One screen asks for two things:

1. **yt-dlp**, the program ytcrate downloads with. Click **Download yt-dlp**.
2. **Your YouTube channel** (for example `@yourname`), so ytcrate can show your
   playlists. If you don't have one, click **Skip**.

Then click **Start**.

If ytcrate says it needs Deno or Node.js, install [Deno](https://deno.com):
YouTube needs it.

## How to use it

![The Genres tab: Deep House playlists from other channels, each with Follow](docs/pictures/genres.png)

- **Find music:** open the **Genres** tab and pick a genre, open one of
  **My playlists**, or type in the search field at the top. You can also paste a
  YouTube link there.
- **Make a crate:** click **New crate**, then drag tracks onto it. Drag the
  rows to put them in order.
- **Find BPM and key:** click **Find BPM and key** above the list. Downloaded
  tracks get them by themselves.
- **Download:** **Download missing** fetches every track of the list you have
  open. Your music goes into your Music folder.
- **What fits:** click a track. The record on the right shows its key and BPM,
  and **Mixes with this track** lists the tracks that fit it.

## Your crates in your DJ software

- **Mixxx:** nothing to do. ytcrate puts your crates into Mixxx while Mixxx is
  closed; the next time you open it, they are there as `ytcrate: <name>`.
- **Rekordbox:** turn it on under **Options → DJ software → Rekordbox (XML file)**, then
  set it up once in Rekordbox as **Options → DJ software → How to see the
  crates in Rekordbox…** describes.
- **Engine DJ, VirtualDJ and djay:** see [ytcrate in detail](docs/details.md#how-it-works).
- **Serato and Traktor** are planned.

## More

- [ytcrate in detail](docs/details.md): file formats, tags, how each DJ program
  handles them, updates, and running ytcrate from the source code.
- Problems or ideas: [open an issue](https://github.com/houmairi/ytcrate/issues).

<sub>ytcrate is free software under the [GPL 3.0](LICENSE). Only download what
you have the right to; see [Legal](docs/details.md#legal).</sub>
