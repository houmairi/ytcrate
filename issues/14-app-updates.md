# 14. The app updates itself from main

**Why:** Issue 13's builds should update like the git checkout does today
(`update.py`: fast-forward to `origin/main`), without git.

**What**
- **Release per push to main:** after the tests and the builds pass on all
  three systems, GitHub Actions publishes a release (version e.g.
  `2026.12.22.1`) with the three files and their SHA-256 sums.
- **The app checks** `api.github.com/repos/houmairi/ytcrate/releases/latest`
  at start and every 6 hours (as today; no login needed). If newer: downloads
  the file for its system, checks the SHA-256, starts it once with
  `--self-test` (the same idea as today's trial start), and only then installs:
  - Windows: a running `.exe` cannot be replaced; rename it and put the new one
    in place, or replace it on quit.
  - macOS: replace the `.app` (signing, issue 13, matters here).
  - Linux: replace the AppImage.
  - "Updated: restart" as today; the previous version is kept for one
    "Go back to the previous version".
- Options as today: "Update automatically" (on), "Check for updates now".
- The git checkout keeps using `update.py`.
- **yt-dlp:** YouTube breaks yt-dlp every few weeks, and ytcrate runs it with
  `--no-update`. When a download fails in a way that looks like an old yt-dlp,
  or when yt-dlp is older than ~4 weeks, say so and say how to update it
  (`yt-dlp -U`, pip, winget, brew).
- **Risk:** every push to main reaches every user within 6 hours. The tests on
  all three systems and the self-test catch a lot. Optionally, sign releases
  (minisign key in the app) so a hijacked GitHub account cannot ship an update.

**Done when** a push to main reaches installed copies on all three systems
("Updated: restart", then the new version), and a build that fails its
self-test is not installed.
