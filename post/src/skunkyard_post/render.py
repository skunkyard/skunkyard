"""Render a video script into the wide cut, the vertical cut, and the .srt captions.

A script is a JSON file; the format is in the README ("Make the video") and the example project.
Each slide's line is read by the Kokoro voice model, shown as a caption, and paired with a
picture: an image file, a video clip, or a web page or HTML file captured with headless Chrome,
as a still or recorded frame by frame. Slides join with a cut or a transition. The music plays
under the voice and ducks while it speaks. Outputs go next to the script: <name>.mp4,
<name>-vertical.mp4, and <name>.srt.

Needs the render extra (Kokoro, soundfile, Pillow, websockets), ffmpeg, and Chrome for page
slides.
"""

import base64
import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

RATE = 24000  # Kokoro's sample rate
FPS = 30
# Every ffmpeg call takes -nostdin: ffmpeg reads the terminal for commands, and in a background
# job that stops it, waiting for input.
LEAD, GAP, CREDITS = 0.3, 0.6, 4.0  # seconds before each line, after it, and for the end card
DEFAULTS = {
    "voice": "am_michael",
    "colors": {"background": "#f6efd9", "caption": "#1b1b1b", "caption_text": "#ffffff"},
    "font": "/System/Library/Fonts/Supplemental/Arial Black.ttf",
    "transition": {"type": "cut", "duration": 0.5},
}
# ffmpeg xfade transitions a slide can start with; "cut" joins with none.
TRANSITIONS = ("cut", "fade", "fadeblack", "fadewhite", "dissolve", "slideleft", "slideright",
               "slideup", "slidedown", "wipeleft", "wiperight")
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
    script["colors"].setdefault("credits", script["colors"]["caption"])
    script["transition"] = _transition({**DEFAULTS["transition"], **script["transition"]}, path)
    here = path.parent
    slides = script.get("slides") or sys.exit(f"{path}: no slides.")
    for i, slide in enumerate(slides, 1):
        if not str(slide.get("say", "")).strip():
            sys.exit(f"{path}: slide {i} has no \"say\" line.")
        if sum(key in slide for key in ("image", "page", "video")) > 1:
            sys.exit(f"{path}: slide {i} has more than one of \"image\", \"page\", and \"video\".")
        for key in ("image", "video"):
            if key in slide:
                slide[key] = _exists(here / slide[key], path)
        for key in ("page", "page_vertical"):
            if key in slide and not slide[key].startswith(("http://", "https://")):
                slide[key] = _exists(here / slide[key], path).resolve().as_uri()
        if slide.get("animate") and not ("page" in slide or "page_vertical" in slide):
            sys.exit(f"{path}: slide {i} sets \"animate\" but has no page to record.")
        if "transition" in slide:
            slide["transition"] = _transition({**script["transition"], **slide["transition"]}, path)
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


def _transition(transition, script_path):
    if transition["type"] not in TRANSITIONS:
        sys.exit(f"{script_path}: transition must be one of {', '.join(TRANSITIONS)}, "
                 f"not {transition['type']}.")
    if not 0 < transition["duration"] <= 2:
        sys.exit(f"{script_path}: a transition's duration must be above 0 and at most 2 seconds.")
    return transition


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


