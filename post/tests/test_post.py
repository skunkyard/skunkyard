import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from skunkyard_post import bluesky, cli, mastodon, postfile, settings, youtube

TEMPLATE = (Path(__file__).parent.parent / "template-post.md").read_text()
POST = TEMPLATE.replace("Approved: no", "Approved: yes, 2026-11-29")
TOML = 'keychain_prefix = "demo"\n[bluesky]\nhandle = "demo.bsky.social"\n' \
    '[mastodon]\nserver = "https://mastodon.example/"\n'


@pytest.fixture
def project(tmp_path):
    (tmp_path / "skunkyard-post.toml").write_text(TOML)
    (tmp_path / "posts").mkdir()
    post = tmp_path / "posts" / "my-post.md"
    post.write_text(POST)
    return tmp_path, post


def test_only_approved_posts_go_out():
    assert postfile.is_approved(POST)
    assert not postfile.is_approved(TEMPLATE)
    assert not postfile.is_approved("Approved: yesterday")
    assert postfile.is_approved("Approved: Yes")


def test_settings_come_from_the_nearest_toml(project):
    root, post = project
    config = settings.find(post.parent)
    assert config.root == root.resolve()
    assert config.item("bluesky") == "demo-bluesky"
    assert config.mastodon_server == "https://mastodon.example"
    assert config.youtube_category == "28"


def test_settings_missing_says_what_to_do(tmp_path):
    with pytest.raises(SystemExit, match="skunkyard-post.toml"):
        settings.find(tmp_path)


def test_youtube_metadata_for_a_video_and_a_short(tmp_path):
    title, description, video = youtube.metadata(POST, tmp_path, vertical=False)
    assert title == "Title of the post"
    assert description == "The YouTube description for the wide cut.\n\nhttps://example.com/my-page/"
    assert video == tmp_path / "video/my-post.mp4"
    _, caption, vertical = youtube.metadata(POST, tmp_path, vertical=True)
    assert caption == "The YouTube description for the vertical cut."
    assert vertical == tmp_path / "video/my-post-vertical.mp4"


def test_altered_or_synthetic_is_off_unless_the_file_says_yes():
    assert not postfile.altered_or_synthetic(POST)
    assert postfile.altered_or_synthetic(POST.replace("Altered or synthetic: no", "Altered or synthetic: yes"))


def test_record_adds_a_row_to_where_it_went():
    text = postfile.record(POST, "YouTube Shorts", "https://youtu.be/abc", "2026-11-29")
    assert text.endswith("|---|---|---|\n| YouTube Shorts | 2026-11-29 | https://youtu.be/abc |\n")
    assert postfile.listed(text, "YouTube Shorts")
    assert not postfile.listed(text, "YouTube")


def test_link_facets_count_utf8_bytes():
    text = "Skunk 🦨 here: https://example.com/x."
    (facet,) = bluesky.link_facets(text)
    start, end = facet["index"]["byteStart"], facet["index"]["byteEnd"]
    assert text.encode()[start:end] == b"https://example.com/x"


def test_multipart_wraps_the_file(tmp_path):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"VIDEO")
    body, boundary = mastodon.multipart("file", video, "video/mp4")
    assert body.startswith(f"--{boundary}\r\n".encode())
    assert b'filename="clip.mp4"\r\nContent-Type: video/mp4\r\n\r\nVIDEO' in body
    assert body.endswith(f"\r\n--{boundary}--\r\n".encode())


@pytest.mark.parametrize("module", [bluesky, mastodon])
def test_networks_refuse_an_unapproved_post(project, module):
    _, post = project
    post.write_text(TEMPLATE)
    with pytest.raises(SystemExit, match="isn't approved"):
        module.post(post, settings.find(post.parent))


@pytest.mark.parametrize(("module", "name"), [(bluesky, "Bluesky"), (mastodon, "Mastodon")])
def test_networks_refuse_a_second_post(project, module, name):
    _, post = project
    post.write_text(POST + f"| {name} | 2026-11-29 | https://example.com/x |\n")
    with pytest.raises(SystemExit, match=f"already lists a {name} post"):
        module.post(post, settings.find(post.parent))


