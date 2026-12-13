# Skunk Yard

Open-source pieces from [skunkyard.com](https://skunkyard.com), an open workshop
of experiments and findings.

| folder | what it is |
|---|---|
| [`aws-static-site/`](aws-static-site/) | Host a static site on your own domain with AWS and GitHub Actions, for about $0.50 a month. Written for an LLM to follow. |
| [`claude-code-workflow/`](claude-code-workflow/) | Work with Claude Code on `dev`, keep the code on GitHub, and ship by pushing to `main`. Written for an LLM to follow. |
| [`prompts/`](prompts/) | The prompts behind skunkyard.com's experiments, as given to Claude in Claude Code, with what each one made. |
| [`site-provision/`](site-provision/) | **Site Launch Kit.** One command sets up a static site with mail: AWS hosting, registrar name servers, GitHub deploy, and mailboxes, all through APIs. Safe to rerun. |
| [`search/`](search/) | The smallest working site search: three pages and a search page, indexed by Pagefind. No server. |
| [`post/`](post/) | **skunkyard-post.** One command posts a video and its text to YouTube, Bluesky, Mastodon, and X from an approved post file. Installs from a version tag. An AI agent setting up posting starts at [`post/README.md`](post/README.md). |
| [`skunkyard/workspace`](https://github.com/skunkyard/workspace) | **A separate repository.** One `~/code` folder holds every project as an independent repo, opened in one editor window, with shared Claude Code rules and a four-line status line. |

## License

Public domain, under [the Unlicense](LICENSE): copy, change, sell, or ship any of
it, with no conditions.

Not a condition, just a request: if something here helped you, a link back to
[skunkyard.com](https://skunkyard.com) is appreciated.
