"""skunkyard-post: post an approved post file to YouTube, Bluesky, Mastodon, and X."""

import argparse
import getpass
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from . import __version__, bluesky, mastodon, postfile, settings, x, youtube

NETWORKS = ["youtube", "youtube-shorts", "mastodon", "bluesky", "x"]


@dataclass
class Job:
    key: str  # the --network name
    name: str  # the name in the post file's 'Where it went' table
    item: str  # the Keychain item that shows the project signed in
    vertical: bool
    text_only: bool


def plan(text, config, text_only=False, only=None):
    """What send posts, in order: the default routing of the /post/ page.

    The wide cut goes to YouTube, Mastodon, and X. The vertical cut goes to YouTube Shorts and
    Bluesky; with no vertical cut, Bluesky gets the wide cut and YouTube Shorts is skipped.
    --text posts the Short copy alone to Mastodon, Bluesky, and X.
    """
    vertical = postfile.video_line(text, vertical=True) is not None
    jobs = []
    if not text_only:
        jobs.append(Job("youtube", "YouTube", config.item("youtube"), False, False))
        if vertical:
            shorts = Job("youtube-shorts", "YouTube Shorts", config.item("youtube"), True, False)
            jobs.append(shorts)
    jobs.append(Job("mastodon", "Mastodon", config.item("mastodon"), False, text_only))
    jobs.append(Job("bluesky", "Bluesky", config.item("bluesky"), vertical, text_only))
    jobs.append(Job("x", "X", config.item("x"), False, text_only))
    # A '- <network>: ...' line in the post file wins over --text for that network.
    for job in list(jobs):
        words = postfile.choices(text, job.name)
        if words is None:
            continue
        if "skip" in words:
            jobs.remove(job)
            if only == job.key:
                sys.exit(f"The post file's '- {job.name}: skip' line leaves {job.name} out.")
        elif job.key.startswith("youtube"):
            if words & {"text", "wide", "vertical"}:
                sys.exit(f"The '- {job.name}:' line can say only video or skip; {job.name} "
                         "posts its own cut.")
        else:
            if words & {"video", "text", "wide", "vertical"}:
                job.text_only = "text" in words
            if words & {"wide", "vertical"}:
                if "vertical" in words and not vertical:
                    sys.exit(f"The '- {job.name}: vertical' line needs a '- Vertical cut:' line.")
                job.vertical = "vertical" in words
    return [job for job in jobs if not only or job.key == only]


def run(job, post_path, config, privacy):
    if job.key.startswith("youtube"):
        return youtube.upload(post_path, config, vertical=job.vertical, privacy=privacy)
    module = {"mastodon": mastodon, "bluesky": bluesky, "x": x}[job.key]
    return module.post(post_path, config, vertical=job.vertical, text_only=job.text_only)


def problem(job, text, config):
    """Why this job can't post, or None."""
    if postfile.listed(text, job.name):
        return "already posted"
    if not settings.keychain_has(job.item):
        return f"not signed in; run: skunkyard-post auth {job.key.removesuffix('-shorts')}"
    # Checked after the sign-in, so a network the project doesn't use is skipped, not failed.
    if job.key == "bluesky" and not config.bluesky_handle:
        return "skunkyard-post.toml has no [bluesky] handle"
    if job.key == "mastodon" and not config.mastodon_server:
        return "skunkyard-post.toml has no [mastodon] server"
    try:
        if job.key.startswith("youtube"):
            youtube.metadata(text, config.root, job.vertical)
        else:
            copy = postfile.short_copy(text, job.name)
            if job.key == "x":
                if why := x.copy_problem(copy):
                    return why
            else:
                limit = mastodon.MAX_CHARS if job.key == "mastodon" else bluesky.MAX_CHARS
                if len(copy) > limit:
                    return f"the Short copy is {len(copy)} characters; the limit is {limit}"
            if why := postfile.link_problem(text, job.name, copy):
                return why
        if not job.text_only:
            video = postfile.video_path(text, config.root, job.vertical)
            if not video.is_file():
                return f"no video file at {video}"
    except SystemExit as error:
        return str(error)
    return None


def check(args):
    config = settings.find(Path(args.post_file).parent)
    text = Path(args.post_file).read_text()
    print(f"{args.post_file}: {'approved' if postfile.is_approved(text) else 'NOT approved'}")
    jobs = plan(text, config, args.text, args.network)
    if not jobs:
        print("  Nothing to post: that network doesn't apply to this post file.")
    for name in ("YouTube", "YouTube Shorts", "Mastodon", "Bluesky", "X"):
        if postfile.choices(text, name) == {"skip"} and not args.network:
            print(f"  {name}: skip, the post file's line says skip")
    for job in jobs:
        what = "text" if job.text_only else ("vertical cut" if job.vertical else "wide cut")
        reason = problem(job, text, config)
        if not reason and job.key.startswith("youtube") and postfile.altered_or_synthetic(text):
            what += ", marked as altered or synthetic"
        if not reason and not job.key.startswith("youtube"):
            if postfile.LINK.search(postfile.short_copy(text, job.name)):
                what += ", with a link"
            if job.key == "x":
                link = "with a link" in what
                what += f", about ${x.cost(not job.text_only, link):.3f} on X"
        print(f"  {job.name}: {'skip, ' + reason if reason else 'would post the ' + what}")


