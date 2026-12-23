<!-- The release notes (.github/workflows/build.yml adds the change; lines starting with <!-- are left out). Keep it in step with the README's "Download" section. -->
Download the file for your system below and start it; nothing else to install. An installed ytcrate updates itself to this version. yt-dlp is not included: ytcrate offers to download it from yt-dlp's own releases at the first start.

**ytcrate is not signed**, so Windows warns before the first start:

- **Windows 10/11** (`ytcrate-windows.zip`): right-click → "Extract all", start `ytcrate.exe` in the extracted folder. "Windows protected your PC" (unknown publisher): **More info** → **Run anyway**.
- **macOS**: no app file for now (GitHub had no macOS build machine for it); run ytcrate from the git checkout with `python3 -m ytcrate`, see the README.
- **Linux x86-64** (`ytcrate-linux.AppImage`, glibc 2.39+): `chmod +x ytcrate-linux.AppImage` and start it. Without FUSE: `./ytcrate-linux.AppImage --appimage-extract-and-run`.

Only download what you have the right to; see [Legal](https://github.com/houmairi/ytcrate#legal).
