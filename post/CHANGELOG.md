# Changelog

## 1.6.0, 2026-12-13

From projecttd's question on the best video shape for X:

- A network's line can pick the cut: `wide` or `vertical` in place of `video`, such as
  `- X: vertical`. X keeps the wide cut by default; the README gives the research and sources.
- A cut bigger than X's limit of 1920 x 1200 or 1200 x 1900, such as a 1080 x 1920 vertical one,
  is scaled to 720 x 1280 (or 1280 x 720) before the upload to X.
- The README no longer says X takes videos up to 140 seconds; X's docs give 20 minutes for
  default accounts.
- `send` skips a network whose copy has a link its line doesn't allow, as `check` says, and exits
  0 when the other networks posted. Before, it counted as a failure, so a scheduled run failed
  even though four networks had posted (projecttd, 2026-12-13).

## 1.5.1, 2026-12-13

- `SETUP.md` section 7 (X) quotes each field and option of X's app form, with what to choose
  and why; says to create a new app beside an existing one; signs the tool in before buying
  credits, since X may show some keys only once; and gives proof for each step. Docs only.

## 1.5.0, 2026-12-12

- A line for each network in the post file, such as `- X: text, link` or `- Mastodon: skip`,
  chooses the video or the text alone, allows a link, or leaves the network out. A line wins
  over `--text` for its network; without one, a network posts as before. `check` shows each
  network's choice and X's cost, and `send` stops a network whose copy has a link its line
  doesn't allow before anything is sent.

## 1.4.0, 2026-12-12

- X: `skunkyard-post auth x` signs in with OAuth 2.0 (Authorization Code with PKCE) through the
  browser, and `send` posts the wide cut with the Short copy or an `**X:**` block. X charges per
  post, more with a link, so `check` flags and `send` refuses X copy with a URL or a bare
  domain. The sign-in refreshes itself, and `auth export` includes it. `SETUP.md` section 7 has
  the setup.

## 1.3.1, 2026-12-12

- The voice reaches -16 LUFS on speech with pauses. loudnorm's second pass fell back from linear
  to dynamic mode whenever the speech's loudness range passed 7 LU or the gain pushed peaks past
  -2 dBTP, and then landed short. Both passes now allow a range of 20 LU and peaks to -1 dBTP.

## 1.3.0, 2026-12-11

From projecttd, for posting from cron:

- `skunkyard-post auth export <file>` copies the project's Keychain sign-ins to a file readable
  only by you. With `SKUNKYARD_POST_ENV_FILE` set to that file, `check` and `send` read the
  sign-ins from it instead of the Keychain, which a scheduled job can't read. YouTube's refreshed
  sign-in is written back to the file. `SETUP.md` has a section on posting from a scheduled job.
- `auth` always saves to the Keychain, and a Keychain call on a machine without one, such as
  Linux, stops with a message.

## 1.2.1, 2026-12-10

- A long credits line wraps to the end card's width. In the vertical cut it ran off both edges
  (projecttd's week 14 render).
- A recording that fails closes Chrome at once instead of after 10 seconds, and leaves no
  partial MP4 behind. An ffmpeg that stops mid-recording, or a Chrome with no page, stops with a
  message instead of a traceback.

## 1.2.0, 2026-12-09

From projecttd's first render and setup:

- The `render` extra includes spaCy's English language model, pinned from spaCy's own download
  address. Before, the first render downloaded it with `uv pip install`, which put it in whatever
  virtualenv was active instead of the tool's environment, so the render then failed.
- `"animate": true` records a slide's page frame by frame for the length of the slide, so CSS
  animations and a page's own `frame(t)` play in the video.
- `transition` joins slides with a cut, a fade, a slide, or a wipe, with a duration. It's set
  for the whole script, and a slide can change its own.
- `video` makes an MP4 or WebM clip a slide's picture.
- `page_vertical` gives a slide its own page for the vertical cut, captured at the vertical
  picture box's size.
- `colors.credits` sets the end card's text color; it's the caption box color unless set.
- Videos have stereo sound. ffmpeg 9.1's AAC encoder never finished mono speech at 192 kbps,
  so `render` hung at the last step.
- `render` runs in a background job: every ffmpeg call takes `-nostdin`, since ffmpeg otherwise
  stops to read the terminal.
- A recording stops with a message when the page's own script throws or the page doesn't load,
  and Chrome closes cleanly so its temporary profile is removed.
- `SETUP.md`: create or choose the project's Google account first; Personal mode's app name and
  consent screen as Google shows them; `~/.local/bin/skunkyard-post` before the PATH is updated;
  and verifying the project's website on Mastodon.

## 1.1.1, 2026-12-06

- `render` keeps the music at the script's level. Only the voice is normalized now; before, the
  whole mix was, which raised the music-only intro and end card to the voice's loudness.
- The voice now reaches -16 LUFS. One loudnorm pass on a mostly silent voice track left it
  several LU short, so `render` measures first and applies the gain in a second pass.

## 1.1.0, 2026-12-04

From projecttd's second read:

- `skunkyard-post render` makes the wide cut, the vertical cut, and the `.srt` from a JSON video
  script: a Kokoro voice, captions, pictures from images or web pages, a logo, colors, music at a
  set level, and an end card. It needs the new `render` extra.
- A slide's `caption` can differ from its spoken `say` line, for names the voice reads wrong.
- A `**Bluesky:**` or `**Mastodon:**` copy block in a post file replaces the Short copy for that
  network only.
- `example/` is a reference project that runs render, check, and send end to end.

## 1.0.3, 2026-11-30

From projecttd's first read:

- `- Altered or synthetic: yes` in a post file sets YouTube's disclosure for realistic AI content
  (`containsSyntheticMedia`). The README quotes YouTube's rule.
- The README has a Videos section: the cuts, the `-vertical` name, how to write a `.srt`, and each
  network's video limits with their sources. It says links go out as written, so UTM tags go in
  the copy.
- `SETUP.md` says what to skip when an account already exists, and to test with a separate post
  file, because a test recorded in the real file makes a later `send` skip that network.

## 1.0.2, 2026-11-29

- `SETUP.md`: creating each account, Google's Personal mode OAuth client for YouTube, signing
  the tool in, and checking the setup, with each step marked for a person or an agent.
- The README has a section for AI agents, and points to `SETUP.md`.
- `auth bluesky` and `auth mastodon` refuse an empty answer instead of saving it, so `check` can't
  report a network as signed in when it isn't. The three `auth` commands are marked as steps a
  person runs in their own terminal.
- `check` names a missing `[bluesky] handle` or `[mastodon] server` for a network the project has signed in to.
- `auth youtube` warns about Google's unverified-app screen only as a possibility; Personal mode
  apps don't show it.

## 1.0.1, 2026-11-29

- `send` exits with an error when the post is on no network because none is signed in, or when
  the network named with `--network` isn't signed in. Before, it printed "skipped" and exited 0.
- The README says to name the vertical cut `<wide name>-vertical.mp4`, so the Short gets the
  wide video's captions.

## 1.0.0, 2026-11-29

- First version: `auth`, `check`, and `send` for YouTube (videos and Shorts), Bluesky, and
  Mastodon, from an approved post file, with sign-ins in the macOS Keychain.
