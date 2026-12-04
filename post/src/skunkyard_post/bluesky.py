"""Post to Bluesky with an app password (Settings > Privacy and Security > App Passwords).

The upload follows Bluesky's video tutorial (github.com/bluesky-social/bsky-docs,
docs/tutorials/video.mdx): send the file to the video service, wait for its blob, then post.
Standard library only, plus ffprobe for the video's size.
"""

import datetime
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import postfile
from .settings import keychain_get

ENTRYWAY = "https://bsky.social"
VIDEO_SERVICE = "https://video.bsky.app"
MAX_CHARS = 300  # shortcut: counts code points; Bluesky counts graphemes, so emoji may differ
URL = re.compile(r"https?://[^\s\])>]+")
USER_AGENT = "skunkyard-post"


def request(url, data=None, token=None, content_type="application/json"):
    headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if data is not None:
        headers["Content-Type"] = content_type
        if content_type == "application/json":
            data = json.dumps(data).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers)) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as error:
        body = error.read().decode(errors="replace")
        try:
            return {"httpError": error.code, **json.loads(body)}
        except json.JSONDecodeError:
            sys.exit(f"Bluesky: HTTP {error.code} from {url}: {body[:300]}")


def link_facets(text):
    """Links as facets. AT Protocol counts UTF-8 bytes, not characters."""
    facets = []
    for match in URL.finditer(text):
        url = match.group(0).rstrip(".,;:!?")
        start = len(text[: match.start()].encode())
        end = start + len(url.encode())
        facets.append(
            {
                "index": {"byteStart": start, "byteEnd": end},
                "features": [{"$type": "app.bsky.richtext.facet#link", "uri": url}],
            }
        )
    return facets


def aspect_ratio(video):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "json", str(video)],
        capture_output=True,
        text=True,
        check=True,
    )
    stream = json.loads(out.stdout)["streams"][0]
    return {"width": stream["width"], "height": stream["height"]}


def upload_video(session, pds, video):
    """Send the video to Bluesky's video service and wait for its blob."""
    service = request(
        f"{pds}/xrpc/com.atproto.server.getServiceAuth?"
        + urllib.parse.urlencode(
            {
                "aud": f"did:web:{urllib.parse.urlparse(pds).hostname}",
                "lxm": "com.atproto.repo.uploadBlob",
                "exp": int(time.time()) + 30 * 60,
            }
        ),
        token=session["accessJwt"],
    )
    if "token" not in service:
        sys.exit(f"Bluesky refused a service token: {service}")
    query = urllib.parse.urlencode({"did": session["did"], "name": video.name})
    job = request(
        f"{VIDEO_SERVICE}/xrpc/app.bsky.video.uploadVideo?{query}",
        data=video.read_bytes(),
        token=service["token"],
        content_type="video/mp4",
    )
    # The lexicon wraps the status in jobStatus; the tutorial reads it bare. Accept both.
    status = job.get("jobStatus", job)
    deadline = time.time() + 10 * 60
    while not status.get("blob"):
        if status.get("state") == "JOB_STATE_FAILED" or "jobId" not in status:
            sys.exit(f"Bluesky's video service failed: {job}")
        if time.time() > deadline:
            sys.exit("Bluesky's video service took over 10 minutes.")
        time.sleep(2)
        job = request(f"{VIDEO_SERVICE}/xrpc/app.bsky.video.getJobStatus?jobId={status['jobId']}")
        # An already-processed video comes back as an error that still carries the blob.
        status = job.get("jobStatus", job)
    return status["blob"]


def post(post_path, settings, vertical=False, text_only=False):
    path = Path(post_path)
    text = postfile.load_approved(path)
    if postfile.listed(text, "Bluesky"):
        sys.exit(f"{path} already lists a Bluesky post.")
    if not settings.bluesky_handle:
        sys.exit("skunkyard-post.toml has no [bluesky] handle.")
    body = postfile.short_copy(text, "Bluesky")
    if len(body) > MAX_CHARS:
        sys.exit(f"The Short copy is {len(body)} characters; Bluesky allows {MAX_CHARS}.")
    video = None if text_only else postfile.video_path(text, settings.root, vertical)

    session = request(
        f"{ENTRYWAY}/xrpc/com.atproto.server.createSession",
        {
            "identifier": settings.bluesky_handle,
            "password": keychain_get(settings.item("bluesky"), "bluesky"),
        },
    )
    if "accessJwt" not in session:
        sys.exit(f"Bluesky refused the app password: {session.get('message', session)}")
    pds = next(
        s["serviceEndpoint"] for s in session["didDoc"]["service"] if s["id"] == "#atproto_pds"
    )
    now = datetime.datetime.now(datetime.UTC).isoformat().replace("+00:00", "Z")
    entry = {"$type": "app.bsky.feed.post", "text": body, "langs": ["en"], "createdAt": now}
    if video:
        entry["embed"] = {
            "$type": "app.bsky.embed.video",
            "video": upload_video(session, pds, video),
            "aspectRatio": aspect_ratio(video),
        }
    if facets := link_facets(body):
        entry["facets"] = facets
    result = request(
        f"{pds}/xrpc/com.atproto.repo.createRecord",
        {"repo": session["did"], "collection": "app.bsky.feed.post", "record": entry},
        token=session["accessJwt"],
    )
    if "uri" not in result:
        sys.exit(f"Bluesky refused the post: {result}")
    handle = settings.bluesky_handle
    url = f"https://bsky.app/profile/{handle}/post/{result['uri'].rsplit('/', 1)[-1]}"
    path.write_text(postfile.record(text, "Bluesky", url, datetime.date.today().isoformat()))
    print(f"Bluesky: posted {video.name if video else 'text'}: {url}")
    return url
