"""Upload to YouTube, as a regular video or a Short.

An External OAuth app shows "Google hasn't verified this app" at each sign-in until Google
verifies it; click Advanced, then the link to continue. A Personal mode app doesn't (SETUP.md).

The OAuth client and the sign-in token live in the macOS Keychain, as <prefix>-youtube-client
and <prefix>-youtube; nothing is written to disk. A caption file beside the video
(<video>.srt) is added as the English captions.
"""

import datetime
import json
import sys
import time
from pathlib import Path

from . import postfile
from .settings import keychain_get, keychain_set

# captions.insert needs youtube.force-ssl
# (developers.google.com/youtube/v3/docs/captions/insert).
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]


def network(vertical):
    return "YouTube Shorts" if vertical else "YouTube"


def metadata(text, root, vertical):
    """Title, description, and video file for YouTube, from the post file."""
    description = postfile.blockquote_after(text, "Video networks" if vertical else "Long")
    return postfile.youtube_title(text), description, postfile.video_path(text, root, vertical)


def auth(settings, client_file):
    from google_auth_oauthlib.flow import InstalledAppFlow

    client_item = settings.item("youtube-client")
    client = (
        Path(client_file).expanduser().read_text()
        if client_file
        else keychain_get(client_item, "youtube <client.json>")
    )
    flow = InstalledAppFlow.from_client_config(json.loads(client), SCOPES)
    # prompt="consent" shows the full consent screen on every sign-in, not only the first
    # (developers.google.com/identity/openid-connect/openid-connect, "Prompting re-consent").
    credentials = flow.run_local_server(port=0, prompt="consent")
    keychain_set(client_item, client)
    keychain_set(settings.item("youtube"), credentials.to_json())
    print(
        "Signed in to YouTube. Saved to the Keychain."
        + (f" You can delete {client_file}." if client_file else "")
    )


def add_captions(youtube, video_id, captions):
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    body = {"snippet": {"videoId": video_id, "language": "en", "name": "English"}}
    # A video still processing refuses captions with a 403; the same call works once it's done.
    for attempt in range(10):
        try:
            youtube.captions().insert(
                part="snippet",
                body=body,
                media_body=MediaFileUpload(str(captions), mimetype="application/octet-stream"),
            ).execute()
            print(f"Added captions from {captions.name}.")
            return
        except HttpError as error:
            if error.status_code != 403 or attempt == 9:
                print(
                    f"Captions failed ({error.status_code}); add {captions.name} in YouTube Studio."
                )
                return
            time.sleep(30)


def upload(post_path, settings, vertical=False, privacy="public"):
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    post = Path(post_path)
    text = postfile.load_approved(post)
    name = network(vertical)
    if postfile.listed(text, name):
        sys.exit(f"{post} already lists a {name} post.")
    title, description, video = metadata(text, settings.root, vertical)

    token_item = settings.item("youtube")
    credentials = Credentials.from_authorized_user_info(
        json.loads(keychain_get(token_item, "youtube <client.json>"))
    )
    if not set(SCOPES) <= set(credentials.scopes or []):
        sys.exit("The saved YouTube sign-in lacks a permission. Run: skunkyard-post auth youtube")
    if not credentials.valid:
        try:
            credentials.refresh(Request())
        except RefreshError:
            # Google's reasons include revoked access and six months unused; a person must sign in.
            sys.exit("Google refused the saved sign-in. Run: skunkyard-post auth youtube")
        keychain_set(token_item, credentials.to_json())
    youtube = build("youtube", "v3", credentials=credentials)
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "categoryId": settings.youtube_category,
        },
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
    }
    if postfile.altered_or_synthetic(text):
        # YouTube's "realistic Altered or Synthetic content" disclosure (videos resource,
        # status.containsSyntheticMedia); YouTube then labels the video for viewers.
        body["status"]["containsSyntheticMedia"] = True
    request = youtube.videos().insert(
        part="snippet,status", body=body, media_body=MediaFileUpload(str(video), resumable=True)
    )
    response = None
    while response is None:
        _, response = request.next_chunk()
    url = f"https://youtu.be/{response['id']}"
    post.write_text(postfile.record(text, name, url, datetime.date.today().isoformat()))
    print(f"{name}: uploaded {video.name}: {url}")
    captions = video.with_suffix(".srt")
    if not captions.exists() and vertical:
        captions = video.with_name(video.name.replace("-vertical", "")).with_suffix(".srt")
    if captions.exists():
        add_captions(youtube, response["id"], captions)
    return url
