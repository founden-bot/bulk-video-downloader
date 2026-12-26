"""One video (`fetch`), a list of them (`download`), and the links a file or a channel holds (`links_in`, `expand`)."""

from __future__ import annotations

import os
import re
import threading
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass, field

import yt_dlp
from yt_dlp.extractor import gen_extractor_classes
from yt_dlp.globals import all_plugins_loaded
from yt_dlp.plugins import load_all_plugins

# yt-dlp loads its plugins inside the first downloader made and without a lock, so two that start together would load them
# twice. Here they are loaded before any thread runs.
if not all_plugins_loaded.value:
    load_all_plugins()

# The plugin's own sign-in, and the key it keeps on this machine for every tool of Suprsonic's.
from yt_dlp_plugins.extractor.suprsonic import Unreachable as NotSignedIn  # noqa: E402
from yt_dlp_plugins.extractor.suprsonic import at_a_terminal, saved_key  # noqa: E402
from yt_dlp_plugins.extractor.suprsonic import sign_in as _sign_in  # noqa: E402

FORMATS = ("mp4", "mp3", "m4a")
QUALITIES = ("360", "480", "720", "1080", "best")
# What one file costs through the API. A file the site gives this machine costs nothing.
VIDEO_CREDITS, AUDIO_CREDITS = 3, 2

_LINK = re.compile(r"https?://[^\s\"'<>|\\^`{},;]+", re.IGNORECASE)
_COLORS = re.compile(r"\x1b\[[0-9;]*m")


@dataclass
class Video:
    """What came of one link."""

    link: str
    status: str = "failed"  # done, failed, or skipped (an earlier run already saved it)
    files: list[str] = field(default_factory=list)
    title: str = ""
    uploader: str = ""
    seconds: int | None = None
    resolution: str = ""
    size: int = 0  # bytes
    source: str = ""  # "site" when the site gave it to this machine, "suprsonic" when it came through the API
    credits: int = 0
    # Why it failed: "no_key" and "no_credits" mean the site refused this machine and the API was not used, "limit" that
    # max_credits was reached, "failed" everything else (removed, private, not a video).
    reason: str = ""
    error: str = ""  # what the site said
    help_link: str = ""  # the page that settles a "no_key" or "no_credits"

    @property
    def file(self) -> str:
        return self.files[0] if self.files else ""


class Budget:
    """The credits one run may still use, shared by everything that downloads at the same time. Once the API says the
    account has none left (`empty`), it is not asked again."""

    def __init__(self, most: int | None = None):
        self.most, self.spent, self.empty = most, 0, False
        self.link = ""
        self._held, self._lock = 0, threading.Lock()

    def hold(self, credits: int) -> bool:
        with self._lock:
            if self.empty or self.most is not None and self.spent + self._held + credits > self.most:
                return False
            self._held += credits
            return True

    def settle(self, held: int, spent: int) -> None:
        with self._lock:
            self._held -= held
            self.spent += spent


def sign_in(program: str, say: Callable[[str], None]) -> str:
    """Show the person at this terminal a link that gives this machine a key, and wait for it. Raises NotSignedIn."""
    with yt_dlp.YoutubeDL({"logger": _Quiet()}) as ydl:
        return _sign_in(ydl, program, say)


def links_in(text: str) -> list[str]:
    """Every web address in `text`, each once, in order: a list, a CSV, JSON or a page all work."""
    return list(dict.fromkeys(link.rstrip(".:!?)]") for link in _LINK.findall(text)))


class _Quiet:
    """yt-dlp's messages, kept instead of printed."""

    def __init__(self, tell: Callable[[str], None] | None = None):
        self.tell = tell

    def debug(self, message):
        if self.tell and not message.startswith("[debug] "):
            self.tell(_COLORS.sub("", message))

    info = debug

    def warning(self, message):
        self.debug(message)

    error = warning