def plan(durations, transitions):
    """Each segment's length in frames, where each one starts, and how far the transition into
    it overlaps the one before, both in frames. A segment runs longer by the next transition's
    overlap, so every slide still starts when its line does."""
    starts = [round(sum(durations[:i]) * FPS) for i in range(len(durations))]
    ends = [*starts[1:], round(sum(durations) * FPS)]
    overlaps = [0 if t["type"] == "cut" else round(t["duration"] * FPS) for t in transitions]
    overlaps[0] = 0
    for i in range(1, len(durations)):
        if overlaps[i] > ends[i] - starts[i]:
            sys.exit(f"Slide {i + 1}'s transition is longer than the slide; shorten it.")
    frames = [end - start + nxt for start, end, nxt in zip(starts, ends, [*overlaps[1:], 0])]
    return frames, starts, overlaps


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
    # A long credit wraps to the frame's width, as a caption does to its box.
    rows = [row for line in script["credits"] for row in wrap(draw, line, font, width - 4 * spec["text"])]
    for i, row in enumerate(rows):
        draw.text((width // 2, height * 0.6 + i * spec["text"] * 1.6), row, font=font,
                  fill=colors["credits"], anchor="mt")  # fmt: skip
    image.save(out)


def _paste(image, picture, box):
    x0, y0, x1, y1 = box
    picture = picture.convert("RGBA")
    picture.thumbnail((x1 - x0, y1 - y0))
    x, y = x0 + (x1 - x0 - picture.width) // 2, y0 + (y1 - y0 - picture.height) // 2
    image.paste(picture, (x, y), picture)


def capture(url, out, size):
    """A screenshot of a web page or HTML file at size (width, height), with headless Chrome."""
    chrome = os.environ.get("CHROME", CHROME)
    try:
        subprocess.run(
            [chrome, "--headless=new", "--hide-scrollbars", f"--window-size={size[0]},{size[1]}",
             f"--screenshot={out}", url],
            check=True, capture_output=True, text=True,
        )  # fmt: skip
    except FileNotFoundError:
        sys.exit(f"No Chrome at {chrome}. Install Google Chrome, or set CHROME to its path.")
    except subprocess.CalledProcessError as error:
        sys.exit(f"Chrome couldn't capture {url}: {error.stderr.strip()[-300:]}")


def record(url, out, size, frames):
    """frames frames of a web page or HTML file at size, as an MP4, with headless Chrome. Each
    frame sets the page's CSS animations to that frame's time, calls the page's frame(t) if it
    has one, and takes a screenshot, so the recording keeps time however slow the machine."""
    from websockets.sync.client import connect

    chrome, browser, encoder, done = os.environ.get("CHROME", CHROME), None, None, False
    profile = tempfile.mkdtemp(prefix="skunkyard-post-")
    try:
        try:
            # Chrome opens the page itself, so nothing can run on a blank page before it loads.
            browser = subprocess.Popen(
                [chrome, "--headless=new", "--hide-scrollbars", "--no-first-run",
                 f"--user-data-dir={profile}", "--remote-debugging-port=0",
                 f"--window-size={size[0]},{size[1]}", url],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )  # fmt: skip
        except FileNotFoundError:
            sys.exit(f"No Chrome at {chrome}. Install Google Chrome, or set CHROME to its path.")
        # Chrome writes its DevTools port to this file once it's ready.
        port_file, deadline = Path(profile) / "DevToolsActivePort", time.monotonic() + 30
        while not (port_file.is_file() and port_file.read_text().strip()):
            if browser.poll() is not None or time.monotonic() > deadline:
                sys.exit(f"Chrome couldn't start to record {url}.")
            time.sleep(0.1)
        port = port_file.read_text().split()[0]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=30) as reply:
            page = next((t for t in json.load(reply) if t["type"] == "page"), None)
        if not page:
            sys.exit(f"Chrome opened no page to record {url}.")
        with connect(page["webSocketDebuggerUrl"], max_size=None, open_timeout=30) as ws:
            try:
                encoder = _encoder(out)
                _record(ws, url, size, frames, encoder)
                done = True
            finally:
                # A clean exit, so no helper process writes to the profile after it's removed.
                # No reply waits: Chrome may close the connection first, or be gone already.
                with contextlib.suppress(Exception):
                    ws.send(json.dumps({"id": 0, "method": "Browser.close"}))
    finally:
        if encoder and encoder.poll() is None:
            encoder.kill()
            encoder.wait()
        if not done:
            out.unlink(missing_ok=True)  # no partial recording left behind
        if browser:
            try:
                browser.wait(timeout=10)
            except subprocess.TimeoutExpired:
                browser.kill()
                browser.wait()
        shutil.rmtree(profile, ignore_errors=True)


def _encoder(out):
    """An ffmpeg that encodes the PNG frames written to its stdin into out."""
    return subprocess.Popen(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "image2pipe",
         "-framerate", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "12",
         "-pix_fmt", "yuv420p", str(out)],
        stdin=subprocess.PIPE,
    )  # fmt: skip


