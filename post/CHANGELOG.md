# Changelog

## 1.0.2, 2026-11-29

- `SETUP.md`: creating each account, Google's Personal mode OAuth client for YouTube, signing
  the tool in, and checking the setup, with each step marked for a person or an agent.
- The README has a section for AI agents, and points to `SETUP.md`.

## 1.0.1, 2026-11-29

- `send` exits with an error when the post is on no network because none is signed in, or when
  the network named with `--network` isn't signed in. Before, it printed "skipped" and exited 0.
- The README says to name the vertical cut `<wide name>-vertical.mp4`, so the Short gets the
  wide video's captions.

## 1.0.0, 2026-11-29

- First version: `auth`, `check`, and `send` for YouTube (videos and Shorts), Bluesky, and
  Mastodon, from an approved post file, with sign-ins in the macOS Keychain.