def test_plan_follows_the_post_page_routing(project):
    _, post = project
    config = settings.find(post.parent)
    jobs = [(j.name, j.vertical) for j in cli.plan(POST, config)]
    assert jobs == [
        ("YouTube", False), ("YouTube Shorts", True), ("Mastodon", False), ("Bluesky", True),
        ("X", False),
    ]
    wide_only = POST.replace("- Vertical cut:", "- Note:")
    assert [(j.name, j.vertical) for j in cli.plan(wide_only, config)] == [
        ("YouTube", False), ("Mastodon", False), ("Bluesky", False), ("X", False)
    ]
    assert [j.name for j in cli.plan(POST, config, text_only=True)] == ["Mastodon", "Bluesky", "X"]
    assert [j.name for j in cli.plan(POST, config, only="bluesky")] == ["Bluesky"]


def test_send_skips_unsigned_networks_and_keeps_going(project, monkeypatch, capsys):
    _, post = project
    for name in ("my-post.mp4", "my-post-vertical.mp4"):
        (post.parent.parent / "video").mkdir(exist_ok=True)
        (post.parent.parent / "video" / name).write_bytes(b"x")
    monkeypatch.setattr(settings, "keychain_has", lambda item: item != "demo-youtube")
    sent = []

    def fake_run(job, post_path, config, privacy):
        sent.append(job.name)
        if job.name == "Mastodon":
            raise SystemExit("server said no")
        if job.name == "Bluesky":
            raise OSError("no network")

    monkeypatch.setattr(cli, "run", fake_run)
    with pytest.raises(SystemExit, match="Failed: Mastodon, Bluesky\\."):
        cli.main(["send", str(post)])
    out = capsys.readouterr().out
    assert sent == ["Mastodon", "Bluesky"]  # X isn't sent: its copy has a link, and nothing is billed
    assert "X: skipped, the X copy has a link" in out  # a skip, as check says, not a failure
    assert "YouTube: skipped, not signed in" in out
    assert "Mastodon: failed: server said no" in out
    assert "Bluesky: failed: no network" in out


def test_send_with_a_network_that_does_not_apply_says_so(project):
    _, post = project
    post.write_text(POST.replace("- Vertical cut:", "- Note:"))
    with pytest.raises(SystemExit, match="Nothing to post"):
        cli.main(["send", str(post), "--network", "youtube-shorts"])


def test_send_fails_when_nothing_is_signed_in(project, monkeypatch, capsys):
    _, post = project
    for name in ("my-post.mp4", "my-post-vertical.mp4"):
        (post.parent.parent / "video").mkdir(exist_ok=True)
        (post.parent.parent / "video" / name).write_bytes(b"x")
    monkeypatch.setattr(settings, "keychain_has", lambda item: False)
    with pytest.raises(SystemExit, match="Not posted: YouTube, YouTube Shorts, Mastodon, Bluesky"):
        cli.main(["send", str(post)])
    monkeypatch.setattr(settings, "keychain_has", lambda item: item not in ("demo-bluesky", "demo-x"))
    monkeypatch.setattr(cli, "run", lambda *a: None)
    cli.main(["send", str(post)])  # the others posted: an unused network isn't an error
    with pytest.raises(SystemExit, match="Not posted: Bluesky"):
        cli.main(["send", str(post), "--network", "bluesky"])
    done = POST + "".join(f"| {n} | 2026-11-29 | https://example.com/{i} |\n"
                          for i, n in enumerate(["YouTube", "YouTube Shorts", "Mastodon"]))
    post.write_text(done)
    cli.main(["send", str(post)])  # a rerun on a finished post isn't an error