def send(args):
    config = settings.find(Path(args.post_file).parent)
    text = postfile.load_approved(args.post_file)
    failed, posted, unsigned, refused = [], [], [], []
    jobs = plan(text, config, args.text, args.network)
    if not jobs:
        sys.exit("Nothing to post: that network doesn't apply to this post file.")
    for job in jobs:
        text = Path(args.post_file).read_text()  # each post adds a row to the file
        reason = problem(job, text, config)
        if reason == "already posted" or (reason or "").startswith("not signed in"):
            print(f"{job.name}: skipped, {reason}.")
            (posted if reason == "already posted" else unsigned).append(job.name)
            continue
        if reason and postfile.LINK_REFUSED in reason:
            # The post file's choice, not an error: skipped, as check says, so a scheduled run
            # that posted everywhere else still succeeds.
            print(f"{job.name}: skipped, {reason}.")
            refused.append(job.name)
            continue
        if reason:  # nothing is sent or billed
            print(f"{job.name}: failed: {reason}")
            failed.append(job.name)
            continue
        try:
            run(job, args.post_file, config, args.privacy)
            posted.append(job.name)
        except (SystemExit, Exception) as error:  # noqa: BLE001 - one failure mustn't stop the rest
            print(f"{job.name}: failed: {error}")
            failed.append(job.name)
    if failed:
        sys.exit(f"Failed: {', '.join(failed)}. Fix the cause and run send again.")
    # No network has the post because of missing sign-ins, or the one asked for isn't signed in.
    if unsigned and (not posted or args.network):
        sys.exit(f"Not posted: {', '.join(unsigned)} not signed in. Run skunkyard-post auth.")
    if refused and not posted:
        sys.exit(f"Not posted: {', '.join(refused)} copy has a link its line doesn't allow.")


def auth(args):
    config = settings.find(Path.cwd())
    # auth always reads and writes the Keychain; auth export then copies it to the file.
    os.environ.pop("SKUNKYARD_POST_ENV_FILE", None)
    if args.network == "export":
        return export(config, args.client_file)
    if args.network == "x":
        client_id = input("X app's OAuth 2.0 Client ID: ").strip()
        client_secret = getpass.getpass("Client Secret (press Enter if the app has none): ").strip()
        if not client_id:
            sys.exit("Nothing was entered, so nothing was saved. Run this in your own terminal.")
        x.auth(config, client_id, client_secret)
        return
    if args.network == "youtube":
        print('If Google shows "Google hasn\'t verified this app" (an External app Google hasn\'t')
        print("verified), click Advanced, then the link to continue.")
        youtube.auth(config, args.client_file)
        return
    prompt = "Bluesky app password: " if args.network == "bluesky" else "Mastodon access token: "
    item = config.item(args.network)
    secret = getpass.getpass(prompt).strip()
    if not secret:  # an empty item would make check report the network as signed in
        sys.exit("Nothing was entered, so nothing was saved. Run this in your own terminal.")
    settings.keychain_set(item, secret)
    print(f"Saved to the Keychain as {item}.")


def export(config, target):
    """Copies the project's Keychain sign-ins to a file a scheduled job can read."""
    if not target:
        sys.exit("Name the file: skunkyard-post auth export ~/.config/myproject/skunkyard-post.env")
    names = ["youtube", "youtube-client", "bluesky", "mastodon", "x"]
    items = {config.item(n): settings.keychain_get(config.item(n), n)
             for n in names if settings.keychain_has(config.item(n))}
    if not items:
        sys.exit("No sign-ins in the Keychain for this project. Run skunkyard-post auth first.")
    path = Path(target).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    settings.write_env(path, items)
    print(f"Wrote {len(items)} sign-ins to {path}, readable only by you. A scheduled job sets")
    print(f"SKUNKYARD_POST_ENV_FILE={path} to use them. Anyone who can read it can post as you.")


def render_script(args):
    from . import render  # imported here: it needs the render extra, which send doesn't

    render.render(args.script)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="skunkyard-post", description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    a = commands.add_parser("auth", help="sign in once per network; run in the project folder")
    a.add_argument("network", choices=["youtube", "bluesky", "mastodon", "x", "export"],
                   help="a network to sign in to, or export to copy the sign-ins to a file")
    a.add_argument("client_file", nargs="?",
                   help="youtube: the OAuth client JSON file; export: the file to write")
    a.set_defaults(func=auth)

    for name, func, text in [
        ("check", check, "show what send would post, with no network calls"),
        ("send", send, "post to every network the project has signed in to"),
    ]:
        c = commands.add_parser(name, help=text)
        c.add_argument("post_file")
        c.add_argument("--network", choices=NETWORKS, help="only this network")
        c.add_argument("--text", action="store_true", help="the Short copy alone, no video")
        # YouTube's Required Minimum Functionality: the person chooses who can see the video.
        c.add_argument("--privacy", choices=["public", "unlisted", "private"], default="public")
        c.set_defaults(func=func)

    r = commands.add_parser("render", help="make both cuts and the .srt from a video script")
    r.add_argument("script", help="the video script, a .json file; outputs go next to it")
    r.set_defaults(func=render_script)

    args = parser.parse_args(argv)
    args.func(args)
