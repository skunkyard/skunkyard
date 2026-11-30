# Changelog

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
