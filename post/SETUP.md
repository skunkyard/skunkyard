# Set up accounts for skunkyard-post

Everything a new project needs before its first `skunkyard-post send`: an account on each
network, a sign-in for each one, and a settings file. Do the networks you use and skip the rest.

Each step says who does it:

- **Person:** a human must do it. It needs an email inbox, a password, a phone, a browser
  sign-in, or a decision. An AI agent asks the person to do it, says exactly what to click, and
  waits.
- **Agent:** an AI agent, or a person at a terminal, can do it.

Checked 2026-11-29 against each network's own pages, linked below. Networks rename their menus;
when a step doesn't match what you see, read the linked page again.

## 1. Before you start

1. **Agent:** install [uv](https://docs.astral.sh/uv/getting-started/installation/) if
   `uv --version` fails, then the tool and `ffmpeg`, and confirm the version (see the
   [README](README.md#install)):

   ```sh
   brew install ffmpeg
   uv tool install "git+https://github.com/skunkyard/skunkyard@skunkyard-post-v1.5.1#subdirectory=post"
   skunkyard-post --version
   ```

   If the shell can't find `skunkyard-post`, run `uv tool update-shell` and open a new terminal.
   Until then, and in an agent's shell, `~/.local/bin/skunkyard-post` runs it directly.
   To make videos with `skunkyard-post render` too, install with the render extra instead
   ([Make the video](README.md#make-the-video)).
2. **Person:** choose one email address for the project's accounts, and a password manager to
   keep each password and recovery code in.
3. **Agent:** copy [`skunkyard-post.example.toml`](skunkyard-post.example.toml) to the project's
   root folder as `skunkyard-post.toml`, and set `keychain_prefix` to a short project name, such
   as `myproject`. Fill in the rest as the steps below give you the values.

## 2. YouTube

YouTube needs two things: a channel, and a Google Cloud OAuth client that lets the tool upload
to it. Use the same Google account for both.

### Create the channel

If the project already has a channel, skip to [Create the OAuth client](#create-the-oauth-client),
signed in with the account that owns the channel.

**Person:** first, create or choose the project's Google account. Google's
[Create a Google Account](https://support.google.com/accounts/answer/27441) page lets the account
use an existing email address that isn't Gmail, such as one at the project's own domain. Finish
the email verification before you go on. projecttd found that a new account whose email
verification never finished couldn't be used, and chose an existing project account instead.

**Person,** following YouTube's
[Create a YouTube channel](https://support.google.com/youtube/answer/1646861) page:

1. Sign in to [YouTube](https://www.youtube.com) on a computer with the project's Google account.
2. Click the profile picture, then **Settings**.
3. Under **Account**, select **Add or manage channel(s)**, then **Create a channel**.
4. Choose a profile picture, name, and handle, then click **Create channel**.

Proof it's done: the channel's page opens at `https://www.youtube.com/@<handle>`.

### Create the OAuth client

The tool signs in to YouTube with an OAuth client, the credentials Google gives an app. For a
tool that only the project's own account signs in to, use Google's **Personal mode**. Google's
[Manage App Audience](https://support.google.com/cloud/answer/15549945) page: "Personal mode
apps do not require OAuth app verification, are not subject to the OAuth user cap or 7-day test
user token expiration, and do not display the unverified app screen." Only "the single Google
Account that created the application" can sign in, and the choice can't be changed later.

**Person,** following Google's
[Get started with the Google Auth Platform](https://support.google.com/cloud/answer/15544987)
page, signed in to Google with the project's account:

1. Open the [Personal mode onboarding page](https://console.cloud.google.com/auth/overview/personal).
2. Name the app. When projecttd set this up on 2026-12-06, the onboarding offered no choice of
   project and required the app name `personal-mode-app`, which then shows on the consent screen.
3. For the application type, choose **Desktop app**.
4. Check **Use this client for an AI-powered agent** if an AI agent will run the uploads.
   Google calls this a self-declaration that can't be changed after the client is created.
5. Agree to the terms.
6. Click **Download JSON** before you close the dialog. Google: "Client secret will not be
   visible or downloadable again." Keep the file private; don't paste its contents anywhere.

Then turn on the API, following Google's
[OAuth for desktop apps](https://developers.google.com/youtube/v3/guides/auth/installed-apps)
page:

7. Open the [API Library](https://console.cloud.google.com/apis/library) with the same project
   selected, find **YouTube Data API v3**, and click **Enable**.

Proof it's done: the downloaded file's JSON starts with `"installed"`, Google's name for a
Desktop app client, and has a `client_secret`.

Skunk Yard set up its own client the External way, below, before Personal mode existed; the
Personal mode steps come from Google's pages. If Google refuses the sign-in over a scope, open
**Data Access** in the Google Auth Platform and add
`https://www.googleapis.com/auth/youtube.upload` and
`https://www.googleapis.com/auth/youtube.force-ssl`.

If the project already uses an External OAuth app instead of Personal mode, set its publishing
status to **In production** on the **Audience** page. In **Testing**, Google's sign-ins expire
after 7 days. An External app shows "Google hasn't verified this app" at each sign-in until
Google verifies it; click **Advanced**, then the link to continue.

### Sign the tool in

1. **Person:** in the person's own terminal, from the project's root folder, start the sign-in
   with the JSON file's path. It opens Google's sign-in in the browser and waits there, so an
   agent's shell can't run it; use a separate terminal window.

   ```sh
   skunkyard-post auth youtube ~/Downloads/client_secret_....json
   ```

2. **Person:** pick the project's Google account. The consent screen says "personal-mode-app
   wants access to your Google Account" and lists two checkboxes: "See, edit, and permanently
   delete your YouTube videos, ratings, comments and captions" and "Manage your YouTube videos".
   Check **Select all**, then continue. No unverified-app screen appears for a Personal mode
   app. The browser then says "The authentication flow has completed. You may close this
   window."
3. **Person:** the terminal prints `Signed in to YouTube. Saved to the Keychain. You can delete
   <path>.` Delete the JSON file; the Keychain holds the client now.

Limits, from Google's
[YouTube Data API overview](https://developers.google.com/youtube/v3/getting-started): a project
gets "100 `videos.insert` calls, and 10,000 units per day combined for all other endpoints." Each
upload uses one `videos.insert` call. Each caption file costs 400 units
([quota costs](https://developers.google.com/youtube/v3/determine_quota_cost)), so about 25
caption files a day. A full `send` with both cuts and captions uses 2 uploads and 800 units.

## 3. Bluesky

### Create the account

If the project already has a Bluesky account, skip to [Sign the tool in](#sign-the-tool-in-1)
and give the tool its own app password; make sure the account's email is verified.

**Person:**

1. Sign up at [bsky.app](https://bsky.app) with the project's email, and confirm the email
   address. Bluesky's
   [video tutorial](https://github.com/bluesky-social/bsky-docs/blob/main/docs/tutorials/video.mdx)
   says an account must have a verified email to post video.
2. Optional: turn on two-factor sign-in under **Settings** > **Privacy and Security**. It doesn't
   affect the tool, which signs in with an app password.
3. Optional: use the project's own domain as its handle, under **Settings** > **Account** >
   **Handle** > **I have my own domain**, following Bluesky's
   [domain handle tutorial](https://bsky.social/about/blog/4-28-2023-domain-handle-tutorial).
   It needs a DNS TXT record on the domain.

**Agent:** put the handle in `skunkyard-post.toml`, without the `@`:

```toml
[bluesky]
handle = "myproject.bsky.social"
```

### Sign the tool in

1. **Person:** in Bluesky, open **Settings** > **Privacy and Security** > **App Passwords**, and
   add one named after the tool. Leave direct-message access off: the tool only posts. Copy it.
2. **Person:** in a separate terminal window, from the project's root folder, run `skunkyard-post auth bluesky` and paste the app password at the
   prompt. It's saved to the Keychain, never to a file. An agent's shell can't answer the
   prompt, and an empty answer saves nothing.

Limits: a post is 300 characters at most, and Bluesky limits how many videos an account can post
each day (video tutorial, above).

## 4. Mastodon

### Choose a server and create the account

If the project already has a Mastodon account, put its server in `skunkyard-post.toml` (below)
and skip to [Sign the tool in](#sign-the-tool-in-2) to give the tool its own access token.

Mastodon is many servers, each with its own rules. Read a server's rules before you join:
`https://<server>/about`, or the rules list at `https://<server>/api/v1/instance/rules`. Some
servers require disclosing posts made with generative AI; mastodon.social's rules say "use of
generative AI must be disclosed" (its rules list, read 2026-11-29). Some don't allow
promotional or automated accounts. Pick a server whose rules allow what the project will post.

**Person:**

1. Sign up at `https://<server>/auth/sign_up`, accept the server's rules, and click the link in
   the confirmation email.
2. Optional: turn on two-factor sign-in under **Settings** > **Account** > **Two-factor Auth**.
   It doesn't affect the tool, which uses an access token.
3. Optional: verify the project's website on the profile, following Mastodon's
   [profile verification](https://docs.joinmastodon.org/user/profile/#verification) page. Put a
   link to the profile in the head of the site's home page, such as
   `<link rel="me" href="https://mastodon.social/@handle">`. After that page is live, delete the
   profile's **Website** field, save, add it back, and save again, so the server checks it.

**Agent:** put the server's address in `skunkyard-post.toml`:

```toml
[mastodon]
server = "https://mastodon.social"
```

### Sign the tool in

1. **Person:** in Mastodon's web app, open **Settings**, then **Development** in the sidebar,
   then **New application**. Name it
   after the tool, uncheck every scope except `write:media` and `write:statuses`, and submit.
   Open the new application and copy **Your access token**. The scopes are listed on Mastodon's
   [OAuth scopes](https://docs.joinmastodon.org/api/oauth-scopes/) page.
2. **Person:** in a separate terminal window, from the project's root folder, run `skunkyard-post auth mastodon` and paste the token at the prompt.
   It's saved to the Keychain, never to a file.

Limits: mastodon.social allows 500 characters a post. Other servers set their own limit, shown
at `https://<server>/api/v2/instance` as `configuration.statuses.max_characters`; version 1
checks against 500.

## 5. Check the setup

**Agent:**

1. Copy [`template-post.md`](template-post.md) to the project, fill it in with a real video, and
   leave it at `Approved: no`.
2. Run `skunkyard-post check <post file>`. Each network you set up says "would post"; any other
   says "not signed in". Fix anything else it reports.
3. **Person:** read the post file and change it to `Approved: yes` when it's right.
4. Optional, to try a network before the real post: copy the post file, before any `send`, to a
   name like `test-post.md`, and run `skunkyard-post send test-post.md --network youtube
   --privacy unlisted`. Don't test with the real post file: its "Where it went" table records the
   test, so a later `send` skips YouTube, and the unlisted test stays the only upload. Delete the
   test video in YouTube Studio afterward.
5. Run `skunkyard-post send <post file>`.

## 6. Post from a scheduled job

A scheduled job, such as cron, runs outside your login session and can't read the Keychain:
`check` says every network is "not signed in". Give the job a sign-in file instead.

1. **Person:** sign in to each network as above, in your own terminal on the Mac.
2. **Agent:** from the project's root folder, copy the sign-ins to a file outside the project,
   so it can never be committed:

   ```sh
   skunkyard-post auth export ~/.config/myproject/skunkyard-post.env
   ```

   The file holds one `name=value` line per sign-in and is readable only by you (mode 600).
   Anyone who can read it can post as the project, so keep it out of git, backups you share, and
   chat.
3. **Agent:** in the job, set `SKUNKYARD_POST_ENV_FILE` to the file's path, and use full paths,
   since cron's `PATH` is short. For example, a crontab line that sends a post every day at 15:00:

   ```sh
   0 15 * * * cd /path/to/project && SKUNKYARD_POST_ENV_FILE=$HOME/.config/myproject/skunkyard-post.env $HOME/.local/bin/skunkyard-post send posts/today.md >> /tmp/skunkyard-post.log 2>&1
   ```

   With the variable set, skunkyard-post reads only the file, never the Keychain, and refuses a
   file anyone else can read. When YouTube refreshes its sign-in, the new one is written back to
   the file.
4. Each post file still needs `Approved: yes` before `send` posts it.

Two things cron does on a Mac: it skips a run while the Mac is asleep and doesn't make it up
later, so keep the Mac awake at the scheduled time; and it can't read a project in Documents,
Desktop, or Downloads unless it has Full Disk Access (System Settings > Privacy & Security), so
keep the project elsewhere.

The file works on any machine that runs the job; the sign-ins start on a Mac, because `auth`
saves them to the Keychain. After you sign in again, for example when Google asks, run `auth
export` again.

If something fails, report it at https://github.com/skunkyard/skunkyard/issues with the version,
the network, the command, and the error, with any keys or tokens removed.

## 7. X (optional, paid)

X charges for each post, so it's off until a project signs in to it. X's
[pricing page](https://docs.x.com/x-api/getting-started/pricing), checked 2026-12-12: "Post:
Create" costs "$0.015 per request", and "Post: Create (with URL)" costs "$0.200 per request".
A video upload is billed as another post, so a video post costs about $0.03. The tool refuses X
copy with a link (see the README).

### If the account already has an app

Create a new app for skunkyard-post, and leave the existing one alone. An app made before
December 1, 2026 may use OAuth 1.0a with four static keys; a new app keeps those keys and
whatever uses them working, since nothing about the old app changes. Skunk Yard did the same
on 2026-12-12. Whether adding OAuth 2.0 settings to an old app changes its keys isn't something
we've tested.

### Create the app

**Person,** in the [Developer Console](https://console.x.com), signed in with the project's X
account. X's [Apps](https://docs.x.com/fundamentals/developer-apps) page describes the console.
The labels in quotes are the ones X showed on 2026-12-12; tell us if yours differ.

1. Click **Create App**. Give it a name that says what it's for, such as "Skunk Yard Video
   Posting", and a description and use case. For the use case, describe posting your own content
   to your own account, for example: "We use the X API only to post our own content to our own
   X account: when we publish, our tool uploads a short video and creates one post. A person
   approves every post. We don't read, collect, or store other users' data, and we don't follow,
   like, reply, or send messages." (These three labels weren't recorded; check them.)
2. Open the app's **Authentication settings** and fill in the form:

   | Field, as X labels it | What to enter |
   |---|---|
   | "App permissions" | **Read and write**, not "Read" (the tool posts and uploads video) and not "Read and write and Direct message" (it never reads or sends messages). X notes these apply only to OAuth 1.0a, which apps created on or after December 1, 2026 don't have; the OAuth 2.0 scopes come at sign-in. |
   | "Request email from users" | off: the tool never reads email, and turning it on requires the two policy URLs below |
   | "Type of app" | **Native app** ("Public client"), not "Web app, automated app or bot" ("Confidential client"). The tool runs on your machine, where a secret can't be kept safe, so it signs in without one; a confidential client would need a Client Secret pasted into `auth x` and kept with the sign-in, for no gain. |
   | "Callback URI / redirect URL" | `http://127.0.0.1:8735/callback`, exactly |
   | "Website URL" | the project's website, such as `https://skunkyard.com` |
   | "Organization name", "Organization URL" | up to you: the project's name and website, or blank; the tool doesn't use them |
   | "Terms of Service", "Privacy Policy" | up to you: the project's pages if it has them, or blank; X requires them only to request email |

   Save. Proof: the form saves without an error.
3. Open the app's **Keys and tokens** page and copy the **OAuth 2.0 Client ID**; it stays on
   that page. X may show the other values only once: when Skunk Yard set up its app, the
   consumer key and its secret disappeared after leaving the page. The tool uses none of them
   (the consumer key, its secret, the bearer token), but save them in a password manager before
   you leave. Then sign the tool in at once, below, while the page is open.
   Proof: you have a Client ID, a long string of letters and numbers.

### Sign the tool in

1. **Person:** in your own terminal, from the project's root folder, run `skunkyard-post auth x`
   and paste the Client ID. Press Enter at the secret prompt for a Native App.
2. **Person:** X's sign-in opens in the browser. Pick the project's account and approve. The
   tool asks for these scopes: `tweet.read tweet.write users.read media.write offline.access`.
   `offline.access` keeps the sign-in working after the first two hours.
3. The terminal prints `Signed in to X. Saved as <prefix>-x.`, and the browser says "the X
   sign-in is done". Proof: both messages.

### Buy credits

**Person:** after the sign-in, buy credits in the Developer Console; X charges each post against
them. With none left, a post fails: projecttd got HTTP 402, "credits depleted", on 2026-12-12. The
pricing page says new accounts get "$20 in free X API credits when you save your first eligible
payment card", so an account that has already saved a card doesn't get it again. projecttd found
on 2026-12-13 that a card already saved on another X developer account didn't get the $20 either,
so give each account its own card to get it. The page also mentions a matched first auto-recharge,
up to $50. (The billing page's label wasn't recorded; check it.) Proof: the console shows a credit
balance above zero.

For a scheduled job, run `auth export` now, so the file has the X sign-in too.

X replaces the sign-in's refresh token each time it refreshes, about every two hours of use, and
the old one stops working. After an export, the Keychain and the file each hold a copy, and the
first to refresh breaks the other. So post to X from one place: the scheduled job or the Mac.
If you post from the Mac after an export, run `auth x` and `auth export` again.

### Check it

Give the post file an `**X:**` block without a link, then run `skunkyard-post check <post file>`:
X says "would post", or names the problem. A post's link is `https://x.com/i/status/<id>`.
