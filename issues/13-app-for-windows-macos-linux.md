# 13. One app for Windows, macOS and Linux

**Why:** Today ytcrate runs from a git checkout with the system Python,
PySide6, numpy, yt-dlp and ffmpeg installed by hand, and in practice only on
Linux. A DJ on Windows or macOS should download one file and start it.

**What**
- **Builds** with PyInstaller (or Nuitka / Briefcase if that works better
  with PySide6) on GitHub Actions, for every push to `main` once the tests pass
  on all three systems:
  - Windows: `ytcrate-windows.zip` (or an installer)
  - macOS: `ytcrate-macos.dmg` (Apple Silicon and Intel)
  - Linux: `ytcrate-linux.AppImage`
- **Inside:** Python, PySide6, numpy, ffmpeg (+ licences, see issue 9).
  **Not** yt-dlp (issue 9). yt-dlp needs a JavaScript runtime for YouTube
  (deno or node): check what it needs then and tell the user at first start.
- **Not Linux-only any more:**
  - `ytcrate.sh` / `/usr/bin/python3`; `python -m ytcrate.analyse` as a
    sub-process: a frozen app needs `ytcrate --analyse …` instead.
  - Mixxx: database path per system (Windows `%LOCALAPPDATA%\Mixxx\`, macOS:
    find out) and "is Mixxx running" (uses `/proc` / `pgrep`; Windows needs
    another way).
  - `~/.local/bin/yt-dlp` fallback; yt-dlp and ffmpeg paths on Windows.
  - Music folder default `~/Music` (fine on all three).
- **Signing (decision):** without it, Windows shows "unknown publisher"
  (SmartScreen) and macOS blocks the app until it is allowed in System
  Settings. Signing costs money every year (Apple Developer ID $99,
  a Windows code signing certificate or Azure Trusted Signing). Start
  unsigned, with instructions in the README?
- Running from the git checkout stays possible for development.

**Done when** someone without Python downloads one file from the GitHub
releases on Windows 11, macOS and Linux, starts it, and downloads a track
(after installing yt-dlp if issue 9 says so).
