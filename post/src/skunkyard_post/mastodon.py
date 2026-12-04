"""Post to Mastodon with an access token (Settings > Development > New application, with only
the write:media and write:statuses scopes).

The upload follows Mastodon's docs (github.com/mastodon/documentation, methods/media.md and
methods/statuses.md): POST /api/v2/media, poll GET /api/v1/media/:id until the video is
processed, then POST /api/v1/statuses with its id. Standard library only.
"""

import datetime
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from . import postfile
from .settings import keychain_get

MAX_CHARS = 500  # shortcut: mastodon.social's limit; read the server's configuration if it differs
USER_AGENT = "skunkyard-post"


def call(server, path, token, body=None, content_type="application/json", headers=None):
    """Returns (HTTP status, JSON). Exits on an HTTP error."""
    sent = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
        **(headers or {}),
    }
    if body is not None:
        sent["Content-Type"] = content_type
        if content_type == "application/json":
            body = json.dumps(body).encode()
    req = urllib.request.Request(server + path, data=body, headers=sent)
    try:
        with urllib.request.urlopen(req) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        sys.exit(f"Mastodon: HTTP {error.code} from {path}: {error.read().decode()[:300]}")


def multipart(field, path, mime):
    boundary = uuid.uuid4().hex
    head = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; '
        f'filename="{path.name}"\r\nContent-Type: {mime}\r\n\r\n'
    ).encode()
    return head + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode(), boundary


def post(post_path, settings, vertical=False, text_only=False):
    path = Path(post_path)
    text = postfile.load_approved(path)
    if postfile.listed(text, "Mastodon"):
        sys.exit(f"{path} already lists a Mastodon post.")
    server = settings.mastodon_server
    if not server:
        sys.exit("skunkyard-post.toml has no [mastodon] server.")
    body = postfile.short_copy(text, "Mastodon")
    if len(body) > MAX_CHARS:
        sys.exit(f"The Short copy is {len(body)} characters; Mastodon allows {MAX_CHARS}.")
    video = None if text_only else postfile.video_path(text, settings.root, vertical)
    token = keychain_get(settings.item("mastodon"), "mastodon")

    media_ids = []
    if video:
        data, boundary = multipart("file", video, "video/mp4")
        _, media = call(
            server, "/api/v2/media", token, data, f"multipart/form-data; boundary={boundary}"
        )
        deadline = time.time() + 10 * 60
        while not media.get("url"):  # 202 and 206 mean still processing; url is null until done
            if time.time() > deadline:
                sys.exit("Mastodon took over 10 minutes to process the video.")
            time.sleep(3)
            _, media = call(server, f"/api/v1/media/{media['id']}", token)
        media_ids = [media["id"]]

    # Idempotency-Key: a retried request can't post twice (Mastodon's statuses docs).
    _, status = call(
        server,
        "/api/v1/statuses",
        token,
        {"status": body, "media_ids": media_ids, "language": "en", "visibility": "public"},
        headers={"Idempotency-Key": f"{path.name}-mastodon"},
    )
    url = status["url"]
    path.write_text(postfile.record(text, "Mastodon", url, datetime.date.today().isoformat()))
    print(f"Mastodon: posted {video.name if video else 'text'}: {url}")
    return url
