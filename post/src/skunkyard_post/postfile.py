"""Read and update a post file. The format is in template-post.md."""

import re
import sys
from pathlib import Path


def is_approved(text):
    return re.search(r"^Approved: yes\b", text, re.MULTILINE | re.IGNORECASE) is not None


def listed(text, network):
    """True when the 'Where it went' table already has a row for this network."""
    return re.search(rf"^\| {re.escape(network)} \|", text, re.MULTILINE) is not None


def blockquote_after(text, label):
    """The quoted copy under a bold label such as **Long (...):**, without the > marks."""
    match = re.search(rf"^\*\*{re.escape(label)}[^\n]*\*\*\n+((?:>.*\n?)+)", text, re.MULTILINE)
    if not match:
        sys.exit(f"The post file has no **{label} ...** copy block.")
    lines = [line[1:].strip() for line in match.group(1).splitlines()]
    return "\n".join(lines).strip()


def short_copy(text, network=None):
    """The network's own copy block (**Bluesky:**, **Mastodon:**, or **X:**) if the file has one,
    else the Short copy."""
    if network and re.search(rf"^\*\*{network}[^\n]*\*\*\n+>", text, re.MULTILINE):
        return blockquote_after(text, network)
    return blockquote_after(text, "Short")


def video_line(text, vertical):
    """The .mp4 path on the '- Asset:' (wide) or '- Vertical cut:' line, or None."""
    label = "Vertical cut" if vertical else "Asset"
    match = re.search(rf"^- {label}: .*?`([^`]+\.mp4)`", text, re.MULTILINE)
    return match and match.group(1)


def video_path(text, root, vertical):
    """The wide or vertical cut's file, relative to root."""
    if not (path := video_line(text, vertical)):
        label = "Vertical cut" if vertical else "Asset"
        sys.exit(f"The post file has no '- {label}:' line with an .mp4 path.")
    return Path(root) / path


def altered_or_synthetic(text):
    """True when the post file says '- Altered or synthetic: yes' (YouTube's disclosure)."""
    line = re.search(r"^- Altered or synthetic: yes\b", text, re.MULTILINE | re.IGNORECASE)
    return line is not None


def youtube_title(text):
    title = re.search(r"^- YouTube title: (.+)$", text, re.MULTILINE) or re.search(
        r"^# (.+)$", text, re.MULTILINE
    )
    if not title:
        sys.exit("The post file has no '- YouTube title:' line and no '# ' heading.")
    return title.group(1).strip()


def record(text, network, url, today):
    """Add a row to the post file's 'Where it went' table."""
    row = f"| {network} | {today} | {url} |"
    table = re.search(
        r"(^## Where it went\n\n\|.*\|\n\|[-| ]+\|\n(?:\|.*\|\n?)*)", text, re.MULTILINE
    )
    if not table:
        sys.exit("The post file has no '## Where it went' table.")
    block = table.group(1).rstrip("\n") + "\n" + row + "\n"
    return text[: table.start()] + block + text[table.end() :]


def load_approved(path):
    """The post file's text, or exit when it isn't approved."""
    text = Path(path).read_text()
    if not is_approved(text):
        sys.exit(f"{path} isn't approved. Only a person sets 'Approved: yes'.")
    return text
