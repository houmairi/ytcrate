"""Covers of crates and playlists (covers.py), drawn offscreen."""
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor, QImage, QTransform
from PySide6.QtWidgets import QApplication

from ytcrate import covers, crates, theme, thumbs, yt
from ytcrate.covers import DRAWINGS, TURNED


@pytest.fixture(scope="module", autouse=True)
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def settings(tmp_path):
    return QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)


def crate(name, tracks=1):
    return crates.Crate(Path(f"/music/Playlists/{name}.m3u"), [yt.Track(f"{n:011d}", "t") for n in range(tracks)])


def colour(image: QImage, x, y) -> str:
    return image.pixelColor(x, y).name()


def close(a: str, b: str, tolerance=8) -> bool:
    ca, cb = QColor(a), QColor(b)
    return all(abs(x - y) <= tolerance for x, y in zip(ca.getRgb()[:3], cb.getRgb()[:3]))


def test_six_drawings_each_also_turned():
    assert len(DRAWINGS) == 12 and len(set(DRAWINGS)) == 12
    assert covers.FOLDER == Path(covers.__file__).parent / "assets" / "covers"
    assert sorted(f.stem for f in covers.FOLDER.glob("*.svg")) == DRAWINGS[:6]
    assert DRAWINGS[6:] == [d + TURNED for d in DRAWINGS[:6]]


def test_a_new_crate_gets_the_drawing_used_least():
    assert covers.least_used([]) == DRAWINGS[0]
    assert covers.least_used(DRAWINGS[:3]) == DRAWINGS[3]
    assert covers.least_used([d for d in DRAWINGS if d != DRAWINGS[7]]) == DRAWINGS[7]
    assert covers.least_used(DRAWINGS + DRAWINGS[:5]) == DRAWINGS[5]  # all once: the first used once
    assert covers.least_used(["gone-drawing"]) == DRAWINGS[0]


def test_a_playlists_drawing_is_chosen_by_its_id():
    ids = [f"PL{n:04d}" for n in range(60)]
    chosen = [covers.drawing_for(i) for i in ids]
    assert chosen == [covers.drawing_for(i) for i in ids]  # always the same one
    assert set(chosen) <= set(DRAWINGS) and len(set(chosen)) >= 8  # and spread over them


def test_crop_square_from_the_middle(qt):
    image = QImage(160, 90, QImage.Format.Format_RGB32)
    image.fill(QColor(theme.FOG))
    for x in range(35, 125):
        for y in range(90):
            image.setPixelColor(x, y, QColor(theme.HONEY))
    square = covers.crop_square(image)
    assert (square.width(), square.height()) == (90, 90)
    assert {colour(square, x, y) for x in (0, 45, 89) for y in (0, 89)} == {theme.HONEY}
    tall = covers.crop_square(image.transformed(QTransform().rotate(90)))
    assert (tall.width(), tall.height()) == (90, 90) and colour(tall, 45, 0) == theme.HONEY


def test_crate_drawings_stay_move_with_a_rename_and_go_on_delete(settings):
    first = covers.Covers(settings, Path("/nowhere"))
    names = [f"Crate {n}" for n in range(13)]
    first.keep_crates(names[:12])
    drawings = first.crate_drawings()
    assert sorted(drawings.values()) == sorted(DRAWINGS)  # twelve crates: each drawing once
    assert drawings["Crate 0"] == DRAWINGS[0] and drawings["Crate 11"] == DRAWINGS[3]  # by name order
    assert first.crate_drawing(names[12]) == DRAWINGS[0]  # all used once: the first again

    again = covers.Covers(settings, Path("/nowhere"))  # after a restart
    assert again.crate_drawings() == first.crate_drawings()
    again.rename_crate("Crate 5", "Friday")
    assert again.crate_drawing("Friday") == drawings["Crate 5"] and "Crate 5" not in again.crate_drawings()
    again.forget_crate("Friday")
    assert "Friday" not in again.crate_drawings()
    assert again.crate_drawing("New") == drawings["Crate 5"]  # the free one
    again.keep_crates(["New", "Crate 1"])  # the others were deleted outside ytcrate
    assert again.crate_drawings() == {"New": drawings["Crate 5"], "Crate 1": drawings["Crate 1"]}
    settings.setValue(covers.SETTING, "not json")
    assert again.crate_drawings() == {}