def test_auth_refuses_an_empty_secret(project, monkeypatch):
    root, _ = project
    monkeypatch.chdir(root)
    monkeypatch.setattr("getpass.getpass", lambda prompt: "  ")
    saved = []
    monkeypatch.setattr(settings, "keychain_set", lambda *a: saved.append(a))
    with pytest.raises(SystemExit, match="nothing was saved"):
        cli.main(["auth", "bluesky"])
    assert saved == []


def test_check_names_a_missing_setting(project, monkeypatch):
    root, post = project
    (root / "skunkyard-post.toml").write_text('keychain_prefix = "demo"\n')
    monkeypatch.setattr(settings, "keychain_has", lambda item: True)
    config = settings.find(post.parent)
    job = next(j for j in cli.plan(POST, config) if j.key == "mastodon")
    assert cli.problem(job, POST, config) == "skunkyard-post.toml has no [mastodon] server"


def test_send_skips_an_unused_network_with_no_settings(project, monkeypatch, capsys):
    root, post = project
    toml = 'keychain_prefix = "demo"\n[mastodon]\nserver = "https://m.example"\n'
    (root / "skunkyard-post.toml").write_text(toml)
    for name in ("my-post.mp4", "my-post-vertical.mp4"):
        (root / "video").mkdir(exist_ok=True)
        (root / "video" / name).write_bytes(b"x")
    monkeypatch.setattr(settings, "keychain_has", lambda item: item == "demo-mastodon")
    monkeypatch.setattr(cli, "run", lambda *a: None)
    cli.main(["send", str(post)])  # Bluesky has no section and no sign-in: skipped, not failed
    assert "Bluesky: skipped, not signed in" in capsys.readouterr().out


def test_send_refuses_an_unapproved_post(project):
    _, post = project
    post.write_text(TEMPLATE)
    with pytest.raises(SystemExit, match="isn't approved"):
        cli.main(["send", str(post)])


def test_each_network_can_have_its_own_copy():
    own = POST.replace(
        "**Long (YouTube description):**",
        "**Mastodon:**\n\n> Narrated with an AI voice.\n\n**Long (YouTube description):**",
    )
    assert postfile.short_copy(own, "Mastodon") == "Narrated with an AI voice."
    assert postfile.short_copy(own, "Bluesky") == postfile.short_copy(POST)


def test_render_script_checks_its_inputs(tmp_path):
    from skunkyard_post import render

    script = tmp_path / "v.json"
    script.write_text('{"slides": [{"say": "Hi", "image": "missing.png"}]}')
    with pytest.raises(SystemExit, match="no file at"):
        render.load(script)
    script.write_text('{"slides": [{"caption": "no line"}]}')
    with pytest.raises(SystemExit, match="slide 1 has no"):
        render.load(script)
    (tmp_path / "m.ogg").write_bytes(b"x")
    # The default font is a macOS path, and CI runs on Linux.
    (tmp_path / "f.ttf").write_bytes(b"x")
    script.write_text('{"font": "f.ttf", "music": {"file": "m.ogg", "level": 2}, '
                      '"slides": [{"say": "Hi"}]}')
    with pytest.raises(SystemExit, match="music level"):
        render.load(script)
    script.write_text('{"font": "f.ttf", "slides": [{"say": "Hi", "page": "https://example.com/"}]}')
    loaded = render.load(script)
    assert loaded["voice"] == "am_michael" and loaded["colors"]["background"] == "#f6efd9"


def test_render_timeline_and_captions(tmp_path):
    from skunkyard_post import render

    starts, durations, total = render.timeline([2.0, 3.0], credits=["x"])
    assert starts == pytest.approx([0.3, 3.2]) and durations == pytest.approx([2.9, 3.9])
    assert total == pytest.approx(10.8)
    render.srt(tmp_path / "v.srt", ["One", "Two"], starts, [2.0, 3.0])
    assert (tmp_path / "v.srt").read_text().startswith("1\n00:00:00,300 --> 00:00:02,300\nOne\n")


