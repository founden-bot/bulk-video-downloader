"""The downloader against a stand-in for the API and a site that refuses: no network, no key, no credits."""

import csv
import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import yt_dlp
from bulk_video_downloader import Budget, cli, download, engine, expand, fetch, links_in
from yt_dlp.extractor.youtube import YoutubeIE
from yt_dlp.utils import ExtractorError
from yt_dlp_plugins.extractor import suprsonic

FILE = b"0" * 4096
FREE, BLOCKED, GONE = ("https://www.youtube.com/watch?v=" + name for name in ("freefreefre", "blockedblock"[:11], "gonegonegon"))


class Api(BaseHTTPRequestHandler):
    asked, paid, credits, jobs, offer, welcome = [], set(), 100, [], None, None

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).asked.append({**body, "agent": self.headers["User-Agent"]})
        if type(self).credits < 3:
            answer = {"success": False, "error": {"status": 402, "detail": "Confirm owner@example.test.",
                                                  "payment_url": "https://suprsonic.ai/api/subscription/pack-pay/PRIVATE"}}
        else:
            paid = body["url"] in type(self).paid
            type(self).paid.add(body["url"])
            type(self).credits -= 0 if paid else 3
            answer = {"success": True, "credits_used": 0 if paid else 3, "data": {
                "status": "done", "download_url": f"http://{self.headers['Host']}/file.mp4", "quality": "720",
                "filesize_mb": 0.1, "title": "Through the API", "duration_seconds": 19}}
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(answer).encode())

    def do_GET(self):
        if self.path.startswith("/v1/account"):
            type(self).jobs.append(int(self.path.split("need=")[1]))
            need = {"credits": self.jobs[-1], "enough": False, "short": self.jobs[-1], "offer": self.offer}
            answer = json.dumps({"success": True, "data": {"credits": self.credits, **({"need": need} if self.offer else {}),
                                                          **({"welcome_credits": self.welcome} if self.welcome else {})}})
            self.send_response(200 if self.headers["Authorization"] == "Bearer omk_test" else 401)
            self.end_headers()
            return self.wfile.write(answer.encode())
        self.send_response(200)
        self.send_header("Content-Length", str(len(FILE)))
        self.end_headers()
        self.wfile.write(FILE)

    def log_message(self, *_):
        pass


@pytest.fixture
def api(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), Api)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"

    def site(self, url):
        name = self._match_id(url)
        if name.startswith("free"):
            return {"id": name, "title": "From the site", "uploader": "Somebody", "duration": 19.4, "formats": [{
                "format_id": "18", "url": f"{base}/file.mp4", "ext": "mp4", "vcodec": "avc1", "acodec": "mp4a",
                "width": 1280, "height": 720}]}
        raise ExtractorError("Sign in to confirm you’re not a bot" if name.startswith("blocked") else "Private video",
                             expected=True, video_id=name)

    monkeypatch.setattr(YoutubeIE.__wrapped__ if hasattr(YoutubeIE, "__wrapped__") else YoutubeIE, "_real_extract", site)
    monkeypatch.setattr(suprsonic, "API", f"{base}/v1/video/download")
    monkeypatch.setenv("SUPRSONIC_API_KEY", "omk_test")
    monkeypatch.setattr(cli, "ACCOUNT", f"{base}/v1/account")
    Api.asked, Api.paid, Api.credits, Api.jobs, Api.offer, Api.welcome = [], set(), 100, [], None, None
    yield Api
    server.shutdown()


def test_links_are_found_in_any_text():
    text = 'name;link\nA,https://youtu.be/a1?t=5,1\n"b","https://x.com/u/status/1"\n{"url":"https://youtu.be/a1?t=5"}\nSee https://vimeo.com/9.'
    assert links_in(text) == ["https://youtu.be/a1?t=5", "https://x.com/u/status/1", "https://vimeo.com/9"]


def test_a_video_the_site_gives_is_free(api, tmp_path):
    video = fetch(FREE, str(tmp_path), quality="720")
    assert (video.status, video.source, video.credits, video.title, video.seconds) == ("done", "site", 0, "From the site", 19)
    assert video.resolution == "1280x720" and video.size == len(FILE) and not api.asked


def test_a_refused_video_comes_through_the_api_and_says_who_asked(api, tmp_path):
    video = fetch(BLOCKED, str(tmp_path), quality="720")
    assert (video.status, video.source, video.credits) == ("done", "suprsonic", 3)
    assert api.asked[0]["quality"] == "720" and api.asked[0]["agent"].startswith("bulk-video-downloader/")


def test_without_a_key_or_the_api_nothing_is_asked(api, tmp_path, monkeypatch):
    monkeypatch.delenv("SUPRSONIC_API_KEY")
    video = fetch(BLOCKED, str(tmp_path))
    assert (video.status, video.reason) == ("failed", "no_key") and "suprsonic.ai/get-api-key" in video.help_link
    assert video.error.endswith("Sign in to confirm you’re not a bot.")
    assert fetch(BLOCKED, str(tmp_path), use_api=False, api_key="omk").reason == "failed" and not api.asked


