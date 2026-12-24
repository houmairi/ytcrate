"""Draws the pictures in docs/pictures for the README from the real app, with invented tracks.

    QT_QPA_PLATFORM=offscreen python3 docs/make_pictures.py

Everything happens in a temporary folder: no YouTube, no yt-dlp, your music folder and
settings are not touched. Run it again after a change to the look of the window."""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from PIL import Image  # noqa: E402
from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from test_library import flac  # noqa: E402
from ytcrate import app as app_module  # noqa: E402
from ytcrate import covers, theme, yt  # noqa: E402

OUT = Path(__file__).resolve().parent / "pictures"
SIZE = (1440, 1100)

# Invented names, as in design/crate.png. (title, channel, length, BPM and key, genre, status)
FRIDAY = [
    ("Low Tide Arithmetic", "Maren Volk", "6:42", (120, "Am"), "Deep house", "ready"),
    ("Paper Lanterns", "Osei & Finch", "5:58", (121, "C"), "Deep house", "ready"),
    ("Corner Shop Dub", "Tobi Larkin", "7:11", (121, "Dm"), "Dub house", "ready"),
    ("Second Balcony", "Ines Moreau", "6:20", (122, "Am"), "House", "62 %"),
    ("Glasshouse", "Kito Brandt", "5:34", (122, "Em"), "House", "ready"),
    ("Slow Ferry", "Nadia Roth", "6:55", (123, "G"), "House", "waiting"),
    ("Ninety Steps", "Hollis Grey", "7:26", (123, "Bm"), "Melodic house", "ready"),
    ("Warm Circuit", "Pavel Lindqvist", "6:08", (124, "Em"), "Melodic house", ""),
    ("Night Kiosk", "Ada Winslow", "5:49", (124, "D"), "House", "failed"),
    ("Harbour Lights", "Remi Castell", "6:37", (125, "F#m"), "Melodic house", "ready"),
    ("Loose Change", "June Okafor", "6:14", None, "House", ""),
    ("Copper Wire", "Luca Sandoval", "6:06", (126, "Bm"), "Tech house", "ready"),
]
SHELF = [("Peak hour", 28), ("Closing", 17), ("Rooftop", 22), ("Terrace", 31), ("New arrivals", 9)]
DEEP_HOUSE = [
    ("Deep and slow", "Harbour Radio", 112), ("After the rain", "Nadia Roth", 64),
    ("Basement tapes", "Room 12", 87), ("Lisbon after dark", "Casa Norte", 86),
    ("Soft focus", "Ada Winslow", 45), ("Warm hands", "Low Ceiling", 138),
    ("Sunrise terrace", "Kito Brandt", 73), ("Dust and strings", "Second Floor", 59),
    ("Late trains", "Tobi Larkin", 101), ("Quiet floor", "Studio Ines", 92),
]


def seconds(length: str) -> int:
    minutes, secs = length.split(":")
    return int(minutes) * 60 + int(secs)


def settle(qt, times=30):
    for _ in range(times):
        qt.processEvents()


def make_window(qt, folder: Path):
    music = folder / "music"
    tracks = []
    for n, (title, channel, length, _, genre, status) in enumerate(FRIDAY, 1):
        vid = f"friday{n:05d}"
        tracks.append(yt.Track(vid, title, channel, duration=seconds(length), playlist="Friday", index=n,
                               genre=genre))
        if status == "ready":  # a downloaded file, found by the YouTube link in its tags
            file = music / "Friday" / f"{n:03d} - {title}.flac"
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(flac([f"TITLE={title}", f"ARTIST={channel}", f"GENRE={genre}",
                                   f"purl=https://www.youtube.com/watch?v={vid}"]))
    music.mkdir(exist_ok=True)
    app_module.data_folder = folder / "data"
    settings = QSettings(str(folder / "settings.ini"), QSettings.Format.IniFormat)
    settings.setValue("legal_ok", True)
    window = app_module.Window(music, settings, folder / "mixxxdb.sqlite")
    window.ask_restart = lambda message: False
    for track, row in zip(tracks, FRIDAY):
        if row[3]:
            window.index.set_analysed(track.id, *row[3])
    for name, count in SHELF:
        window.new_crate(name, tracks=[yt.Track(f"{name[:4]}{i:07d}", f"{name} {i}", "Someone", playlist="x", index=i)
                                       for i in range(count)])
    window.new_crate("Friday warm-up", tracks=tracks, open_it=True)
    for track, row in zip(tracks, FRIDAY):
        status = row[5]
        if status == "failed":
            window.state[track.id] = ("failed", "YouTube refused the download (403)")
        elif status not in ("ready", ""):
            window.state[track.id] = (status, "")
    window.statusBar().showMessage("Downloading 1, waiting 1")
    window.resize(*SIZE)
    window.show()
    window.setFocus()  # no field or list with the focus frame in the pictures
    settle(qt)
    return window, tracks


def grab(qt, window, name) -> Image.Image:
    window.refresh()
    settle(qt)
    path = OUT / name
    window.grab().save(str(path))
    with Image.open(path) as image:
        return image.copy()  # read now: the next frame goes into the same file


def genres(qt, window):
    window.genre_buttons["Deep House"].setChecked(True)
    window._set_tab("genres")
    window.genre_chosen = "Deep House"
    window.genre_heading = "Deep House"
    window.genre_note = ""
    playlists = [yt.Playlist(title, f"https://www.youtube.com/playlist?list={pid}", channel, count,
                             followed=True, genre="Deep House")
                 for pid, (title, channel, count) in zip(varied_ids(len(DEEP_HOUSE)), DEEP_HOUSE)]
    for playlist in playlists:
        window.counts[playlist.id] = playlist.count
    window.follow(playlists[3])
    window._show_page(window.genre_page)
    window.show_playlists(playlists)
    window.statusBar().showMessage("1,204 tracks from YouTube in your music folder")
    settle(qt)


def varied_ids(n) -> list[str]:
    """Playlist ids whose drawn covers differ from the ones before them (a cover follows the id)."""
    ids, stems = [], []
    for number in range(n):
        tries = (f"PLdeep{number:02d}{extra:03d}" for extra in range(1000))
        pid = next(p for p in tries if covers.drawing_for(p).removesuffix(covers.TURNED) not in stems[-4:])
        ids.append(pid)
        stems.append(covers.drawing_for(pid).removesuffix(covers.TURNED))
    return ids


def gif(frames: list[Image.Image], name: str, width=1100, ms=1600):
    small = [f.convert("RGB").resize((width, round(f.height * width / f.width)), Image.LANCZOS) for f in frames]
    palette = small[0].quantize(colors=256, method=Image.Quantize.MEDIANCUT)
    frames = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in small]
    frames[0].save(OUT / name, save_all=True, append_images=frames[1:], duration=ms, loop=0, optimize=True)


def main():
    qt = QApplication.instance() or QApplication(sys.argv[:1])
    theme.apply(qt)
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ytcrate-pictures-") as folder:
        window, tracks = make_window(qt, Path(folder))
        window.select_track_row(4)  # Glasshouse, as in the design
        grab(qt, window, "crate.png")

        frames = []  # a click on one track after the other: the record, the needle, what mixes
        for row in (0, 4, 6, 9, 11):
            window.select_track_row(row)
            frames.append(grab(qt, window, "frame.png"))
        (OUT / "frame.png").unlink()
        gif(frames, "mixes.gif")

        genres(qt, window)
        grab(qt, window, "genres.png")
        window.close()
    for png in OUT.glob("*.png"):  # smaller files, same pixels
        Image.open(png).save(png, optimize=True)


if __name__ == "__main__":
    main()
