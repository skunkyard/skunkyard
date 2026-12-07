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
        ("YouTube", False), ("YouTube Shorts", True), ("Mastodon", False), ("Bluesky", True)
    ]
    wide_only = POST.replace("- Vertical cut:", "- Note:")
    assert [(j.name, j.vertical) for j in cli.plan(wide_only, config)] == [
        ("YouTube", False), ("Mastodon", False), ("Bluesky", False)
    ]
    assert [j.name for j in cli.plan(POST, config, text_only=True)] == ["Mastodon", "Bluesky"]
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
    with pytest.raises(SystemExit, match="Failed: Mastodon, Bluesky"):
        cli.main(["send", str(post)])
    out = capsys.readouterr().out
    assert sent == ["Mastodon", "Bluesky"]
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
    monkeypatch.setattr(settings, "keychain_has", lambda item: item != "demo-bluesky")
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