def test_a_run_never_uses_more_credits_than_it_may(api, tmp_path):
    links = [BLOCKED + "", *(f"https://www.youtube.com/watch?v=blocked000{number}" for number in range(5))]
    videos = list(download(links, str(tmp_path), workers=4, max_credits=7))
    assert sorted(video.reason or video.status for video in videos) == ["done"] * 2 + ["limit"] * 4
    assert len(api.asked) == 2


def test_an_empty_account_is_asked_once_and_free_videos_go_on(api, tmp_path):
    api.credits = 0
    videos = list(download([BLOCKED, "https://www.youtube.com/watch?v=blocked0002", GONE, FREE], str(tmp_path), workers=1))
    assert [video.reason for video in videos] == ["no_credits", "no_credits", "no_credits", ""]
    assert all(video.help_link == "https://suprsonic.ai/plans" for video in videos[:3]) and len(api.asked) == 1


def test_what_is_wrong_is_said_before_anything_runs(tmp_path):
    with pytest.raises(ValueError, match="quality is one of"):
        next(download([FREE], str(tmp_path), quality="4k"))
    assert not Budget(2).hold(3) and Budget().hold(3)


def test_a_single_video_is_no_list(monkeypatch):
    monkeypatch.setattr(yt_dlp.YoutubeDL, "extract_info", lambda *_, **__: pytest.fail("the network was used"))
    assert expand(FREE) == [FREE]


def test_a_channel_gives_its_videos(monkeypatch):
    tabs = {"entries": [{"entries": [{"url": "https://youtu.be/a"}, {"url": "https://youtu.be/b"}]}, None,
                        {"entries": [{"url": "https://youtu.be/b"}, {"url": "https://youtu.be/c"}]}]}
    monkeypatch.setattr(yt_dlp.YoutubeDL, "extract_info", lambda *_, **__: tabs)
    assert expand("https://www.youtube.com/@somebody", 2) == ["https://youtu.be/a", "https://youtu.be/b"]


def test_a_second_run_goes_on_where_the_first_stopped(api, tmp_path, capsys):
    (tmp_path / "links.csv").write_text(f"a,{FREE}\nb,{BLOCKED}\n")
    out = tmp_path / "out"
    api.credits = 0
    assert cli.main([str(tmp_path / "links.csv"), "-o", str(out)]) == 1
    said = capsys.readouterr().out
    assert "1 x Sign in to confirm you’re not a bot" in said and "https://suprsonic.ai/plans" in said
    api.credits = 3
    assert cli.main([str(tmp_path / "links.csv"), "-o", str(out)]) == 0
    assert "1 video already in" in capsys.readouterr().out
    with open(out / "report.csv", newline="") as file:
        rows = {row["link"]: row for row in csv.DictReader(file)}
    assert len(rows) == 2 and {row["status"] for row in rows.values()} == {"done"}
    assert rows[FREE]["source"] == "site" and rows[BLOCKED]["credits"] == "3"


def test_an_empty_account_is_offered_what_the_whole_list_needs(api, tmp_path, capsys):
    """The refusal of one call offers the smallest pack; the list may need a larger one."""
    api.credits, api.offer = 0, {"kind": "credit_pack", "id": "dev_29", "price_usd": 29, "recurring": False,
                                "credits": 2500, "covers": True, "url": "https://suprsonic.ai/pay/a"}
    links = [f"https://www.youtube.com/watch?v=blocked{number:04}" for number in range(4)]
    assert cli.main([*links, "-o", str(tmp_path / "one")]) == 1
    said = capsys.readouterr().out
    assert api.jobs == [12] and "buy_pack=dev_29" in said
    text = said + (tmp_path / "one" / "report.csv").read_text()
    assert "PRIVATE" not in text and "owner@example.test" not in text and "https://suprsonic.ai/pay/a" not in text
    assert "$29 buys 2,500 credits once, with no subscription, enough for all of these:" in said
    api.offer["covers"] = False
    assert cli.main([*links, "-o", str(tmp_path / "two")]) == 1
    assert "enough for all" not in capsys.readouterr().out


def test_the_refusals_own_link_is_shown_when_the_account_does_not_answer(api, tmp_path, capsys, monkeypatch):
    api.credits = 0
    monkeypatch.setattr(cli, "ACCOUNT", "http://127.0.0.1:1/v1/account")
    assert cli.main([BLOCKED, "-o", str(tmp_path)]) == 1 and "https://suprsonic.ai/plans" in capsys.readouterr().out


def test_a_tool_built_on_it_says_who_it_is_and_how_a_key_is_given(api, tmp_path, capsys, monkeypatch):
    assert cli.main([BLOCKED, "-o", str(tmp_path)], via="some-tool/2.0") == 0
    assert api.asked[0]["agent"].startswith("some-tool/2.0")
    monkeypatch.delenv("SUPRSONIC_API_KEY")
    assert cli.main([GONE, "-o", str(tmp_path / "two")], via="some-tool/2.0", with_key="Paste it below.") == 1
    said = capsys.readouterr().out
    assert "utm_source=some-tool&" in said and "Paste it below." in said and "export SUPRSONIC" not in said


