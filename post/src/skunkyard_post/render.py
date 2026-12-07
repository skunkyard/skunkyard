"""Render a video script into the wide cut, the vertical cut, and the .srt captions.

A script is a JSON file; the format is in the README ("Make the video") and the example project.
Each slide's line is read by the Kokoro voice model, shown as a caption, and paired with a
picture: an image file, or a web page or HTML file captured with headless Chrome. The music
plays under the voice and ducks while it speaks. Outputs go next to the script:
<name>.mp4, <name>-vertical.mp4, and <name>.srt.

Needs the render extra (Kokoro, soundfile, Pillow), ffmpeg, and Chrome for page slides.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

RATE = 24000  # Kokoro's sample rate
LEAD, GAP, CREDITS = 0.3, 0.6, 4.0  # seconds before each line, after it, and for the end card
DEFAULTS = {
    "voice": "am_michael",
    "colors": {"background": "#f6efd9", "caption": "#1b1b1b", "caption_text": "#ffffff"},
    "font": "/System/Library/Fonts/Supplemental/Arial Black.ttf",
}
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
# Each cut's size, logo box, picture box, and caption box: (x0, y0, x1, y1).
LAYOUTS = {
    "wide": {"size": (1280, 720), "logo": (24, 20, 124, 84), "picture": (150, 24, 1130, 520),
             "caption": (80, 548, 1200, 696), "text": 32},
    "vertical": {"size": (1080, 1920), "logo": (40, 50, 200, 210), "picture": (40, 260, 1040, 1260),
                 "caption": (60, 1320, 1020, 1760), "text": 52},
}  # fmt: skip


def load(path):
    """The script, with defaults filled in and every file path resolved; exits on a mistake."""
    path = Path(path)
    script = {**DEFAULTS, **json.loads(path.read_text())}
    script["colors"] = {**DEFAULTS["colors"], **script.get("colors", {})}
    here = path.parent
    slides = script.get("slides") or sys.exit(f"{path}: no slides.")
    for i, slide in enumerate(slides, 1):
        if not str(slide.get("say", "")).strip():
            sys.exit(f"{path}: slide {i} has no \"say\" line.")
        if "image" in slide:
            slide["image"] = _exists(here / slide["image"], path)
        if "page" in slide and not slide["page"].startswith(("http://", "https://")):
            slide["page"] = _exists(here / slide["page"], path).resolve().as_uri()
    if "logo" in script:
        script["logo"] = _exists(here / script["logo"], path)
    script["font"] = _exists(here / script["font"], path)  # an absolute path stays as it is
    if music := script.get("music"):
        if "file" not in music:
            sys.exit(f"{path}: music needs a \"file\".")
        music["file"] = _exists(here / music["file"], path)
        level = music.setdefault("level", 0.175)
        if not 0 < level <= 1:
            sys.exit(f"{path}: music level must be above 0 and at most 1, not {level}.")
    return script


def _exists(file, script_path):
    if not file.is_file():
        sys.exit(f"{script_path}: no file at {file}.")
    return file


def timeline(lengths, credits):
    """Each line's start, each slide's length, and the total, from each line's spoken length."""
    starts, durations, t = [], [], 0.0
    for length in lengths:
        starts.append(t + LEAD)
        durations.append(LEAD + length + GAP)
        t += durations[-1]
    return starts, durations, t + (CREDITS if credits else 0)


def srt(path, lines, starts, lengths):
    def stamp(t):
        return f"{int(t // 3600):02}:{int(t % 3600 // 60):02}:{t % 60:06.3f}".replace(".", ",")

    path.write_text("\n".join(
        f"{i}\n{stamp(s)} --> {stamp(s + n)}\n{line}\n"
        for i, (line, s, n) in enumerate(zip(lines, starts, lengths, strict=True), 1)
    ))  # fmt: skip


def wrap(draw, text, font, width):
    """Words in rows no wider than width pixels."""
    rows = [""]
    for word in text.split():
        trial = f"{rows[-1]} {word}".strip()
        if draw.textlength(trial, font=font) <= width or not rows[-1]:
            rows[-1] = trial
        else:
            rows.append(word)
    return rows


