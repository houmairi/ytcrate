# 8. Your own channel, or none

**Why:** `yt.py` has `CHANNEL = "https://www.youtube.com/@Roktoru/playlists"`.
Everybody else who starts ytcrate sees Roktoru's playlists under "My playlists".

**What**
- Setting "My YouTube channel" (Options menu, and asked once at the first
  start with a "Skip" button). Takes `@handle`, a channel link or its
  playlists link, stored as `https://www.youtube.com/@handle/playlists` in
  QSettings. Remove the `CHANNEL` constant.
- Empty (skipped): no request for own playlists. "My playlists" shows only
  followed playlists, plus a line "Set your channel to see your playlists here".
- Changing it reloads "My playlists". Files already downloaded stay where they are.
- Cookies: "Use Firefox cookies" becomes "Use cookies from: none / Firefox /
  Chrome / Edge / Brave / Safari …" (`--cookies-from-browser`), needed for
  private playlists. Chrome on Windows may refuse (app-bound encryption): say so
  in the tooltip.
- README and comments: no more "@Roktoru" except as an example.

**Done when** a fresh start (empty settings) makes no request to any channel
until one is set, a set channel shows its playlists, and the tests run without
`@Roktoru`.