def test_render_frames_fit_each_cut(tmp_path):
    from PIL import Image

    from skunkyard_post import render

    script = dict(render.DEFAULTS)
    if not Path(script["font"]).exists():
        pytest.skip("no Arial Black on this machine")
    for layout, size in (("wide", (1280, 720)), ("vertical", (1080, 1920))):
        out = tmp_path / f"{layout}.png"
        render.frame(script, layout, None, "A caption long enough to wrap onto rows " * 2, out)
        assert Image.open(out).size == size
    with pytest.raises(SystemExit, match="too long"):
        render.frame(script, "wide", None, "Far too long a caption " * 20, tmp_path / "x.png")


def test_render_mix_normalizes_only_the_voice(tmp_path, monkeypatch):
    from skunkyard_post import render

    runs = []
    measured = '{"input_i": "-30.0", "input_tp": "-9.0", "input_lra": "5.0", ' \
        '"input_thresh": "-40.0", "target_offset": "0.5"}'

    def run(cmd, **kw):
        runs.append(cmd)
        return SimpleNamespace(stderr=f"[Parsed_loudnorm_2 @ 0x0]\n{measured}\n[out#0 @ 0x0] size=N/A\n")

    monkeypatch.setattr(render.subprocess, "run", run)
    for script in ({"music": {"file": "m.ogg", "level": 0.2}}, {}):
        runs.clear()
        render.mix(script, [0.0], 10.0, [tmp_path / "say-0.wav"], tmp_path / "a.wav", 8.0)
        graph = runs[1][runs[1].index("-filter_complex") + 1].split(";")
        # The music must keep its level: loudnorm on the whole mix raised the music-only parts.
        normed = [c for c in graph if "loudnorm" in c]
        assert normed == [c for c in graph if c.endswith("[voice]")]
        # Two passes: the second applies what the first measured, in one linear step.
        assert "measured_I=-30.0" in normed[0] and "linear=true" in normed[0]
        assert "LRA=20:TP=-1" in normed[0]  # room to stay linear
        if script:
            assert "volume=0.2" in next(c for c in graph if c.endswith("[bed]"))


def test_render_mix_handles_a_silent_voice_and_ffmpeg_errors(tmp_path, monkeypatch):
    from skunkyard_post import render

    runs = []

    def run(cmd, **kw):
        runs.append(cmd)
        return SimpleNamespace(stderr='{"input_i": "-inf", "input_tp": "-inf"}\n')

    monkeypatch.setattr(render.subprocess, "run", run)
    render.mix({}, [0.0], 2.0, [tmp_path / "say-0.wav"], tmp_path / "a.wav", 1.0)
    assert "loudnorm" not in runs[1][runs[1].index("-filter_complex") + 1]

    monkeypatch.setattr(render.subprocess, "run", lambda cmd, **kw: SimpleNamespace(stderr=""))
    with pytest.raises(SystemExit, match="no loudness measurement"):
        render.mix({}, [0.0], 2.0, [tmp_path / "say-0.wav"], tmp_path / "a.wav", 1.0)

    def fail(cmd, **kw):
        raise render.subprocess.CalledProcessError(1, cmd, stderr="say-0.wav: No such file")

    monkeypatch.setattr(render.subprocess, "run", fail)
    with pytest.raises(SystemExit, match="No such file"):
        render.mix({}, [0.0], 2.0, [tmp_path / "say-0.wav"], tmp_path / "a.wav", 1.0)


