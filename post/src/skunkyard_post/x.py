"""Post to X with an OAuth 2.0 user sign-in (Authorization Code with PKCE).

Follows X's docs at docs.x.com: the sign-in in fundamentals/authentication/oauth-2-0/
authorization-code; the chunked video upload in x-api/media/quickstart/media-upload-chunked
(initialize, append, finalize, then the status check); then POST /2/tweets with the media id.

X charges per post (docs.x.com/x-api/getting-started/pricing, checked 2026-12-12): $0.015 a
post and $0.200 a post with a URL. The X copy may hold no link, so send refuses one. Standard
library only.
"""

import base64
import datetime
import hashlib
import http.server
import json
import secrets
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
from pathlib import Path

from . import postfile
from .settings import keychain_get, keychain_set

API = "https://api.x.com"
AUTHORIZE = "https://x.com/i/oauth2/authorize"
PORT = 8735
REDIRECT = f"http://127.0.0.1:{PORT}/callback"  # register this exact address in the X app
SCOPES = "tweet.read tweet.write users.read media.write offline.access"
MAX_CHARS = 280
CHUNK = 4 * 1024 * 1024  # X's docs: keep each segment at or below 5 MB
USER_AGENT = "skunkyard-post"
# docs.x.com/x-api/getting-started/pricing, 2026-12-12. A video upload is billed as one more post
# (X's developer forum; the pricing page doesn't list it).
PRICE, PRICE_LINK = 0.015, 0.200


def cost(video, link):
    """About what one X post costs, in dollars."""
    return (PRICE_LINK if link else PRICE) + (PRICE if video else 0)


def weighted_length(copy):
    """The length X counts: most Latin, Greek, Cyrillic, and punctuation count 1; other
    characters, such as emoji and CJK, count 2 (X's counting rules, in its twitter-text config)."""
    light = ((0, 4351), (8192, 8205), (8208, 8223), (8242, 8247))
    return sum(1 if any(lo <= ord(c) <= hi for lo, hi in light) else 2 for c in copy)


def copy_problem(copy):
    """Why this X copy can't post for its length, or None. Links are checked by the caller."""
    if (length := weighted_length(copy)) > MAX_CHARS:
        return f"the X copy counts {length} characters on X; the limit is {MAX_CHARS}"
    return None


