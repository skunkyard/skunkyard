# skunkyard-post

One command posts a video and its text to YouTube, Bluesky, Mastodon, and X. You write a post file,
a person approves it by changing one line, and `skunkyard-post send` uploads it everywhere your
project has signed in. It writes each post's link back into the file, and it won't post the same
thing twice.

Version 1.6.0. What changed in each version is in [`CHANGELOG.md`](CHANGELOG.md). Report a
problem at https://github.com/skunkyard/skunkyard/issues: say the version
(`skunkyard-post --version`), the network, the command, and the error.

| network | what gets posted |
|---|---|
| YouTube | the wide cut (16:9) as a regular video, with the Long copy as its description |
| YouTube Shorts | the vertical cut (9:16) as a Short, with the Shorts caption |
| Mastodon | the wide cut, with the Short copy |
| Bluesky | the vertical cut (or the wide cut, if there's no vertical one), with the Short copy |
| X | the wide cut, with the Short copy or an `**X:**` block; no links, since X charges more for them |

## For an AI agent

If a person pointed you here to set up posting for their project:

1. Read this README, then [`SETUP.md`](SETUP.md), before you run anything.
2. Do the steps marked **Agent** in `SETUP.md` yourself. For each step marked **Person**, tell
   the person exactly what to open and click, and wait until they say it's done. Never create
   accounts, type passwords, or approve a post yourself. The three `skunkyard-post auth`
   commands are Person steps: they wait for a password or a browser sign-in, which your shell
   can't give them. The person runs them in a separate terminal window.
3. Write the project's own posting steps in its repository: where its post files live, the tag
   it installs, and the `check` then `send` commands.
4. Only a person sets `Approved: yes`. Run `send` only on a file that says so.
5. Read the exit code. `send` exits 0 when nothing failed and the post is on at least one
   network (with `--network`, on that network). Otherwise it prints why and exits with an error.

## What you need

- macOS. Sign-ins are kept in the macOS Keychain; version 1 doesn't run on Linux or Windows.
- [uv](https://docs.astral.sh/uv/) and Python 3.12 or later.
- `ffprobe`, from [FFmpeg](https://ffmpeg.org/), for the video's size on Bluesky and X: `brew install ffmpeg`.
- An account on each network you post to.

## Install

Install a tagged version from GitHub. This puts the `skunkyard-post` command on your path:

```sh
uv tool install "git+https://github.com/skunkyard/skunkyard@skunkyard-post-v1.6.0#subdirectory=post"
```

To add it to a Python project instead, use `uv add` with the same address.

To upgrade, run the same command with the newer tag and `--force`. The tags are listed at
https://github.com/skunkyard/skunkyard/tags.

## Set up a project, once

[`SETUP.md`](SETUP.md) walks through it, network by network: creating each account, the Google
Cloud OAuth client YouTube needs, signing the tool in, and checking it all works. In short:

1. Copy [`skunkyard-post.example.toml`](skunkyard-post.example.toml) to the project's root folder
   as `skunkyard-post.toml` and fill it in. `keychain_prefix` names this project's sign-ins, so
   two projects on one machine keep separate accounts. Video paths in post files are relative to
   the folder that holds this file.
2. From that folder, sign in to each network the project uses: `skunkyard-post auth youtube
   <client.json>`, `skunkyard-post auth bluesky`, and `skunkyard-post auth mastodon`. `send`
   skips networks you haven't signed in to, but exits with an error if that leaves the post on
   no network at all, or if the one network you named with `--network` isn't signed in.

Nothing is written to disk: the sign-ins live in the macOS Keychain, as `<prefix>-bluesky`,
`<prefix>-mastodon`, `<prefix>-youtube`, and `<prefix>-youtube-client`. A scheduled job, such
as cron, can't read the Keychain; for that, `auth export` writes the sign-ins to a private file
(see [Post from a scheduled job](SETUP.md#6-post-from-a-scheduled-job)).

## Post

1. **Write the post file.** Copy [`template-post.md`](template-post.md) and fill it in: the video
   paths, the YouTube title, and three blocks of copy. The headings and the `- Asset:` and
   `- Vertical cut:` lines must keep their exact wording; `send` reads them.
2. **Approve it.** A person changes `Approved: no` to `Approved: yes`. `send` refuses any file
   without that line.
3. **Check it:** `skunkyard-post check posts/my-post.md` lists what `send` would post to each
   network, and why it would skip any, with no network calls.
4. **Send it:** `skunkyard-post send posts/my-post.md`. Each post's link is added to the file's
   "Where it went" table as it goes up.

To give Bluesky, Mastodon, or X its own text, add a `**Bluesky:**`, `**Mastodon:**`, or `**X:**`
copy block to the post file, written like the Short block. That network posts its own block, and the other
keeps the Short copy. Use it for a line one network's rules ask for, such as an AI disclosure on a
Mastodon server that requires one.

To choose what each network gets, add a line for it under the `- Asset:` lines, such as:

```
- X: text, link
- Bluesky: video, link
- Mastodon: skip
```

Each line says `video` or `text`, and `link` to allow a link in that network's copy; or `skip`
to leave the network out. In place of `video`, `wide` or `vertical` picks the cut for Mastodon,
Bluesky, or X, such as `- X: vertical`; `vertical` needs the post file's `- Vertical cut:` line. Once a network has a line, its copy may hold a link only if the line
says `link`: `- Bluesky: video` refuses the link a Short copy usually carries. The names are `YouTube`, `YouTube Shorts`, `Mastodon`, `Bluesky`, and
`X`; YouTube and YouTube Shorts take only `video` or `skip`, since each posts its own cut. A line wins over `--text` for its network. With no
line, a network posts as before: the video, with links allowed everywhere but X. The lines sit
in the post file, so the person who approves the post approves the choices too, and `check`
shows each network's choice, and X's cost, before anything posts.

Links go out exactly as written in the post file. To track them, such as with UTM tags, put the
tagged links in the copy itself; the tool doesn't add or change any link.

If one network fails, `send` carries on with the others and exits with an error that names the
failed ones. Fix the cause and run `send` again: networks already in "Where it went" are skipped.

Options for `check` and `send`:

- `--network youtube`, `youtube-shorts`, `mastodon`, `bluesky`, or `x`: only that network.
- `--text`: the Short copy alone, with no video, to Mastodon, Bluesky, and X.
- `--privacy public`, `unlisted`, or `private`: who can see it on YouTube. The default is public.

X charges for each post (its [pricing page](https://docs.x.com/x-api/getting-started/pricing),
checked 2026-12-12: $0.015 a post, $0.200 a post with a link; a video upload is billed as another
post). So X copy may hold no link unless the post file's `- X:` line says `link`: `check`
flags a URL or a bare domain such as `example.com`, which X also turns into a link, and `send`
won't post it. Most projects give X
its own `**X:**` block, under 280 characters as X counts them (an emoji counts 2), without the
link the Short copy carries.

Which cut X gets: the wide one, unless a `- X:` line says `vertical`. X's
[media best practices](https://docs.x.com/x-api/media/quickstart/best-practices), checked
2026-12-13, recommend "1280x720" (landscape), "720x1280" (portrait), or "720x720" (square), and
"You may attach up to 20 photos, 1 animated GIF or 1 video in a Post", so a post can't carry both
cuts. X's [vertical video ads](https://business.x.com/en/products/vertical-video-ads) page favors
9:16 in its full-screen vertical viewer (as projecttd quoted it on 2026-12-13; the page refused
our fetch), but we found no test of the same video in both shapes on X, so the wide cut stays the
default; try `- X: vertical` and compare. A search result quoting X's help center (help.x.com,
which refused our fetch on 2026-12-13) gives 1200 x 1900 as the tallest video, so a taller cut,
such as a 1080 x 1920 vertical one, is scaled to 720 x 1280 before the upload, with `ffmpeg`.
Default accounts can post videos up to 20 minutes long.

## Videos

`skunkyard-post render` can make the cuts and captions ([Make the video](#make-the-video)), or
bring your own. Each post needs:

- **A wide cut,** 16:9, such as 1280 × 720, as `.mp4`.
- **A vertical cut,** 9:16, such as 1080 × 1920. Optional; without it, YouTube Shorts is skipped
  and Bluesky gets the wide cut. Name it after the wide one with `-vertical` added, such as
  `video/my-post-vertical.mp4` for `video/my-post.mp4`, so the Short gets the same captions.
- **Captions, optional:** a `.srt` file beside the wide cut, `video/my-post.srt`. It goes up to
  YouTube as English captions on the regular video and the Short. SRT is plain text: a number,
  the start and end times (`00:00:01,500 --> 00:00:04,000`), the line, then a blank line, for
  each caption. If a caption
  upload fails, `send` prints a message and still counts the video as posted; add the `.srt` in
  YouTube Studio.

Each network's video limits, from its own pages, checked 2026-11-30:

| network | length | file size | source |
|---|---|---|---|
| YouTube | 15 minutes, or longer once the account is verified | 256 GB or 12 hours, whichever is less | [upload videos longer than 15 minutes](https://support.google.com/youtube/answer/71673) |
| YouTube Shorts | 3 minutes, square or vertical | as YouTube | [Shorts up to three minutes](https://support.google.com/youtube/answer/15424877) |
| Bluesky | 10 minutes | 300 MB; the account's email must be verified, and video posts per day are limited | the app's `VIDEO_MAX_DURATION_MS` and `VIDEO_MAX_SIZE_MB` in [`constants.ts`](https://github.com/bluesky-social/social-app/blob/main/src/lib/constants.ts), and the [video tutorial](https://github.com/bluesky-social/bsky-docs/blob/main/docs/tutorials/video.mdx) |
| Mastodon | set by the server | mastodon.social: 103,809,024 bytes (about 99 MB), up to 120 frames a second | the server's `configuration.media_attachments` at `https://<server>/api/v2/instance` |

Skunk Yard's videos, MP4 files with H.264 video and AAC audio, post to all four.

### AI disclosure on YouTube

YouTube requires a disclosure for content that "seems realistic" and was made or changed with
AI: it "makes a real person appear to say or do something they didn't do", "alters footage of a
real event or place", "generates a realistic scene that didn't actually occur", or "creates music
that's the main focus of the video". Animation, clearly unrealistic scenes, and AI help with
scripts don't need it ([YouTube's rule](https://support.google.com/youtube/answer/14328491)).
When a video needs it, set `- Altered or synthetic: yes` in the post file; `send` then sets
YouTube's `containsSyntheticMedia` and YouTube labels the video. The project decides; the tool
doesn't judge the video.

## Make the video

`skunkyard-post render <script>.json` turns a video script into both cuts and the captions. Each
slide's line is read aloud by the [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) voice model
(Apache 2.0), shown as a caption, and paired with a picture. Music plays under the voice and
ducks while it speaks. It writes `<script>.mp4` (1280 × 720), `<script>-vertical.mp4`
(1080 × 1920), and `<script>.srt` next to the script, ready for a post file.

It needs more than `send` does:

- Install with the render extra and Python 3.12, which Kokoro needs:

  ```sh
  uv tool install --python 3.12 "skunkyard-post[render] @ git+https://github.com/skunkyard/skunkyard@skunkyard-post-v1.6.0#subdirectory=post"
  ```

  The render extra includes the English language model the voice needs. The first render
  downloads the voice model.
- `ffmpeg` (`brew install ffmpeg`).
- Google Chrome, for slides that show a web page or an HTML file. Set `CHROME` to its path if
  it isn't in `/Applications`.

A script is a JSON file. Paths in it are relative to the script's own folder:

```json
{
  "voice": "am_michael",
  "colors": {"background": "#f4f1ea", "caption": "#16324f", "caption_text": "#ffffff",
             "credits": "#16324f"},
  "logo": "brand/logo.png",
  "font": "/System/Library/Fonts/Supplemental/Arial Black.ttf",
  "music": {"file": "music/track.mp3", "level": 0.12},
  "credits": ["brought to you by example.com", "Music: Track by Artist, CC0"],
  "transition": {"type": "fade", "duration": 0.5},
  "slides": [
    {"say": "The line the voice reads, and the caption."},
    {"say": "A page, captured in a headless browser.", "page": "slides/rankings.html"},
    {"say": "A page that moves, recorded frame by frame, with its own vertical layout.",
     "page": "slides/countdown.html", "page_vertical": "slides/countdown-vertical.html",
     "animate": true},
    {"say": "A video clip.", "video": "clips/replay.mp4",
     "transition": {"type": "slideleft", "duration": 0.6}},
    {"say": "An image file.", "image": "slides/chart.png", "transition": {"type": "cut"}},
    {"say": "Example dot com", "caption": "example.com"}
  ]
}
```

- **`slides`,** required. Each has `say`, the line the voice reads. `caption` shows different
  text on screen and in the `.srt`, for names the voice reads wrong. The picture is one of
  `page` (a URL or an HTML file), `image` (a PNG or JPEG), or `video` (an MP4 or WebM clip,
  which loops if it's shorter than the slide and plays without its own sound). With none, the
  slide shows the caption alone.
- **`animate`:** `true` records the slide's page for as long as the slide lasts, at 30 frames a
  second, instead of taking one picture. Each frame sets the page's CSS animations to that
  frame's time, and calls the page's own `frame(t)` function, if it has one, with the time in
  seconds since the slide began. Animate with CSS, or draw each frame in `frame(t)`. Timers
  such as `setTimeout` don't follow the recording's clock. Recording is slower than a picture,
  so leave it off for pages that don't move.
- **`page_vertical`:** a page for the vertical cut only, captured at the vertical picture box's
  size, 1000 × 1000. Without it, the vertical cut fits the wide page (1280 × 720) into that box.
  `animate` applies to it too.
- **`transition`:** how a slide starts: `cut` (the default), `fade`, `fadeblack`, `fadewhite`,
  `dissolve`, `slideleft`, `slideright`, `slideup`, `slidedown`, `wipeleft`, or `wiperight`,
  with a `duration` above 0 and at most 2 seconds (0.5 if left out). Set it on the script for
  every slide and the end card, and on a slide to change that one. The transition overlaps the
  end of the slide before it, so each slide still starts with its line.
- **`voice`:** a Kokoro voice name, such as `am_michael` (the default) or `am_onyx`.
- **`music`:** a track and its `level` under the voice, above 0 and at most 1; 0.175 if left
  out. Check
  the track's license allows use in a video.
- **`colors`, `logo`, `font`, and `credits`** are optional. `credits` adds a 4-second end card.
  Its text is `colors.credits`, which is the caption box color unless you set it. The default
  font is a macOS system font, Arial Black.
- A caption that won't fit its box stops the render with a message: about 120 characters in the
  wide cut. Shorten it, or split the slide.

To change the voice's pronunciation everywhere, have whatever writes the script put the spoken
form in `say` and the written form in `caption`.

The [`example/`](example/) folder is a small project that runs end to end: render, check, and
send. It shows a layout that works: video scripts and their outputs together, outputs kept out of
git, and post files in git.

## Limits

- Every upload is marked as not made for kids. If your video is made for kids, don't use version 1.
- Bluesky and Mastodon have no disclosure field; say in the copy when a server's rules ask for one.
- The Short copy can be at most 300 characters for Bluesky and 500 for Mastodon. The count is in
  code points; Bluesky counts graphemes, so a post with emoji may differ.

## License

Public domain, under [the Unlicense](../LICENSE).