def test_render_script_checks_pictures_and_transitions(tmp_path):
    from skunkyard_post import render

    (tmp_path / "f.ttf").write_bytes(b"x")
    (tmp_path / "a.png").write_bytes(b"x")
    script = tmp_path / "v.json"

    def load(**extra):
        script.write_text(json.dumps({"font": "f.ttf", "slides": [{"say": "Hi"}], **extra}))
        return render.load(script)

    with pytest.raises(SystemExit, match="more than one"):
        load(slides=[{"say": "Hi", "image": "a.png", "page": "https://example.com/"}])
    with pytest.raises(SystemExit, match="no page to record"):
        load(slides=[{"say": "Hi", "image": "a.png", "animate": True}])
    with pytest.raises(SystemExit, match="transition must be one of"):
        load(transition={"type": "spin"})
    with pytest.raises(SystemExit, match="at most 2 seconds"):
        load(slides=[{"say": "Hi", "transition": {"type": "fade", "duration": 3}}])
    loaded = load(colors={"caption": "#cc0000"}, transition={"type": "fade"},
                  slides=[{"say": "Hi", "transition": {"duration": 1}}])
    assert loaded["colors"]["credits"] == "#cc0000"  # credits follow the caption box unless set
    assert loaded["slides"][0]["transition"] == {"type": "fade", "duration": 1}
    assert load(colors={"credits": "#ffffff"})["colors"]["credits"] == "#ffffff"


def test_render_plan_keeps_each_slide_on_its_line():
    from skunkyard_post import render

    cut, fade = {"type": "cut", "duration": 0.5}, {"type": "fade", "duration": 0.5}
    frames, starts, overlaps = render.plan([2.0, 3.0, 4.0], [cut, fade, cut])
    assert starts == [0, 60, 150] and overlaps == [0, 15, 0]
    # The slide before a fade runs 15 frames longer, so the fade starts as the next slide does.
    assert frames == [75, 90, 120]
    with pytest.raises(SystemExit, match="longer than the slide"):
        render.plan([2.0, 0.2], [cut, fade])


def test_render_assemble_joins_with_cuts_transitions_and_clips(tmp_path, monkeypatch):
    from skunkyard_post import render

    runs = []
    monkeypatch.setattr(render.subprocess, "run", lambda cmd, **kw: runs.append(cmd))
    cut, fade = {"type": "cut", "duration": 0.5}, {"type": "fade", "duration": 0.5}
    plan = render.plan([2.0, 3.0, 4.0], [cut, fade, cut])
    parts = [(tmp_path / "0.png", None), (tmp_path / "1.png", tmp_path / "clip.webm"),
             (tmp_path / "2.png", None)]
    render.assemble(parts, plan, [cut, fade, cut], "wide", tmp_path / "a.wav", 9.0, tmp_path / "o.mp4")
    cmd = runs[0]
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "xfade=transition=fade:duration=0.5:offset=2.0" in graph
    assert "[j1][v2]concat=n=2:v=1:a=0,settb=1/30[j2]" in graph
    assert "[2:v]fps=30,scale=980:496:force_original_aspect_ratio=decrease" in graph  # the clip
    assert cmd[cmd.index("-map") + 1] == "[j2]" and "4:a" in cmd  # four pictures, then audio


