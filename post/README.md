# skunkyard-post

One command posts a video and its text to YouTube, Bluesky, and Mastodon. You write a post file,
a person approves it by changing one line, and `skunkyard-post send` uploads it everywhere your
project has signed in. It writes each post's link back into the file, and it won't post the same
thing twice.

Version 1.0.2. What changed in each version is in [`CHANGELOG.md`](CHANGELOG.md). Report a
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
   can't give them. In Claude Code, the person runs them with the `!` prefix.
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
uv tool install "git+https://github.com/skunkyard/skunkyard@skunkyard-post-v1.0.2#subdirectory=post"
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

If one network fails, `send` carries on with the others and exits with an error that names the
failed ones. Fix the cause and run `send` again: networks already in "Where it went" are skipped.

Options for `check` and `send`:

- `--network youtube`, `youtube-shorts`, `mastodon`, or `bluesky`: only that network.
- `--text`: the Short copy alone, with no video, to Mastodon and Bluesky.
- `--privacy public`, `unlisted`, or `private`: who can see it on YouTube. The default is public.

If a caption upload fails, `send` prints a message and still counts the video as posted; add the
`.srt` in YouTube Studio. A `.srt` caption file beside the wide video (`video/my-post.srt` for `video/my-post.mp4`) goes up
to YouTube as English captions, on the regular video and the Short. For the Short to find it,
name the vertical cut after the wide one with `-vertical` added: `video/my-post-vertical.mp4`.

## Limits

- Every upload is marked as not made for kids. If your video is made for kids, don't use version 1.
- The Short copy can be at most 300 characters for Bluesky and 500 for Mastodon. The count is in
  code points; Bluesky counts graphemes, so a post with emoji may differ.

## License

Public domain, under [the Unlicense](../LICENSE).
