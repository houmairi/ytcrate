# 28. New app icon

**Why:** The icon should look like the app: a record sliding out of a jazz
sleeve. Picture: `design/icon.png`.

**What**
- `design/icon.svg` replaces `packaging/ytcrate.svg`. Up to 32 px the simpler
  `design/icon-small.svg` is used.
- `packaging/make_icons.py` makes `ytcrate.ico` (16, 24, 32, 48, 64, 128,
  256) and `ytcrate.icns` from them; the results are kept in the repository so
  that the build needs no extra tools.
- Windows: `ytcrate.exe` has the icon (`icon=` in `ytcrate.spec`; today it has
  PyInstaller's). macOS: the app bundle. Linux: AppImage and `.desktop` file.
- `QApplication.setWindowIcon`, so it shows from the git checkout too.

**Done when** the new icon shows in the Explorer, the Windows task bar and title
bar, and in the menu, task bar and window list on Linux (KDE and GNOME), sharp
at every size.
