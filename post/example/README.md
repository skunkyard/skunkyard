# Reference project

A small project that uses `skunkyard-post` end to end: render a video, check the post, and send
it. Copy the layout into your own project.

| path | what it holds | in git |
|---|---|---|
| `skunkyard-post.toml` | the project's settings: Keychain prefix, Bluesky handle, Mastodon server | yes |
| `content/videos/example.json` | the video script `render` reads | yes |
| `content/videos/slide-1.html` | a slide built as HTML, captured by `render` | yes |
| `content/videos/example.mp4`, `example-vertical.mp4`, `example.srt` | what `render` writes | no (see `.gitignore`) |
| `posts/example.md` | the post file: video paths, copy, approval, and where it went | yes |

Keep the scripts and post files in git; they record what each video said and where each post
went. Keep the rendered videos out of git and back them up somewhere else, since `render` can
make them again.

## Run it

From this folder, with `skunkyard-post` installed with the render extra
([Make the video](../README.md#make-the-video)):

1. `skunkyard-post render content/videos/example.json` writes the two cuts and the captions,
   about 30 seconds long.
2. `skunkyard-post check posts/example.md` shows what would go where. The networks say "not
   signed in" until the project signs in ([SETUP.md](../SETUP.md)).
3. To post for real, change the settings to your own accounts, sign in, set `Approved: yes`, and
   run `skunkyard-post send posts/example.md`.