def _record(ws, url, size, frames, encoder):
    """The recording itself, over the DevTools connection ws."""
    ids = iter(range(1, 1 << 30))

    def send(method, **params):
        ws.send(json.dumps({"id": (n := next(ids)), "method": method, "params": params}))
        while (reply := json.loads(ws.recv(timeout=60))).get("id") != n:
            pass
        result = reply.get("result", {})
        problem = reply.get("error") or result.get("exceptionDetails", {}).get("exception")
        if problem:  # a DevTools error, or the page's own script throwing
            detail = problem.get("message") or problem.get("description")
            sys.exit(f"Chrome couldn't record {url}: {detail}")
        return result

    send("Emulation.setDeviceMetricsOverride", width=size[0], height=size[1],
         deviceScaleFactor=1, mobile=False)  # fmt: skip
    loaded = send("Runtime.evaluate", awaitPromise=True, returnByValue=True, expression=(
        "new Promise(r => document.readyState === 'complete' ? r() : addEventListener("
        "'load', r)).then(() => document.fonts.ready).then(() => location.protocol)"))
    if loaded["result"]["value"] == "chrome-error:":
        sys.exit(f"Chrome couldn't load {url}.")
    for f in range(frames):
        ms = f * 1000 / FPS
        send("Runtime.evaluate", expression=(
            f"for (const a of document.getAnimations()) {{ a.pause(); a.currentTime = {ms}; }}"
            f"if (typeof frame === 'function') frame({ms / 1000});"))  # fmt: skip
        shot = send("Page.captureScreenshot", format="png")["data"]
        try:
            encoder.stdin.write(base64.b64decode(shot))
        except BrokenPipeError:
            sys.exit(f"ffmpeg stopped while encoding the recording of {url}.")
    try:
        encoder.stdin.close()
    except BrokenPipeError:
        sys.exit(f"ffmpeg stopped while encoding the recording of {url}.")
    if encoder.wait():
        sys.exit(f"ffmpeg couldn't encode the recording of {url}.")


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
    # LRA=20 and TP=-1 keep it linear: at the defaults (7, -2), speech with pauses falls back to
    # loudnorm's dynamic mode and lands short again.
    try:
        measure = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", *inputs, "-filter_complex",
                                  ";".join([*graph, f"{voice},loudnorm=I=-16:LRA=20:TP=-1:print_format=json"]),
                                  "-f", "null", "-"], check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as error:
        sys.exit(f"ffmpeg couldn't measure the voice: {error.stderr.strip()[-300:]}")
    start = measure.stderr.rfind("{")
    if start < 0:
        sys.exit("ffmpeg printed no loudness measurement for the voice.")
    m = json.JSONDecoder().raw_decode(measure.stderr, start)[0]
    # A silent voice measures -inf, which the second pass rejects; it has nothing to raise.
    norm = "" if m["input_i"] == "-inf" else (
        f"loudnorm=I=-16:LRA=20:TP=-1:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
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
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", *inputs, "-filter_complex",
                    ";".join(graph), "-map", "[a]", "-t", f"{total}", str(out)], check=True)


