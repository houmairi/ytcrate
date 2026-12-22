# 9. Licence and legal ground before going public

**Why:** ytcrate should be fine to publish on GitHub without its author
being liable for what users download. Not legal advice; before announcing it
widely (Germany/EU), a short check by a lawyer is worth it.

**What we know (2026-12)**
- YouTube's terms forbid downloading unless YouTube offers a download button
  or the rights holder allows it.
- Germany: LG Hamburg (2023) and OLG Hamburg (Nov 2024, Sony/Universal/Warner
  vs. Uberspace) held that YouTube's "rolling cipher" is an *effective technical
  measure* (§ 95a UrhG), and that hosting the youtube-dl website was unlawful.
  youtube-dl / yt-dlp themselves are still freely available on GitHub.
- § 95a also covers tools that are *advertised* for circumvention, so it
  matters how ytcrate is described, not only what code it contains.
- `ytcrate/analyse.py` is a port of GPL v2-or-later code (Mixxx, qm-dsp), so
  the project has to be GPL anyway. The repo has no LICENSE file yet.

**What**
1. **LICENSE:** GPL-3.0-or-later. Its "no warranty / no liability" sections
   apply; add the licences of bundled parts to the executables (issue 13):
   PySide6/Qt (LGPL), numpy (BSD), ffmpeg.
2. **No yt-dlp inside ytcrate:** the repo and the executables never contain
   yt-dlp or any code that deals with YouTube's cipher or signatures. ytcrate
   runs the yt-dlp the user installed. At first start, if it is missing:
   explain how to install it, with a link to yt-dlp's own GitHub page.
   **Decision:** may ytcrate offer a button that downloads yt-dlp from
   yt-dlp's official release after the user confirms? More convenient, but
   closer to "distributing" it.
3. **Wording:** README and app describe ytcrate as a crate and library manager
   for DJs that uses yt-dlp. No "rip music for free", no screenshots or
   examples with commercial tracks. A "Legal" section in the README: the user
   is responsible for having the right to download what they download (own
   uploads, Creative Commons, free downloads the artist offers, permission),
   YouTube's terms apply, and playing tracks in public needs the usual
   licences (GEMA, AKM, etc.).
4. **Nothing runs on your side:** no server, no website that downloads, no
   telemetry, no hosted files. Everything runs on the user's machine.
5. Mention the same in the app's About box and at first start (one sentence,
   "I understand").

**Done when** LICENSE and the README "Legal" section are in, nothing of
yt-dlp is in the repo or the builds, the wording has been reviewed, and the
decision on point 2 is made.