def test_render_credits_wrap_to_the_frame(tmp_path):
    from PIL import Image

    from skunkyard_post import render

    script = {**render.DEFAULTS, "colors": {**render.DEFAULTS["colors"], "credits": "#ff0000"},
              "credits": ["Music: Creed of Course (CC0), opengameart.org, a long line " * 2]}
    if not Path(script["font"]).exists():
        pytest.skip("no Arial Black on this machine")
    render.credits_frame(script, "vertical", tmp_path / "c.png")
    image = Image.open(tmp_path / "c.png").convert("RGB")
    red = [x for x in range(image.width) for y in range(image.height // 2, image.height, 4)
           if image.getpixel((x, y)) == (255, 0, 0)]
    assert red and min(red) > 0 and max(red) < image.width - 1  # no text runs off an edge


def test_env_file_replaces_the_keychain_for_scheduled_jobs(tmp_path, monkeypatch):
    env = tmp_path / "skunkyard-post.env"
    env.write_text("demo-bluesky=app-pass\n")
    env.chmod(0o644)
    monkeypatch.setenv("SKUNKYARD_POST_ENV_FILE", str(env))
    monkeypatch.setattr(settings.subprocess, "run", lambda *a, **k: pytest.fail("used the Keychain"))
    with pytest.raises(SystemExit, match="chmod 600"):  # others could read the sign-ins
        settings.keychain_get("demo-bluesky", "bluesky")
    env.chmod(0o600)
    assert settings.keychain_get("demo-bluesky", "bluesky") == "app-pass"
    assert settings.keychain_has("demo-bluesky") and not settings.keychain_has("demo-mastodon")
    with pytest.raises(SystemExit, match="auth export"):
        settings.keychain_get("demo-mastodon", "mastodon")
    settings.keychain_set("demo-youtube", '{"token": "new"}')  # YouTube's refresh writes back
    assert settings.keychain_get("demo-youtube", "youtube") == '{"token": "new"}'
    assert oct(env.stat().st_mode & 0o777) == "0o600"


def test_auth_export_writes_the_keychain_sign_ins_to_a_private_file(tmp_path, monkeypatch):
    (tmp_path / "skunkyard-post.toml").write_text('keychain_prefix = "demo"\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SKUNKYARD_POST_ENV_FILE", str(tmp_path / "old.env"))  # ignored by export
    keychain = {"demo-bluesky": "app-pass", "demo-youtube-client": '{\n  "installed": {}\n}'}

    def security(cmd, **kw):
        value = keychain.get(cmd[cmd.index("-s") + 1])
        return SimpleNamespace(returncode=0 if value else 44, stdout=value or "")

    monkeypatch.setattr(settings.subprocess, "run", security)
    out = tmp_path / "secrets" / "post.env"
    cli.main(["auth", "export", str(out)])
    assert out.read_text() == 'demo-youtube-client={"installed":{}}\ndemo-bluesky=app-pass\n'
    assert oct(out.stat().st_mode & 0o777) == "0o600"


def test_env_file_writes_never_follow_a_planted_link(tmp_path):
    victim = tmp_path / "victim"
    victim.write_text("keep me\n")
    (tmp_path / ".post.env.tmp").symlink_to(victim)  # the old fixed temp name
    settings.write_env(tmp_path / "post.env", {"demo-bluesky": "app-pass"})
    assert victim.read_text() == "keep me\n"
    assert not (tmp_path / "post.env").is_symlink()
    assert oct((tmp_path / "post.env").stat().st_mode & 0o777) == "0o600"
    assert sorted(p.name for p in tmp_path.iterdir()) == [".post.env.tmp", "post.env", "victim"]


def test_no_keychain_gives_a_message_not_a_traceback(monkeypatch):
    monkeypatch.delenv("SKUNKYARD_POST_ENV_FILE", raising=False)

    def missing(*a, **k):
        raise FileNotFoundError("security")

    monkeypatch.setattr(settings.subprocess, "run", missing)
    with pytest.raises(SystemExit, match="no macOS Keychain"):
        settings.keychain_get("demo-bluesky", "bluesky")


def test_auth_saves_to_the_keychain_even_with_the_env_file_set(tmp_path, monkeypatch):
    (tmp_path / "skunkyard-post.toml").write_text('keychain_prefix = "demo"\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SKUNKYARD_POST_ENV_FILE", str(tmp_path / "post.env"))
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt: "app-pass")
    saved = []
    monkeypatch.setattr(settings.subprocess, "run",
                        lambda cmd, **k: saved.append(cmd) or SimpleNamespace(returncode=0))
    cli.main(["auth", "bluesky"])
    assert saved[0][:2] == ["security", "add-generic-password"] and "demo-bluesky" in saved[0]


def test_x_copy_refuses_links_and_long_text():
    from skunkyard_post import x

    assert x.copy_problem("A new guide on post-quantum locks, with a video.") is None
    assert "280" in x.copy_problem("a" * 281)
    no_line = "Approved: yes\n"
    assert "link" in postfile.link_problem(no_line, "X", "Read it at https://example.com/guide")
    assert "link" in postfile.link_problem(no_line, "X", "Read it at example.com")  # X links these
    assert "link" in postfile.link_problem(no_line, "X", "See www.example")
    assert postfile.link_problem(no_line, "Bluesky", "https://example.com") is None
    assert postfile.link_problem("- X: text, link\n", "X", "https://example.com") is None
    assert x.weighted_length("Hi \U0001F44B") == 5  # X counts an emoji as 2
    assert x.copy_problem("a" * 270 + "\U0001F44B" * 6) is not None  # 282 on X, 276 code points


def test_x_uploads_the_video_then_posts_and_records_it(tmp_path, monkeypatch):
    from skunkyard_post import x

    calls = []
    replies = iter([
        {"data": {"id": "m1"}},  # initialize
        {}, {},  # two appends
        {"data": {"id": "m1", "processing_info": {"state": "pending", "check_after_secs": 0}}},
        {"data": {"processing_info": {"state": "succeeded"}}},  # status
        {"data": {"id": "123"}},  # the post
    ])

    def fake_call(method, path, token, body=None, content_type="application/json"):
        calls.append((method, path.split("?")[0]))
        return next(replies)

    monkeypatch.setattr(x, "call", fake_call)
    monkeypatch.setattr(x, "CHUNK", 4)
    monkeypatch.setattr(x, "access_token", lambda settings: "tok")
    monkeypatch.setattr(x, "fit", lambda video, out: video)  # the bytes aren't a real video
    (tmp_path / "v.mp4").write_bytes(b"12345678")
    post = tmp_path / "post.md"
    post.write_text("Approved: yes\n\n- Asset: `v.mp4`\n\n**Short:**\n\n> A new video.\n\n"
                    "## Where it went\n\n| Network | Date | URL |\n|---|---|---|\n")
    url = x.post(post, SimpleNamespace(root=tmp_path, item=lambda n: f"demo-{n}"))
    assert url == "https://x.com/i/status/123"
    assert [p for _, p in calls] == [
        "/2/media/upload/initialize", "/2/media/upload/m1/append", "/2/media/upload/m1/append",
        "/2/media/upload/m1/finalize", "/2/media/upload", "/2/tweets"]
    assert "| X |" in post.read_text() and url in post.read_text()


def test_x_refresh_saves_the_new_refresh_token(monkeypatch):
    from skunkyard_post import x

    saved = {"client_id": "cid", "client_secret": "", "access_token": "old",
             "refresh_token": "r1", "expires_at": 0}
    store = {}
    monkeypatch.setattr(x, "keychain_get", lambda item, hint: json.dumps(saved))
    monkeypatch.setattr(x, "keychain_set", lambda item, value: store.update({item: value}))
    sent = {}

    def fake_token(fields, client):
        sent.update(fields)
        return {"access_token": "new", "refresh_token": "r2", "expires_in": 7200}

    monkeypatch.setattr(x, "_token_request", fake_token)
    token = x.access_token(SimpleNamespace(item=lambda n: f"demo-{n}"))
    assert token == "new" and sent["refresh_token"] == "r1"
    assert json.loads(store["demo-x"])["refresh_token"] == "r2"  # X rotates it on each refresh


def test_network_lines_choose_text_video_link_or_skip(project):
    _, post = project
    config = settings.find(post.parent)
    lines = "- X: text, link\n- Mastodon: skip\n- Bluesky: video\n"
    custom = POST.replace("- YouTube title:", lines + "- YouTube title:")
    jobs = {j.name: j.text_only for j in cli.plan(custom, config, text_only=True)}
    # --text applies where there's no line; a line wins where there is one.
    assert jobs == {"Bluesky": False, "X": True}
    assert postfile.link_allowed(custom, "X") and not postfile.link_allowed(custom, "Bluesky")
    assert postfile.link_allowed(POST, "Mastodon") and not postfile.link_allowed(POST, "X")
    with pytest.raises(SystemExit, match="only video or skip"):
        cli.plan(POST.replace("- YouTube title:", "- YouTube: text\n- YouTube title:"), config)
    with pytest.raises(SystemExit, match="use any of"):
        postfile.choices("- X: video, links\n", "X")
    with pytest.raises(SystemExit, match="or text, plus link"):
        postfile.choices("- X: video, text\n", "X")
    assert postfile.choices("- YouTube title: My post\n", "YouTube") is None  # a different line
    assert postfile.choices("- Mastodon:   \n", "Mastodon") is None  # an empty line is no line
    with pytest.raises(SystemExit, match="leaves X out"):
        cli.plan(POST.replace("- YouTube title:", "- X: skip\n- YouTube title:"), config, only="x")


def test_check_shows_each_networks_choice_and_xs_cost(project, monkeypatch, capsys):
    _, post = project
    for name in ("my-post.mp4", "my-post-vertical.mp4"):
        (post.parent.parent / "video").mkdir(exist_ok=True)
        (post.parent.parent / "video" / name).write_bytes(b"x")
    monkeypatch.setattr(settings, "keychain_has", lambda item: True)
    post.write_text(POST.replace("- YouTube title:", "- X: text, link\n- YouTube title:"))
    cli.main(["check", str(post)])
    out = capsys.readouterr().out
    assert "X: would post the text, with a link, about $0.200 on X" in out
    post.write_text(POST.replace("- YouTube title:", "- Mastodon: skip\n- YouTube title:"))
    cli.main(["check", str(post)])
    assert "Mastodon: skip, the post file's line says skip" in capsys.readouterr().out
    post.write_text(POST.replace("- YouTube title:", "- Bluesky: video\n- YouTube title:"))
    cli.main(["check", str(post)])
    out = capsys.readouterr().out
    assert "Bluesky: skip, the Bluesky copy has a link" in out  # its line doesn't say link


def test_network_lines_choose_the_cut(project):
    _, post = project
    config = settings.find(post.parent)
    lines = "- X: vertical\n- Bluesky: wide, link\n"
    custom = POST.replace("- YouTube title:", lines + "- YouTube title:")
    cuts = {j.name: j.vertical for j in cli.plan(custom, config)}
    assert cuts["X"] is True and cuts["Bluesky"] is False and cuts["Mastodon"] is False
    with pytest.raises(SystemExit, match="needs a '- Vertical cut:' line"):
        wide_only = custom.replace("- Vertical cut:", "- Note:")
        cli.plan(wide_only, config)
    with pytest.raises(SystemExit, match="video \\(or wide or vertical\\) or text"):
        postfile.choices("- X: text, vertical\n", "X")


def test_x_scales_a_cut_too_big_for_x(tmp_path):
    import shutil
    import subprocess

    from skunkyard_post import x

    if not shutil.which("ffmpeg"):
        pytest.skip("no ffmpeg on this machine")
    tall = tmp_path / "tall.mp4"
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i",
                    "color=c=black:s=1080x1920:d=0.5", "-c:v", "libx264", str(tall)], check=True)
    fitted = x.fit(tall, tmp_path / "fitted.mp4")
    size = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                           "stream=width,height", "-of", "csv=p=0", str(fitted)],
                          capture_output=True, text=True, check=True).stdout.strip()
    assert fitted != tall and size == "720,1280"
    small = tmp_path / "small.mp4"
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i",
                    "color=c=black:s=1280x720:d=0.5", "-c:v", "libx264", str(small)], check=True)
    assert x.fit(small, tmp_path / "unused.mp4") == small  # within X's limits: sent as it is


def test_send_skips_a_refused_link_and_succeeds_when_the_rest_posted(project, monkeypatch, capsys):
    _, post = project
    for name in ("my-post.mp4", "my-post-vertical.mp4"):
        (post.parent.parent / "video").mkdir(exist_ok=True)
        (post.parent.parent / "video" / name).write_bytes(b"x")
    monkeypatch.setattr(settings, "keychain_has", lambda item: True)
    monkeypatch.setattr(cli, "run", lambda *a: None)
    cli.main(["send", str(post)])  # X skips its link; the other four post; exit 0
    assert "X: skipped, the X copy has a link" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="Not posted: X copy has a link"):
        cli.main(["send", str(post), "--network", "x"])
