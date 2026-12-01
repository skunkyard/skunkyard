# skunkyard-post

One command posts a video and its text to YouTube, Bluesky, and Mastodon. You write a post file,
a person approves it by changing one line, and `skunkyard-post send` uploads it everywhere your
project has signed in. It writes each post's link back into the file, and it won't post the same
thing twice.

Version 1.0.3. What changed in each version is in [`CHANGELOG.md`](CHANGELOG.md). Report a
problem at https://github.com/skunkyard/skunkyard/issues: say the version
(`skunkyard-post --version`), the network, the command, and the error.

| network | what gets posted |
|---|---|
| YouTube | the wide cut (16:9) as a regular video, with the Long copy as its description |
| YouTube Shorts | the vertical cut (9:16) as a Short, with the Shorts caption |
| Mastodon | the wide cut, with the Short copy |
| Bluesky | the vertical cut (or the wide cut, if there's no vertical one), with the Short copy |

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
- `ffprobe`, from [FFmpeg](https://ffmpeg.org/), for Bluesky's video size: `brew install ffmpeg`.
- An account on each network you post to.

## Install

Install a tagged version from GitHub. This puts the `skunkyard-post` command on your path:

```sh
uv tool install "git+https://github.com/skunkyard/skunkyard@skunkyard-post-v1.0.3#subdirectory=post"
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
`<prefix>-mastodon`, `<prefix>-youtube`, and `<prefix>-youtube-client`.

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

Links go out exactly as written in the post file. To track them, such as with UTM tags, put the
tagged links in the copy itself; the tool doesn't add or change any link.

If one network fails, `send` carries on with the others and exits with an error that names the
failed ones. Fix the cause and run `send` again: networks already in "Where it went" are skipped.

Options for `check` and `send`:

- `--network youtube`, `youtube-shorts`, `mastodon`, or `bluesky`: only that network.
- `--text`: the Short copy alone, with no video, to Mastodon and Bluesky.
- `--privacy public`, `unlisted`, or `private`: who can see it on YouTube. The default is public.

## Videos

The tool posts videos; it doesn't make them. Each post needs:

- **A wide cut,** 16:9, such as 1280 × 720, as `.mp4`.
- **A vertical cut,** 9:16, such as 1080 × 1920, named after the wide one with `-vertical` added:
  `video/my-post-vertical.mp4` for `video/my-post.mp4`. Optional; without it, YouTube Shorts is
  skipped and Bluesky gets the wide cut.
- **Captions, optional:** a `.srt` file beside the wide cut, `video/my-post.srt`. It goes up to
  YouTube as English captions on the regular video and the Short. SRT is plain text: a number,
  the start and end times (`00:00:01,500 --> 00:00:04,000`), the line, then a blank line, for
  each caption ([SubRip format](https://en.wikipedia.org/wiki/SubRip#Format)). If a caption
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

## Limits

- Every upload is marked as not made for kids. If your video is made for kids, don't use version 1.
- Bluesky and Mastodon have no disclosure field; say in the copy when a server's rules ask for one.
- The Short copy can be at most 300 characters for Bluesky and 500 for Mastodon. The count is in
  code points; Bluesky counts graphemes, so a post with emoji may differ.

## License

Public domain, under [the Unlicense](../LICENSE).