def assemble(segments, plan_, transitions, layout, audio, total, out):
    """The segments joined by cuts and transitions, with the audio, as an H.264 and AAC MP4. A
    segment is a still, or a still with a clip playing in its picture box."""
    frames, starts, overlaps = plan_
    x0, y0, x1, y1 = LAYOUTS[layout]["picture"]
    inputs, graph = [], []

    def add(*args):  # one input file; returns its index
        inputs.extend(args)
        return inputs.count("-i") - 1

    for i, ((still, clip), n) in enumerate(zip(segments, frames, strict=True)):
        k = add("-loop", "1", "-framerate", str(FPS), "-i", str(still))
        graph.append(f"[{k}:v]trim=end_frame={n},setpts=PTS-STARTPTS[b{i}]")
        if clip:
            k = add("-stream_loop", "-1", "-i", str(clip))
            graph += [
                (f"[{k}:v]fps={FPS},scale={x1 - x0}:{y1 - y0}"
                f":force_original_aspect_ratio=decrease,setsar=1[c{i}]"),
                (f"[b{i}][c{i}]overlay=x={x0}+({x1 - x0}-overlay_w)/2:y={y0}+({y1 - y0}-overlay_h)/2"
                f":shortest=1[o{i}]"),
            ]
        graph.append(f"[{'o' if clip else 'b'}{i}]fps={FPS},format=yuv420p,setsar=1,settb=1/{FPS}[v{i}]")
    joined = "v0"
    for i in range(1, len(segments)):
        kind = transitions[i]["type"]
        # Every link keeps one timebase: xfade refuses a concat output's.
        join = (f"concat=n=2:v=1:a=0,settb=1/{FPS}" if not overlaps[i] else
                f"xfade=transition={kind}:duration={overlaps[i] / FPS}:offset={starts[i] / FPS}")
        graph.append(f"[{joined}][v{i}]{join}[j{i}]")
        joined = f"j{i}"
    k = add("-i", str(audio))
    # Stereo: ffmpeg 9.1's AAC encoder never finishes mono speech at 192 kbps.
    subprocess.run(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", *inputs, "-filter_complex",
         ";".join(graph), "-map", f"[{joined}]", "-map", f"{k}:a", "-c:v", "libx264",
         "-crf", "18", "-ac", "2", "-c:a", "aac", "-b:a", "192k", "-t", f"{total}", "-movflags", "+faststart",
         str(out)],
        check=True,
    )  # fmt: skip


def render(script_path):
    if not shutil.which("ffmpeg"):
        sys.exit("No ffmpeg on this machine. Install it: brew install ffmpeg")
    script_path = Path(script_path)
    script = load(script_path)
    slides, base, credits = script["slides"], script_path.with_suffix(""), script.get("credits")
    captions = [s.get("caption", s["say"]) for s in slides]
    for caption in captions:  # before the slow narration, so a long caption fails at once
        for layout in LAYOUTS:
            caption_rows(script, layout, caption)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        lengths = narrate([s["say"] for s in slides], script["voice"], tmp)
        starts, durations, total = timeline(lengths, credits)
        srt(Path(f"{base}.srt"), captions, starts, lengths)
        voices = [tmp / f"say-{i}.wav" for i in range(len(slides))]
        mix(script, starts, total, voices, tmp / "audio.wav", starts[-1] + lengths[-1])
        # The transition into each segment; the end card joins with the script's own.
        transitions = [s.get("transition", script["transition"]) for s in slides]
        transitions += [script["transition"]] if credits else []
        segments = plan([*durations, *([CREDITS] if credits else [])], transitions)
        x0, y0, x1, y1 = LAYOUTS["vertical"]["picture"]
        pictures = {"wide": [], "vertical": []}  # each slide's (still, clip) in each cut
        for i, slide in enumerate(slides):
            wide = picture(slide, slide.get("page"), (1280, 720), segments[0][i], tmp / f"page-wide-{i}")
            pictures["wide"].append(wide)
            pictures["vertical"].append(
                picture(slide, slide["page_vertical"], (x1 - x0, y1 - y0), segments[0][i],
                        tmp / f"page-vertical-{i}") if "page_vertical" in slide else wide)  # fmt: skip
        for layout, suffix in (("wide", ""), ("vertical", "-vertical")):
            parts = []
            for i, ((still, clip), caption) in enumerate(zip(pictures[layout], captions, strict=True)):
                parts.append((tmp / f"{layout}-{i}.png", clip))
                frame(script, layout, still, caption, parts[-1][0])
            if credits:
                parts.append((tmp / f"{layout}-credits.png", None))
                credits_frame(script, layout, parts[-1][0])
            out = Path(f"{base}{suffix}.mp4")
            assemble(parts, segments, transitions, layout, tmp / "audio.wav", total, out)
            print(f"Wrote {out}")
    print(f"Wrote {base}.srt, {total:.1f} s")


def picture(slide, page, size, frames, base):
    """A slide's picture in one cut, as (a still image or None, a clip or None). A page is
    captured at size, as a still or, with "animate", recorded for frames frames."""
    if page and slide.get("animate"):
        record(page, base.with_suffix(".mp4"), size, frames)
        return None, base.with_suffix(".mp4")
    if page:
        capture(page, base.with_suffix(".png"), size)
        return base.with_suffix(".png"), None
    return slide.get("image"), slide.get("video")