def _ffmpeg() -> str | None:
    """The machine's own FFmpeg, or the one that is installed with this package."""
    from shutil import which

    if which("ffmpeg"):
        return None
    try:
        from imageio_ffmpeg import get_ffmpeg_exe

        return get_ffmpeg_exe()
    except Exception:
        return None


def _wanted(format: str, quality: str) -> dict:
    if format not in FORMATS:
        raise ValueError(f"format is one of {', '.join(FORMATS)}, not {format!r}")
    if str(quality) not in QUALITIES:
        raise ValueError(f"quality is one of {', '.join(QUALITIES)}, not {quality!r}")
    if format != "mp4":
        return {"format": "ba[acodec^=mp4a]/ba/b",
                "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": format}]}
    # "res" is the shorter side, so an upright Short of 1080 by 1920 counts as 1080 as well. H.264 and AAC play everywhere.
    codecs = ["vcodec:h264", "acodec:aac"]
    return {"format": "bv*+ba/b", "merge_output_format": "mp4",
            "format_sort": [] if quality == "best" else [f"res:{quality}", *codecs]}


def _params(out: str, *, key: str | None, mode: str, via: str, spend: bool = True, tell=None,
            sites: list[str] | None = None) -> dict:
    ours = {"mode": [mode], "via": [via], **({} if spend else {"max_credits": ["0"]})}
    if key:
        ours["api_key"] = [key]
    return {
        "logger": _Quiet(tell),
        "outtmpl": {"default": os.path.join(out, "%(title).120B [%(id)s].%(ext)s")},
        "noplaylist": True,
        "noprogress": True,
        "retries": 10,
        "fragment_retries": 10,
        # From Python, yt-dlp leaves a hole where a piece did not arrive unless it is told not to.
        "skip_unavailable_fragments": False,
        "concurrent_fragment_downloads": 4,
        "socket_timeout": 30,
        "ffmpeg_location": _ffmpeg(),
        "js_runtimes": {"deno": {}, "node": {}},
        "extractor_args": {"suprsonic": ours},
        **({"allowed_extractors": sites} if sites else {}),
    }


def _via(name: str) -> str:
    from . import __version__

    return name or f"bulk-video-downloader/{__version__}"


def _failure(video: Video, error: Exception) -> Video:
    cause = (getattr(error, "exc_info", None) or (None, None))[1]
    video.reason = getattr(cause, "reason", "") or "failed"
    video.help_link = getattr(cause, "link", "") or ""
    said = _COLORS.sub("", str(getattr(error, "msg", "") or error))
    video.error = " ".join(re.sub(r"^ERROR: (\[[^\]]+\] )?", "", said).split())
    return video