def test_a_dry_run_saves_nothing(api, tmp_path, capsys, monkeypatch):
    assert cli.main([FREE, BLOCKED, "-o", str(tmp_path / "out"), "--dry-run"]) == 0
    said = capsys.readouterr().out
    assert "At most 6 credits" in said and "your account has 100." in said
    assert not (tmp_path / "out").exists() and not api.asked
    monkeypatch.delenv("SUPRSONIC_API_KEY")
    assert cli.main([FREE, "--dry-run"]) == 0 and "your account" not in capsys.readouterr().out and len(api.jobs) == 1


def test_preview_only_prices_the_unsaved_files_and_keeps_sign_in_private(api, tmp_path, capsys, monkeypatch):
    out = tmp_path / "out"
    assert cli.main([FREE, "-o", str(out)]) == 0
    capsys.readouterr()
    api.credits, api.offer = 1, {"kind": "credit_pack", "id": "starter_500", "price_usd": 9, "recurring": False,
                                "credits": 500, "covers": True, "url": "https://suprsonic.ai/pay/PRIVATE"}
    args = [FREE, BLOCKED, "-o", str(out), "--dry-run"]
    before = (out / "report.csv").read_bytes()
    assert cli.main(args) == 0
    said = capsys.readouterr().out
    assert api.jobs == [3] and "1 video already in" in said and "At most 3 credits" in said
    assert "buy_pack=starter_500" in said and "PRIVATE" not in said and "PRIVATE" not in str(cli.account(3))
    monkeypatch.setattr(cli, "_owner_output", lambda: True)
    assert cli.main(args) == 0 and "https://suprsonic.ai/pay/PRIVATE" in capsys.readouterr().out
    assert cli.main(args + ["--max-credits", "2"]) == 0 and "PRIVATE" not in capsys.readouterr().out
    assert cli.main(args + ["--free-only"]) == 0 and "No API credits needed" in capsys.readouterr().out
    assert (out / "report.csv").read_bytes() == before and not api.asked


def test_an_account_whose_free_credits_wait_for_its_email_is_offered_that_and_no_pack(api, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(cli, "_owner_output", lambda: True)
    api.credits, api.welcome = 0, {"status": "confirm_email", "credits": 25, "email": "owner@example.test",
                                   "action_url": "https://suprsonic.ai/app/api"}
    assert cli.main([BLOCKED, "-o", str(tmp_path)]) == 1
    said = capsys.readouterr().out
    assert '"Confirm your email", from support@suprsonic.ai' in said and "run the same command again" in said
    assert "needs more credits" not in said and "buys" not in said


def test_the_command_says_when_a_file_is_missing(tmp_path):
    with pytest.raises(SystemExit, match="no such file"):
        cli.main([str(tmp_path / "nothing.txt")])
    assert engine.VIDEO_CREDITS == suprsonic.CREDITS["mp4"] and engine.AUDIO_CREDITS == suprsonic.CREDITS["m4a"]


def test_what_came_through_the_api_is_never_called_free(api, tmp_path, capsys):
    """A file asked for a second time is not charged again, and is still not one the site gave."""
    assert cli.main([BLOCKED, "-o", str(tmp_path / "one")]) == 0 and "3 credits" in capsys.readouterr().out
    assert cli.main([BLOCKED, FREE, "-o", str(tmp_path / "two")]) == 0
    said = capsys.readouterr().out
    assert "already paid for" in said and "(1 free, 1 through the API for 0 credits)" in said


def test_downloads_that_start_together():
    """Every site keeps its own reader when several downloads are the first thing a program does, at the same moment."""
    program = """
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import yt_dlp, bulk_video_downloader
LINKS = {"https://www.youtube.com/watch?v=jNQXAC9IVRw": "Youtube", "https://www.tiktok.com/@a/video/6718335390845095173": "TikTok",
         "https://x.com/a/status/1845442658397049011": "Twitter", "https://vimeo.com/76979871": "Vimeo",
         "https://www.facebook.com/facebook/videos/10153231379946729/": "Facebook", "https://www.instagram.com/reel/Dgp13DsOpLr/": "Instagram"}
together = Barrier(len(LINKS))

def reader(link):
    together.wait()
    with yt_dlp.YoutubeDL({"quiet": True}) as ydl:
        key = next(key for key, ie in ydl._ies.items() if ie.suitable(link))
        return ydl.get_info_extractor(key).IE_NAME.lower()

with ThreadPoolExecutor(len(LINKS)) as pool:
    print(all(name == f"{site.lower()}+suprsonic" for name, site in zip(pool.map(reader, LINKS), LINKS.values())))
"""
    runs = [subprocess.Popen([sys.executable, "-c", program], stdout=subprocess.PIPE, text=True) for _ in range(3)]
    assert [run.communicate(timeout=60)[0].strip() for run in runs] == ["True"] * 3
