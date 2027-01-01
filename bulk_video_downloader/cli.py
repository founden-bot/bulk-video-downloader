"""bulk-video-downloader: the command."""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
import urllib.request
from collections import Counter

from . import __version__
from .engine import (
    AUDIO_CREDITS, FORMATS, QUALITIES, VIDEO_CREDITS, NotSignedIn, Video, at_a_terminal, download, expand, links_in, saved_key,
    sign_in,
)
from yt_dlp_plugins.extractor.suprsonic import confirm_step, public_credit_link

KEY_PAGE = "https://suprsonic.ai/get-api-key?utm_source={}&utm_medium=cli"
ACCOUNT = "https://suprsonic.ai/v1/account"
COLUMNS = ("link", "status", "file", "title", "uploader", "seconds", "resolution", "size_mb", "source", "credits", "error", "at")


def options(arguments: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="bulk-video-downloader",
        description="Download every video of a list of links: YouTube, Shorts, TikTok, Instagram Reels, Facebook, X, Vimeo "
                    "and the other sites yt-dlp reads. Run the same command again and it goes on where it stopped.",
        epilog="The videos these sites refuse, as they refuse most servers, can come through Suprsonic's "
               f"API ({VIDEO_CREDITS} credits a video, {AUDIO_CREDITS} for its sound, nothing for one that does not arrive). "
               "In a terminal it asks you to sign in when it comes to that; elsewhere set SUPRSONIC_API_KEY. "
               f"A key comes with 25 free credits: {KEY_PAGE.format('bulk-video-downloader')}")
    parser.add_argument("source", nargs="+", metavar="LINKS",
                        help="a file with links in it (text, CSV, JSON), a link, a playlist or a channel, or - for standard input")
    parser.add_argument("-o", "--out", default="videos", help="the folder to save in (videos)")
    parser.add_argument("-f", "--format", choices=FORMATS, default="mp4", help="mp4, or the sound alone as mp3 or m4a (mp4)")
    parser.add_argument("-q", "--quality", choices=QUALITIES, default="1080", help="the most lines a video may have (1080)")
    parser.add_argument("-w", "--workers", type=int, default=4, metavar="N", help="videos at the same time (4)")
    parser.add_argument("-n", "--limit", type=int, metavar="N", help="at most this many videos of each playlist or channel")
    parser.add_argument("--max-credits", type=int, metavar="N", help="use at most this many Suprsonic credits in this run")
    parser.add_argument("--free-only", action="store_true", help="never use the API, so nothing can cost credits")
    parser.add_argument("--api-first", action="store_true",
                        help="use the API without trying the site first: faster where the site always refuses this machine")
    parser.add_argument("--dry-run", action="store_true", help="list the videos and the most they can cost, and download nothing")
    parser.add_argument("--version", action="version", version=__version__)
    return parser.parse_args(arguments)


def read(source: str) -> list[str]:
    if source == "-":
        return links_in(sys.stdin.read())
    if os.path.isfile(source):
        with open(source, encoding="utf-8-sig", errors="replace") as file:
            return links_in(file.read())
    links = links_in(source)
    if not links:
        raise SystemExit(f"{source}: no such file, and not a link")
    return links