def caption_rows(script, layout, caption):
    """The caption's rows in this cut, or exit when they don't fit its box."""
    from PIL import Image, ImageDraw, ImageFont

    spec = LAYOUTS[layout]
    font = ImageFont.truetype(script["font"], spec["text"])
    x0, y0, x1, y1 = spec["caption"]
    rows = wrap(ImageDraw.Draw(Image.new("RGB", (1, 1))), caption, font, x1 - x0 - 2 * spec["text"])
    if int(spec["text"] * 1.3) * len(rows) > y1 - y0 - spec["text"]:
        sys.exit(f"This caption is too long for the {layout} cut's caption box; shorten it: "
                 f"{caption[:60]}...")
    return rows


def frame(script, layout, picture, caption, out):
    """One still: background, logo, the picture fitted into its box, and the caption box."""
    from PIL import Image, ImageDraw, ImageFont

    spec, colors = LAYOUTS[layout], script["colors"]
    image = Image.new("RGB", spec["size"], colors["background"])
    if "logo" in script:
        _paste(image, Image.open(script["logo"]), spec["logo"])
    if picture:
        _paste(image, Image.open(picture), spec["picture"])
    if caption:
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype(script["font"], spec["text"])
        x0, y0, x1, y1 = spec["caption"]
        rows = caption_rows(script, layout, caption)
        line = int(spec["text"] * 1.3)
        draw.rounded_rectangle(spec["caption"], 18, fill=colors["caption"])
        top = y0 + (y1 - y0 - line * len(rows)) // 2
        for i, row in enumerate(rows):
            draw.text(((x0 + x1) // 2, top + line * i), row, font=font,
                      fill=colors["caption_text"], anchor="mt")  # fmt: skip
    image.save(out)


def credits_frame(script, layout, out):
    from PIL import Image, ImageDraw, ImageFont

    spec, colors = LAYOUTS[layout], script["colors"]
    width, height = spec["size"]
    image = Image.new("RGB", spec["size"], colors["background"])
    if "logo" in script:
        box = (width // 3, height // 8, 2 * width // 3, height // 2)
        _paste(image, Image.open(script["logo"]), box)
    draw, font = ImageDraw.Draw(image), ImageFont.truetype(script["font"], spec["text"])
    for i, line in enumerate(script["credits"]):
        draw.text((width // 2, height * 0.6 + i * spec["text"] * 1.6), line, font=font,
                  fill=colors["caption"], anchor="mt")  # fmt: skip
    image.save(out)


def _paste(image, picture, box):
    x0, y0, x1, y1 = box
    picture = picture.convert("RGBA")
    picture.thumbnail((x1 - x0, y1 - y0))
    x, y = x0 + (x1 - x0 - picture.width) // 2, y0 + (y1 - y0 - picture.height) // 2
    image.paste(picture, (x, y), picture)


def capture(url, out):
    """A 1280 × 720 screenshot of a web page or HTML file, with headless Chrome."""
    chrome = os.environ.get("CHROME", CHROME)
    try:
        subprocess.run(
            [chrome, "--headless=new", "--hide-scrollbars", "--window-size=1280,720",
             f"--screenshot={out}", url],
            check=True, capture_output=True, text=True,
        )  # fmt: skip
    except FileNotFoundError:
        sys.exit(f"No Chrome at {chrome}. Install Google Chrome, or set CHROME to its path.")
    except subprocess.CalledProcessError as error:
        sys.exit(f"Chrome couldn't capture {url}: {error.stderr.strip()[-300:]}")


def narrate(lines, voice, out):
    """One WAV per line in the Kokoro voice; returns each line's length in seconds."""
    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline

    pipeline = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
    lengths = []
    for i, line in enumerate(lines):
        audio = np.concatenate([a.numpy() for _, _, a in pipeline(line, voice=voice)])
        sf.write(out / f"say-{i}.wav", audio, RATE)
        lengths.append(len(audio) / RATE)
    return lengths


def mix(script, starts, total, voices, out, voice_end):
    """The voice track, with the music under it ducking while the voice speaks. The fade-out
    starts after the last line ends."""
    inputs = [x for v in voices for x in ("-i", str(v))]
    n = len(voices)
    graph = [f"[{i}:a]adelay={int(s * 1000)}:all=1[s{i}]" for i, s in enumerate(starts)]
    voice = "".join(f"[s{i}]" for i in range(n)) + f"amix=inputs={n}:normalize=0,apad,atrim=0:{total}"
    # Only the voice is normalized: on the whole mix, loudnorm raised the music-only parts to
    # voice level. One pass on a track that's mostly silence misses -16 LUFS, so the first run
    # measures and the second applies the gain in one linear step.
    try:
        measure = subprocess.run(["ffmpeg", "-hide_banner", *inputs, "-filter_complex",
                                  ";".join([*graph, f"{voice},loudnorm=I=-16:print_format=json"]),
                                  "-f", "null", "-"], check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as error:
        sys.exit(f"ffmpeg couldn't measure the voice: {error.stderr.strip()[-300:]}")
    start = measure.stderr.rfind("{")
    if start < 0:
        sys.exit("ffmpeg printed no loudness measurement for the voice.")
    m = json.JSONDecoder().raw_decode(measure.stderr, start)[0]
    # A silent voice measures -inf, which the second pass rejects; it has nothing to raise.
    norm = "" if m["input_i"] == "-inf" else (
        f"loudnorm=I=-16:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
        f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}"
        f":offset={m['target_offset']}:linear=true,")
    # loudnorm resamples to 192 kHz; aresample brings it back to a normal 48 kHz.
    graph.append(f"{voice},{norm}aresample=48000[voice]")
    fade = max(total - 2.5, voice_end)
    tail = f"afade=t=out:st={fade}:d={max(total - fade, 0.1)}[a]"
    if music := script.get("music"):
        inputs += ["-stream_loop", "-1", "-i", str(music["file"])]
        graph += [
            "[voice]asplit[v][key]",
            f"[{n}:a]atrim=0:{total},volume={music['level']}[bed]",
            "[bed][key]sidechaincompress=threshold=0.02:ratio=8:attack=20:release=400[ducked]",
            f"[v][ducked]amix=inputs=2:normalize=0,{tail}",
        ]
    else:
        graph.append(f"[voice]{tail}")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *inputs, "-filter_complex",
                    ";".join(graph), "-map", "[a]", "-t", f"{total}", str(out)], check=True)


def assemble(stills, durations, audio, out, listing):
    """Stills shown for their durations, with the audio, as an H.264 and AAC MP4."""
    entries = [f"file '{s}'\nduration {d:.3f}" for s, d in zip(stills, durations, strict=True)]
    # The concat demuxer drops the last entry's duration unless the last file comes again.
    listing.write_text("\n".join([*entries, f"file '{stills[-1]}'"]) + "\n")
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
         "-i", str(audio), "-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-crf", "18",
         "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)],
        check=True,
    )  # fmt: skip


