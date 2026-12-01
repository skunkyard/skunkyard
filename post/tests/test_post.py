from pathlib import Path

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