def fetch(
    link: str,
    out: str = "videos",
    format: str = "mp4",
    quality: str = "1080",
    *,
    api_key: str | None = None,
    use_api: bool = True,
    api_first: bool = False,
    budget: Budget | None = None,
    via: str = "",
    tell: Callable[[str], None] | None = None,
    sites: list[str] | None = None,
) -> Video:
    """Save the video at `link` in the folder `out` and say what came of it. Never raises for a video that does not
    arrive: its `status`, `reason` and `error` say why.

    format     "mp4", or its sound alone as "mp3" or "m4a"
    quality    the most lines it may have: "360", "480", "720", "1080", or "best"
    api_key    a Suprsonic key; when left out, SUPRSONIC_API_KEY or the key a sign-in left on this machine
    use_api    False never asks the API, so nothing can cost credits
    api_first  True asks the API without trying the site first: faster where the site always refuses this machine
    """
    wanted, budget = _wanted(format, str(quality)), budget or Budget()
    price = VIDEO_CREDITS if format == "mp4" else AUDIO_CREDITS
    video = Video(link)
    held = price if use_api and budget.hold(price) else 0
    # Without credits left the plugin still says whether it was the site that refused, and asks for nothing.
    mode = "never" if not use_api else "always" if api_first and held else "fallback"
    ydl = yt_dlp.YoutubeDL(
        {**_params(out, key=api_key, mode=mode, via=_via(via), spend=bool(held), tell=tell, sites=sites), **wanted})
    try:
        with ydl:
            info = ydl.extract_info(link, download=True) or {}
        parts = [part for part in (info.get("entries") or [info]) if part]
        saved = [file for part in parts for file in part.get("requested_downloads") or []]
        video.files = [file["filepath"] for file in saved if file.get("filepath") and os.path.exists(file["filepath"])]
        first = parts[0] if parts else {}
        video.title = str(info.get("title") or first.get("title") or "")
        video.uploader = str(first.get("uploader") or first.get("channel") or "")
        video.seconds = round(first["duration"]) if first.get("duration") else None
        video.resolution = str(first.get("resolution") or "") if format == "mp4" else ""
        video.size = sum(os.path.getsize(file) for file in video.files)
        if video.files:
            video.status = "done"
            ours = any("suprsonic-" in str(file.get("format_id")) for file in saved)
            video.source = "suprsonic" if ours else "site"
        else:
            video.reason, video.error = "failed", "There is no video at this address"
    except Exception as error:  # yt-dlp raises its own errors and, for a page it misreads, any other
        _failure(video, error)
        # What the plugin adds after the site's own words is said once for the whole run, by whoever runs it.
        if video.reason in ("no_key", "limit", "no_credits"):
            video.error = video.error[:len(video.error) - len(str(error.exc_info[1]))].strip()
        if video.reason == "no_credits":
            budget.empty, budget.link = True, video.help_link
        elif video.reason == "limit" and budget.empty:
            video.reason, video.help_link = "no_credits", budget.link
    finally:
        video.credits = sum(ydl.__dict__.get("_suprsonic_spent") or [])
        budget.settle(held, video.credits)
    return video


def _is_list(link: str) -> bool:
    for site in gen_extractor_classes():
        if site.suitable(link):
            single = site.is_single_video(link)
            return single is False or (single is None and site.ie_key().startswith("Youtube"))
    return False


def expand(link: str, limit: int | None = None) -> list[str]:
    """The videos behind `link`, newest first as the site lists them: a playlist, a channel or a profile gives each of
    its videos (at most `limit`), a video gives itself. Reading a list costs nothing."""
    if not _is_list(link):
        return [link]
    params = {**_params(".", key=None, mode="never", via=""), "extract_flat": True, "playlistend": limit}
    with yt_dlp.YoutubeDL(params) as ydl:
        info = ydl.extract_info(link, download=False) or {}
    found: list[str] = []

    def read(entry):
        if "entries" in entry:  # a channel's page lists its tabs, and each tab its videos
            for inner in entry["entries"] or []:
                if inner:
                    read(inner)
        elif entry.get("url") or entry.get("webpage_url"):
            found.append(entry.get("webpage_url") or entry["url"])

    read(info)
    return list(dict.fromkeys(found))[:limit] or [link]


def download(
    links: Iterable[str],
    out: str = "videos",
    format: str = "mp4",
    quality: str = "1080",
    *,
    workers: int = 4,
    max_credits: int | None = None,
    **options,
) -> Iterator[Video]:
    """Save every video of `links`, several at a time, and give each result as it comes. The other options are those
    of `fetch`. Once the credits are used up the API is not asked again, and what the site gives free goes on."""
    _wanted(format, str(quality))
    options.setdefault("budget", Budget(max_credits))
    waiting = iter(links)
    pool = ThreadPoolExecutor(max(1, workers))
    try:
        running = set()
        more = True
        while more or running:
            while more and len(running) < max(1, workers):
                link = next(waiting, None)
                if link is None:
                    more = False
                else:
                    running.add(pool.submit(fetch, link, out, format, quality, **options))
            if not running:
                break
            finished, running = wait(running, return_when=FIRST_COMPLETED)
            for result in finished:
                yield result.result()
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
