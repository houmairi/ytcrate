# 7. Create playlists on the YouTube account (later)

**Why:** A crate built in ytcrate could also be a YouTube playlist on
@Roktoru, so it can be played on the phone too.

**Problem:** yt-dlp only reads. Writing needs the YouTube Data API with
Google OAuth (Google Cloud project, consent screen, token storage) and costs
API quota (inserting one item = 50 units, 10,000 units per day by default).

**What (if done)**
- "Upload crate to YouTube" creates a private playlist and adds the tracks.
- Login once in the browser; the token is stored locally, never in the repo.

**Decision needed** whether the extra setup is worth it; issues 1–6 work
without any Google account access.