def render(script_path):
    import shutil

    if not shutil.which("ffmpeg"):
        sys.exit("No ffmpeg on this machine. Install it: brew install ffmpeg")
    script_path = Path(script_path)
    script = load(script_path)
    slides, base = script["slides"], script_path.with_suffix("")
    captions = [s.get("caption", s["say"]) for s in slides]
    for caption in captions:  # before the slow narration, so a long caption fails at once
        for layout in LAYOUTS:
            caption_rows(script, layout, caption)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        lengths = narrate([s["say"] for s in slides], script["voice"], tmp)
        starts, durations, total = timeline(lengths, script.get("credits"))
        srt(Path(f"{base}.srt"), captions, starts, lengths)
        voices = [tmp / f"say-{i}.wav" for i in range(len(slides))]
        mix(script, starts, total, voices, tmp / "audio.wav", starts[-1] + lengths[-1])
        pictures = []
        for i, slide in enumerate(slides):
            if "page" in slide:
                capture(slide["page"], tmp / f"page-{i}.png")
                pictures.append(tmp / f"page-{i}.png")
            else:
                pictures.append(slide.get("image"))
        for layout, suffix in (("wide", ""), ("vertical", "-vertical")):
            stills = []
            for i, (picture, caption) in enumerate(zip(pictures, captions, strict=True)):
                stills.append(tmp / f"{layout}-{i}.png")
                frame(script, layout, picture, caption, stills[-1])
            cut_durations = list(durations)
            if script.get("credits"):
                stills.append(tmp / f"{layout}-credits.png")
                credits_frame(script, layout, stills[-1])
                cut_durations.append(CREDITS)
            out = Path(f"{base}{suffix}.mp4")
            assemble(stills, cut_durations, tmp / "audio.wav", out, tmp / f"{layout}.txt")
            print(f"Wrote {out}")
    print(f"Wrote {base}.srt, {total:.1f} s")
