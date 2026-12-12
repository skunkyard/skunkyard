"""A project's settings, from skunkyard-post.toml in the project root, and its sign-ins.

Sign-ins live in the macOS Keychain. A scheduled job can't read the Keychain (cron runs outside
the login session), so when SKUNKYARD_POST_ENV_FILE names a file, the sign-ins come from that
file instead: one `item=value` line each, written by `skunkyard-post auth export`.
"""

import json
import os
import stat
import subprocess
import sys
import tempfile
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


def env_file():
    """The sign-in file SKUNKYARD_POST_ENV_FILE names, or None; exits if anyone else can read it."""
    name = os.environ.get("SKUNKYARD_POST_ENV_FILE")
    if not name:
        return None
    path = Path(name).expanduser()
    if not path.is_file():
        sys.exit(f"SKUNKYARD_POST_ENV_FILE names {path}, which isn't a file.")
    info = path.stat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        sys.exit(f"{path} must belong to you and be readable by no one else: chmod 600 {path}")
    return path


def read_env(path):
    return dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)


def write_env(path, items):
    """Writes the items to path at mode 600, replacing it whole so a crash can't leave half."""
    # mkstemp makes a new file at mode 600 with a unique name, and never through a symlink.
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w") as out:
            out.write("".join(f"{k}={one_line(v)}\n" for k, v in items.items()))
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def one_line(value):
    """The value on one line: a multi-line JSON value, such as the OAuth client file, compacted."""
    if "\n" in value:
        value = json.dumps(json.loads(value), separators=(",", ":"))
    return value


def security(*args):
    """Runs macOS's security command; exits where there's none, such as on Linux."""
    try:
        return subprocess.run(["security", *args], check=False, capture_output=True, text=True)
    except FileNotFoundError:
        sys.exit("This machine has no macOS Keychain. Run auth and auth export on the Mac, then "
                 "set SKUNKYARD_POST_ENV_FILE to the exported file here.")


def keychain_get(item, hint):
    if path := env_file():
        if not (value := read_env(path).get(item)):
            sys.exit(f"No {item} in {path}. Run skunkyard-post auth {hint}, then auth export.")
        return value
    result = security("find-generic-password", "-s", item, "-w")
    if result.returncode:
        sys.exit(f"No Keychain item {item}. Run: skunkyard-post auth {hint}")
    return result.stdout.strip()


def keychain_has(item):
    if path := env_file():
        return bool(read_env(path).get(item))
    return security("find-generic-password", "-s", item).returncode == 0


def keychain_set(item, value):
    if path := env_file():  # YouTube's refreshed sign-in goes back where it came from
        write_env(path, {**read_env(path), item: value})
        return
    # shortcut: the value is a command-line argument, visible to this user's processes
    # for an instant; use a Keychain library if this ever runs on a shared machine.
    if security("add-generic-password", "-U", "-s", item, "-a", "token", "-w", value).returncode:
        sys.exit(f"The Keychain refused to save {item}.")
