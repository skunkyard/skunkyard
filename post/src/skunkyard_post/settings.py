"""A project's settings, from skunkyard-post.toml in the project root."""

import subprocess
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

FILE = "skunkyard-post.toml"


@dataclass
class Settings:
    root: Path  # video paths in post files are relative to this folder
    keychain_prefix: str
    bluesky_handle: str = ""
    mastodon_server: str = ""
    youtube_category: str = "28"  # Science & Technology

    def item(self, name):
        """The Keychain item name for this project, such as myproject-bluesky."""
        return f"{self.keychain_prefix}-{name}"


def find(start):
    """Settings from the nearest skunkyard-post.toml at or above start."""
    start = Path(start).resolve()
    for folder in [start, *start.parents]:
        if (folder / FILE).is_file():
            data = tomllib.loads((folder / FILE).read_text())
            break
    else:
        sys.exit(f"No {FILE} in {start} or above it. Copy skunkyard-post.example.toml there.")
    if not data.get("keychain_prefix"):
        sys.exit(f"{folder / FILE} needs keychain_prefix, such as keychain_prefix = \"myproject\".")
    return Settings(
        root=folder,
        keychain_prefix=data["keychain_prefix"],
        bluesky_handle=data.get("bluesky", {}).get("handle", ""),
        mastodon_server=data.get("mastodon", {}).get("server", "").rstrip("/"),
        youtube_category=str(data.get("youtube", {}).get("category", "28")),
    )


def keychain_get(item, hint):
    result = subprocess.run(
        ["security", "find-generic-password", "-s", item, "-w"],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        sys.exit(f"No Keychain item {item}. Run: skunkyard-post auth {hint}")
    return result.stdout.strip()


def keychain_has(item):
    result = subprocess.run(
        ["security", "find-generic-password", "-s", item],
        check=False,
        capture_output=True,
        text=True,
    )
    return result.returncode == 0


def keychain_set(item, value):
    # shortcut: the value is a command-line argument, visible to this user's processes
    # for an instant; use a Keychain library if this ever runs on a shared machine.
    subprocess.run(
        ["security", "add-generic-password", "-U", "-s", item, "-a", "token", "-w", value],
        check=True,
    )