def call(method, path, token, body=None, content_type="application/json"):
    """The JSON reply to an X API request. Exits on an HTTP error."""
    headers = {"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT}
    if body is not None:
        headers["Content-Type"] = content_type
        if content_type == "application/json":
            body = json.dumps(body).encode()
    req = urllib.request.Request(API + path, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            raw = response.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as error:
        sys.exit(f"X: HTTP {error.code} from {path}: {error.read().decode()[:300]}")


def _token_request(fields, client):
    """A request to X's token endpoint; a confidential client signs it with its secret."""
    headers = {"Content-Type": "application/x-www-form-urlencoded", "User-Agent": USER_AGENT}
    if client.get("client_secret"):
        pair = f"{client['client_id']}:{client['client_secret']}".encode()
        headers["Authorization"] = "Basic " + base64.b64encode(pair).decode()
    body = urllib.parse.urlencode({**fields, "client_id": client["client_id"]}).encode()
    req = urllib.request.Request(f"{API}/2/oauth2/token", data=body, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        sys.exit(f"X refused the sign-in (HTTP {error.code}): {error.read().decode()[:300]}. "
                 "Run: skunkyard-post auth x")


def _save(settings, client, reply):
    keychain_set(settings.item("x"), json.dumps({
        "client_id": client["client_id"],
        "client_secret": client.get("client_secret", ""),
        "access_token": reply["access_token"],
        # X hands out a new refresh token with each refresh; the old one stops working.
        "refresh_token": reply.get("refresh_token", client.get("refresh_token", "")),
        "expires_at": time.time() + int(reply.get("expires_in", 7200)),
    }))


def auth(settings, client_id, client_secret):
    """Signs in through the browser and saves the sign-in for this project."""
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    state = secrets.token_urlsafe(16)
    query = urllib.parse.urlencode({
        "response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT,
        "scope": SCOPES, "state": state, "code_challenge_method": "S256",
        "code_challenge": challenge.decode().rstrip("="),
    })
    got = {}

    class Callback(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            got.update(urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query))
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"skunkyard-post: the X sign-in is done. You can close this window.")

        def log_message(self, *args):
            pass

    try:
        server = http.server.HTTPServer(("127.0.0.1", PORT), Callback)
    except OSError:
        sys.exit(f"Port {PORT} is in use, and X's sign-in returns there. Close what uses it, "
                 "then try again.")
    with server:
        server.timeout = 300
        url = f"{AUTHORIZE}?{query}"
        print(f"Opening X's sign-in in the browser. If it doesn't open, visit:\n{url}")
        webbrowser.open(url)
        server.handle_request()
    if not got:
        sys.exit("No answer from X's sign-in in 5 minutes; nothing was saved. Try again.")
    if got.get("state", [""])[0] != state:
        sys.exit("The X sign-in came back without the right state; nothing was saved. Try again.")
    if "code" not in got:
        sys.exit(f"X didn't approve the sign-in: {got.get('error', ['no answer in 5 minutes'])[0]}")
    client = {"client_id": client_id, "client_secret": client_secret}
    reply = _token_request({"grant_type": "authorization_code", "code": got["code"][0],
                            "redirect_uri": REDIRECT, "code_verifier": verifier}, client)
    if "refresh_token" not in reply:
        sys.exit("X gave no refresh token; the app needs the offline.access scope.")
    _save(settings, client, reply)
    print(f"Signed in to X. Saved as {settings.item('x')}.")


def access_token(settings):
    """A current access token, refreshed (and saved) when the old one has expired."""
    saved = json.loads(keychain_get(settings.item("x"), "x"))
    if saved.get("expires_at", 0) > time.time() + 60:
        return saved["access_token"]
    reply = _token_request({"grant_type": "refresh_token", "refresh_token": saved["refresh_token"]},
                           saved)
    _save(settings, {**saved}, reply)
    return reply["access_token"]


def multipart(fields, file_field, data):
    """A multipart/form-data body with text fields and one binary field."""
    boundary = uuid.uuid4().hex
    parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
             for k, v in fields.items()]
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; '
                 f'filename="chunk"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode())
    return b"".join(parts) + data + f"\r\n--{boundary}--\r\n".encode(), boundary


# The largest videos X takes: 1920 x 1200 and 1200 x 1900, from a search result quoting X's help
# center (help.x.com refused a fetch on 2026-12-13). A bigger cut, such as a 1080 x 1920 vertical
# one, is scaled to X's recommended 1280 x 720 or 720 x 1280 before upload.
MAX_W, MAX_H = 1920, 1900


def fit(video, out):
    """The video itself if it's within X's size limits, else a copy scaled down into out."""
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height", "-of", "json", str(video)],
                           capture_output=True, text=True, check=True)
    stream = json.loads(probe.stdout)["streams"][0]
    w, h = stream["width"], stream["height"]
    if w <= MAX_W and h <= MAX_H and min(w, h) <= 1200:
        return video
    scale = "720:-2" if h > w else "-2:720"
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(video), "-vf",
                    f"scale={scale}", "-c:v", "libx264", "-crf", "20", "-c:a", "copy",
                    "-movflags", "+faststart", str(out)], check=True)
    return out


def upload(video, token):
    """The media id of an uploaded, processed video."""
    size = video.stat().st_size
    started = call("POST", "/2/media/upload/initialize", token,
                   {"media_type": "video/mp4", "total_bytes": size, "media_category": "tweet_video"})
    media_id = started["data"]["id"]
    with video.open("rb") as source:
        for index, chunk in enumerate(iter(lambda: source.read(CHUNK), b"")):
            body, boundary = multipart({"segment_index": index}, "media", chunk)
            call("POST", f"/2/media/upload/{media_id}/append", token, body,
                 f"multipart/form-data; boundary={boundary}")
    info = call("POST", f"/2/media/upload/{media_id}/finalize", token)["data"].get("processing_info")
    deadline = time.time() + 10 * 60
    while info and info.get("state") not in ("succeeded", None):
        if info["state"] == "failed":
            sys.exit(f"X couldn't process the video: {info.get('error', {})}")
        if time.time() > deadline:
            sys.exit("X took over 10 minutes to process the video.")
        time.sleep(info.get("check_after_secs", 3))
        status = call("GET", f"/2/media/upload?command=STATUS&media_id={media_id}", token)
        info = status["data"].get("processing_info")
    return media_id


def post(post_path, settings, vertical=False, text_only=False):
    path = Path(post_path)
    text = postfile.load_approved(path)
    if postfile.listed(text, "X"):
        sys.exit(f"{path} already lists an X post.")
    copy = postfile.short_copy(text, "X")
    if problem := copy_problem(copy) or postfile.link_problem(text, "X", copy):
        sys.exit(f"Not posted to X: {problem}.")
    video = None if text_only else postfile.video_path(text, settings.root, vertical)
    token = access_token(settings)
    body = {"text": copy}
    if video:
        with tempfile.TemporaryDirectory() as tmp:
            body["media"] = {"media_ids": [upload(fit(video, Path(tmp) / video.name), token)]}
    posted = call("POST", "/2/tweets", token, body)["data"]
    url = f"https://x.com/i/status/{posted['id']}"
    path.write_text(postfile.record(text, "X", url, datetime.date.today().isoformat()))
    print(f"X: posted {video.name if video else 'text'}: {url}")
    return url
