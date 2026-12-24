# 27. First start on one screen

**Why:** Today a new user gets pop-ups one after the other. One calm screen
explains the two things ytcrate needs. Picture: `design/first-start.png`.

**What**
- The legal notice stays first and on its own, as today (only themed, 19).
- Then, inside the window, one screen: left the fog block with "ytcrate" and
  the bars, right "Set up yt-dlp" and "Your YouTube channel".
- **yt-dlp:** same content and rules as today's dialog: what is downloaded from
  where, checksum, target folder, that it is a separate program, how to install
  it yourself (the long part behind "Details"); nothing is downloaded before
  the click. Progress and errors show in place, "Try again" after one. If
  yt-dlp is there already, "yt-dlp 2026.12.08 is ready" instead of the buttons.
  A missing JavaScript runtime (Deno, Node.js) is said here too.
- **Channel:** `@handle` or link, checked as today, "Save channel" or "Skip".
- "Start" at the bottom right once the channel is saved or skipped; yt-dlp can
  be set up later. Shown only if one of the two is open, as today.
- The dialogs in Options stay for later changes and share the same code.

**Done when** a new user gets to the window without a pop-up after the legal
notice; closing the window half-way leaves nothing half set up; the tests of
both dialogs also cover the screen.