def row_of(video: Video, out: str) -> dict:
    return {
        "link": video.link, "status": video.status, "file": "; ".join(os.path.relpath(file, out) for file in video.files),
        "title": video.title, "uploader": video.uploader, "seconds": video.seconds or "", "resolution": video.resolution,
        "size_mb": round(video.size / 1024 / 1024, 1) if video.size else "", "source": video.source,
        "credits": video.credits, "error": video.error, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


class Report:
    """out/report.csv: one row a link. It is what a second run goes on from."""

    def __init__(self, out: str):
        self.out, self.path, self.rows = out, os.path.join(out, "report.csv"), {}
        if os.path.exists(self.path):
            with open(self.path, encoding="utf-8", newline="") as file:
                self.rows = {row["link"]: row for row in csv.DictReader(file) if row.get("link")}

    def saved(self, link: str, format: str) -> bool:
        row = self.rows.get(link) or {}
        files = [file for file in (row.get("file") or "").split("; ") if file]
        return row.get("status") == "done" and bool(files) and all(
            file.endswith("." + format) and os.path.exists(os.path.join(self.out, file)) for file in files)

    def add(self, video: Video) -> None:
        new = not os.path.exists(self.path)
        self.rows[video.link] = row = row_of(video, self.out)
        with open(self.path, "a", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, COLUMNS)
            if new:
                writer.writeheader()
            writer.writerow(row)

    def close(self) -> None:
        """One row a link, the last one said of it."""
        if not self.rows:
            return
        with open(self.path + ".new", "w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, COLUMNS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(self.rows.values())
        os.replace(self.path + ".new", self.path)


def account(credits: int, *, personal: bool = False) -> dict:
    """What the key's account holds, and the one purchase that covers this many credits. A free request that changes
    nothing; empty without a key, or when the answer does not come."""
    key = (os.environ.get("SUPRSONIC_API_KEY") or "").strip() or saved_key()
    if not key:
        return {}
    ask = urllib.request.Request(f"{ACCOUNT}?need={credits}", headers={
        "Authorization": f"Bearer {key}", "User-Agent": f"bulk-video-downloader/{__version__}"})
    try:
        with urllib.request.urlopen(ask, timeout=20) as answer:
            data = json.load(answer).get("data") or {}
            # The GitHub action also reads this result, for a public workflow summary. Keep only the quote there.
            if personal:
                return data
            public = {field: data[field] for field in ("credits", "need") if field in data}
            offer = (public.get("need") or {}).get("offer")
            if offer:
                offer["url"] = public_credit_link(offer, "bulk-video-downloader")
            return public
    except (OSError, ValueError, AttributeError):
        return {}


def many(count: int, word: str) -> str:
    return f"{count:,} {word}{'' if count == 1 else 's'}"


def _owner_output() -> bool:
    return at_a_terminal() and sys.stdout is not None and sys.stdout.isatty()


def _pack(offer: dict) -> str:
    return (f"${offer['price_usd']} buys {offer['credits']:,} credits once, with no subscription"
            f"{', enough for all of these' if offer.get('covers') else ''}:\n  {offer['url']}")


def main(arguments: list[str] | None = None, *, via: str = "",
         with_key: str = "Then export SUPRSONIC_API_KEY=... and run the same command again. It goes on with these.") -> int:
    """The command. A tool built on it says with `via` who it is ("name/version") and with `with_key` how a key is given
    to it, for the message about videos that only came with one."""
    told = options(arguments)
    say = lambda line="": print(line, flush=True)  # noqa: E731
    links: list[str] = []
    for source in told.source:
        links += read(source)
    videos: list[str] = []
    for link in dict.fromkeys(links):
        try:
            found = expand(link, told.limit)
        except Exception as error:
            say(f"Could not read the list at {link}: {' '.join(str(error).split())[:200]}")
            found = []
        if len(found) > 1:
            say(f"{link}: {many(len(found), 'video')}")
        videos += found
    videos = list(dict.fromkeys(videos))
    if not videos:
        say("No links found.")
        return 1

    price = VIDEO_CREDITS if told.format == "mp4" else AUDIO_CREDITS
    report = Report(told.out)
    left = [link for link in videos if not report.saved(link, told.format)]
    if len(left) < len(videos):
        say(f"{many(len(videos) - len(left), 'video')} already in {told.out}, {len(left):,} to go")
    if told.dry_run:
        for link in left:
            say(link)
        if not left or told.free_only:
            say(f"{many(len(left), 'video')} to try. No API credits needed.")
            return 0
        cost = len(left) * price
        held = account(cost, personal=_owner_output())
        say(f"\n{many(len(left), 'video')}. Each one its site gives to this machine is free. At most "
            f"{many(cost, 'credit')} if every one has to come through the API"
            + (f"; your account has {held['credits']:,}." if "credits" in held else "."))
        offer = (held.get("need") or {}).get("offer") or {}
        if told.max_credits is not None and told.max_credits < cost:
            say(f"This run can use at most {many(told.max_credits, 'credit')} under --max-credits.")
        elif offer.get("url") and offer.get("covers"):
            say("If all remaining files need the API, " + _pack(offer))
        return 0

    os.makedirs(told.out, exist_ok=True)
    done, failed, free, credits, at_wall = 0, 0, 0, 0, []
    program = via.partition("/")[0] or "bulk-video-downloader"
    try:
        while left:
            at_wall = []
            for number, video in enumerate(download(
                    left, told.out, told.format, told.quality, workers=told.workers,
                    max_credits=told.max_credits, use_api=not told.free_only, api_first=told.api_first, via=via), 1):
                report.add(video)
                credits += video.credits
                place = f"[{number}/{len(left)}]"
                if video.status == "done":
                    done += 1
                    free += video.source == "site"
                    # A file asked for again within the hour comes through the API once more and is not charged again.
                    how = ("free" if video.source == "site" else many(video.credits, "credit") if video.credits
                           else "through the API, already paid for")
                    say(f"{place} {os.path.basename(video.file)}  {video.size / 1024 / 1024:.1f} MB, {how}")
                elif video.reason in ("no_key", "no_credits", "limit"):
                    at_wall.append(video)
                    say(f"{place} not given by its site: {video.link}")
                else:
                    failed += 1
                    say(f"{place} failed: {video.link}  {video.error[:300]}")
            if not any(video.reason == "no_key" for video in at_wall) or not at_a_terminal():
                break
            refusals(at_wall, say)
            say(f"\nSuprsonic can fetch {'it' if len(at_wall) == 1 else 'them'} from elsewhere, for at most "
                f"{many(len(at_wall) * price, 'credit')}: one that does not arrive costs nothing. It needs you to sign in once.")
            try:
                sign_in(program, say)
            except NotSignedIn as error:
                say(str(error))
                break
            say()
            left = [video.link for video in at_wall]
    except KeyboardInterrupt:
        say("\nStopped. Run the same command again to go on.")
        return 130
    finally:
        report.close()

    failed += len(at_wall)
    say(f"\n{many(done, 'video')} saved in {told.out} ({free:,} free, {done - free:,} through the API for "
        f"{many(credits, 'credit')}), {failed:,} not. The list is in {report.path}")
    wall(at_wall, price, told, say, KEY_PAGE.format(program), with_key)
    return 0 if not failed else 1


def refusals(videos: list[Video], say) -> None:
    say(f"\nWhat their sites said of {many(len(videos), 'video')}:")
    for words, count in Counter(re.sub(r"^\S+: ", "", video.error).rstrip(".") for video in videos).most_common(5):
        say(f"  {count:,} x {words[:160]}")


def wall(videos: list[Video], price: int, told: argparse.Namespace, say, key_page: str, with_key: str) -> None:
    """What to do about the videos their sites kept from this machine: one message for all of them."""
    if not videos:
        return
    need = many(len(videos) * price, "credit")
    reasons = {video.reason for video in videos}
    link = next((video.help_link for video in videos if video.reason == "no_credits" and video.help_link), "")
    refusals(videos, say)
    if "no_key" in reasons:
        say(f"\nYouTube and other sites turn most servers away like this. Suprsonic's API fetches such videos from elsewhere, for\n"
            f"at most {need} here: one that does not arrive costs nothing. A key comes with 25 free credits:\n  {key_page}\n{with_key}")
    elif "no_credits" in reasons:
        # The API's refusal knows one call and offers the smallest pack; the account knows what this whole list needs.
        owner = _owner_output()
        held = account(len(videos) * price, personal=owner)
        step = confirm_step(held.get("welcome_credits") or {})
        if step:
            say(f"\n{step}\nThen run the same command again, and it goes on with these.")
            return
        offer = (held.get("need") or {}).get("offer") or {}
        fallback = link if owner and link else public_credit_link({}, "bulk-video-downloader")
        step = _pack(offer) if offer.get("url") else f"Review credits here:\n  {fallback}"
        say(f"\nYour Suprsonic account needs more credits. These need at most {need}.\n{step}\n"
            "Then run the same command again, and it goes on with these.")
    else:
        say(f"\nThis run may use {many(told.max_credits or 0, 'credit')}, and these need at most {need} more. Run the same command\n"
            "again with a higher --max-credits, and it goes on with these.")


if __name__ == "__main__":
    sys.exit(main())