def test_covers_are_sharp_on_high_dpi_screens(settings, tmp_path):
    made = covers.Covers(settings, tmp_path)
    for ratio in (1.0, 1.5, 2.0):
        pixmap = made.cover(crate("A"), 112, ratio)
        assert (pixmap.width(), pixmap.height()) == (round(112 * ratio),) * 2
        assert pixmap.devicePixelRatio() == ratio
        assert pixmap.deviceIndependentSize().width() == pytest.approx(112)
    assert made.cover(crate("A"), 112, 2.0) is made.cover(crate("A"), 112, 2.0)  # drawn once
    icon = made.icon(crate("A"), 24)
    assert {s.width() for s in icon.availableSizes()} >= {24, 48}


def test_an_empty_crate_is_a_plain_cream_sleeve(settings, tmp_path):
    made = covers.Covers(settings, tmp_path)
    image = made.cover(crate("Empty", tracks=0), 64, 1.0).toImage()
    assert {colour(image, x, y) for x in (8, 32, 56) for y in (8, 32, 56)} == {theme.CREAM}
    assert image.pixelColor(0, 0).alpha() < 255  # rounded corners
    assert made.crate_drawing("Empty") in DRAWINGS  # its drawing is kept for when it fills


def test_turned_drawings_are_the_same_upside_down(qt):
    for drawing in DRAWINGS[:6]:
        upright = covers.drawing_image(drawing, 50)
        turned = covers.drawing_image(drawing + TURNED, 50)
        assert upright != turned
        for x, y in ((5, 5), (25, 10), (40, 30), (12, 44)):
            assert close(colour(upright, x, y), colour(turned, 49 - x, 49 - y), 40), (drawing, x, y)
    assert {colour(covers.drawing_image("unknown", 10), 5, 5)} == {theme.CREAM}


def test_a_playlist_shows_its_thumbnail_once_loaded(settings, tmp_path, qt):
    from test_app import thumb_picture

    made = covers.Covers(settings, tmp_path)
    playlist = yt.Playlist("Mix", "https://www.youtube.com/playlist?list=PLabc",
                           thumbnail="https://i.ytimg.com/vi/x/hq720.jpg")
    other = yt.Playlist("Other", "https://www.youtube.com/playlist?list=PLother")
    drawing = covers.drawing_image(covers.drawing_for("PLabc"), 64)
    before = made.cover(playlist, 64, 1.0).toImage()
    assert colour(before, 32, 32) == colour(drawing, 32, 32)  # until it is there: its drawing
    assert made.wanted([playlist, other, playlist, None]) == [playlist.thumbnail]

    thumb_picture(qt, tmp_path / "t.png")  # honey square in the middle of fog
    (tmp_path / "t.png").rename(tmp_path / thumbs.file_name(playlist.thumbnail))
    assert made.wanted([playlist]) == []
    after = made.cover(playlist, 64, 2.0).toImage()
    assert {colour(after, x, y) for x in (4, 64, 123) for y in (10, 64, 118)} == {theme.HONEY}


def test_a_broken_or_failed_thumbnail_leaves_the_drawing(settings, tmp_path):
    made = covers.Covers(settings, tmp_path)
    playlist = yt.Playlist("Mix", "https://www.youtube.com/playlist?list=PLbad",
                           thumbnail="https://i.ytimg.com/vi/bad/a.jpg")
    (tmp_path / thumbs.file_name(playlist.thumbnail)).write_bytes(b"\xff\xd8\xffbroken")
    image = made.cover(playlist, 32, 1.0).toImage()
    assert colour(image, 16, 16) == colour(covers.drawing_image(covers.drawing_for("PLbad"), 32), 16, 16)
    assert playlist.thumbnail in made.failed and made.thumbnail_file(playlist) is None
    lost = yt.Playlist("Lost", "https://www.youtube.com/playlist?list=PLlost", thumbnail="https://i.ytimg.com/l.jpg")
    made.failed.add(lost.thumbnail)
    assert made.wanted([lost]) == []
    evil = yt.Playlist("Evil", "u", thumbnail="https://evil.example/a.jpg")
    assert made.wanted([evil]) == []


def test_every_drawing_loads():
    assert covers.drawn() == len(DRAWINGS) == 12
