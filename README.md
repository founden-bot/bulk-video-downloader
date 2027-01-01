# Bulk video downloader


> **1-Click Editor MCP & Auto-Top-Up:** Connect Suprsonic's hosted OAuth MCP server (`https://suprsonic.ai/v1/mcp/connect`) in [Cursor](https://suprsonic.ai/mcp?client=cursor) or [VS Code](https://suprsonic.ai/mcp?client=vscode) on one pay-on-success balance (25 free credits, $0 on failed calls, optional single-checkout Auto-Top-Up on [suprsonic.ai/plans](https://suprsonic.ai/plans)).

Download videos in bulk from a list of URLs: YouTube, YouTube Shorts, TikTok, Instagram Reels, Facebook, X (Twitter), Vimeo and
the [other sites yt-dlp reads](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md). As MP4, or the sound as MP3 or
M4A. From the command line or Python.

```bash
pip install bulk-video-downloader
bulk-video-downloader links.csv
```

```
[1/10] Rick Astley - Never Gonna Give You Up (Official Video) (4K Remaster) [dQw4w9WgXcQ].mp4  80.5 MB, free
[2/10] Me at the zoo [jNQXAC9IVRw].mp4  0.6 MB, 3 credits
...
10 videos saved in videos (3 free, 7 through the API for 21 credits), 0 not. The list is in videos/report.csv
```

(On a cloud server. At home nearly every video comes free from its site.)

- **Any list.** A text file, a CSV, JSON, or a page you saved: every link in it is taken, each once. A playlist, a channel or a
  profile gives all its videos.
- **Goes on where it stopped.** Run the same command again and it downloads only what is missing. `videos/report.csv` says what
  came of every link: file, title, uploader, length, and why one failed.
- **Nothing else to install.** FFmpeg and the JavaScript runtime YouTube needs come with it.
- **Also on a server.** YouTube, and at times TikTok and Instagram, turn away the addresses of cloud servers ("Sign in to confirm
  you're not a bot"). With a key, the videos they refuse come through
  [Suprsonic's video download API](https://suprsonic.ai/apis/video-download?utm_source=bulk-video-downloader&utm_medium=readme).
  What a site gives your machine stays free, and without a key nothing is ever sent or charged. Whether one of the usual free
  fixes helps on a server is [tested every Monday](https://github.com/founden-bot/yt-dlp-fixes-tested).

## Use it

```bash
bulk-video-downloader links.txt                                          # every link in a file
bulk-video-downloader "https://www.youtube.com/@NASA/shorts" -n 50       # the newest 50 Shorts of a channel
bulk-video-downloader links.csv -f mp3 -o sound                          # only the sound
bulk-video-downloader links.csv -q 720 -w 8                              # 720p, eight at a time
bulk-video-downloader links.csv --dry-run                                # what it would download, and the most it can cost
cat links.txt | bulk-video-downloader -                                  # from another program
```

Use the same output folder and format with `--dry-run` to price only the files still missing. A free preview reads
your balance if you have a key. When the remaining files could cost more than you have, it can show a one-time pack
that covers the difference. You may need fewer credits if some files come straight from the site.
Review the price in your browser and run the original command to continue. Shared logs use a public sign-in link.

| Option | |
|---|---|
| `-o`, `--out` | The folder to save in. `videos` when left out. |
| `-f`, `--format` | `mp4` (default), `mp3` or `m4a`. |
| `-q`, `--quality` | `360`, `480`, `720`, `1080` (default) or `best`. |
| `-w`, `--workers` | Videos at the same time. 4 when left out. At home, fewer is kinder to your address. |
| `-n`, `--limit` | At most this many videos of each playlist or channel. |
| `--max-credits` | Use at most this many API credits in this run. |
| `--free-only` | Never use the API. |
| `--api-first` | Use the API without trying the site first. Faster on a server you know is blocked. |

## In Python

```python
from bulk_video_downloader import download

links = ["https://www.youtube.com/watch?v=jNQXAC9IVRw", "https://www.youtube.com/shorts/k5Z7sFwFF7Q"]

for video in download(links, out="videos", quality="720", workers=4):
    if video.status == "done":
        print(video.file, video.title, video.seconds, video.credits)
    else:
        print(video.link, video.error)
```

Results come as they are ready. `fetch(link)` does one, `expand(link)` lists the videos of a playlist or channel, and
`links_in(text)` finds the links in any text.

## In Claude Code, Codex or Cursor

```bash
npx skills add founden-bot/bulk-video-downloader
```

Then ask for what you want: "download the last 20 Shorts of @NASA as MP3". Or without the skill, name the command:
`uvx bulk-video-downloader`, which needs no installation.

## In Google Colab, Kaggle or GitHub Actions

- A notebook to fill in and run, with Google Drive:
  [video-downloader-colab](https://github.com/founden-bot/video-downloader-colab).
- A step for a workflow, which can also fetch each new video of a channel once a day:
  [download-video-action](https://github.com/founden-bot/download-video-action).
- For a playlist that belongs in cloud storage, [archive directly to S3 or R2](https://github.com/founden-bot/youtube-to-s3#github-actions).
  Preview the missing files and credit cost before the first upload.

## On a server YouTube blocks

In a terminal there is nothing to set up. When a site keeps videos from your machine, the program says how many and shows a link: open
it on any device, allow it, and those videos follow. The key is then kept on the machine. In a script or CI, set one you made by hand:

```bash
export SUPRSONIC_API_KEY=omk_...
bulk-video-downloader links.csv
```

[A key](https://suprsonic.ai/get-api-key?utm_source=bulk-video-downloader&utm_medium=readme) comes with 25 free credits, enough
for 8 videos, and needs no card.

| | |
|---|---|
| A video its site gives your machine | nothing, the API is not asked |
| A video through the API | 3 credits, whatever its length (up to 12 hours and 2 GB) |
| Its sound only | 2 credits |
| A video that does not arrive | nothing |

500 credits are $9 once (~166 videos), valid for 12 months, 2,500 credits are $29 (~833 videos), and the
[Pro Annual Pass](https://suprsonic.ai/get-api-key?buy_pack=annual_pro_290&utm_source=bulk-video-downloader&utm_medium=readme) is $290 once
for 24,000 credits valid for 12 months (+17% bonus, ~8,000 videos, saving $58 vs 12 months of Pro)
([prices](https://suprsonic.ai/plans?utm_source=bulk-video-downloader&utm_medium=readme)). Try live without signing up in the
[Suprsonic API Playground](https://suprsonic.ai/playground?utm_source=bulk-video-downloader&utm_medium=readme) or read
[Developer Briefs](https://suprsonic.ai/briefs?utm_source=bulk-video-downloader&utm_medium=readme).

The workflow [On a server YouTube blocks](https://github.com/founden-bot/bulk-video-downloader/actions/workflows/measure.yml)
asks for the same ten videos twice on one of GitHub's cloud machines. On 24 December 2026:

| Video | From its site alone | With a key |
|---|---|---|
| YouTube `jNQXAC9IVRw` | Sign in to confirm you're not a bot | 0.6 MB, 3 credits |
| YouTube `9bZkp7q19f0` (4 minutes, 1080p) | Sign in to confirm you're not a bot | 106.8 MB, 3 credits |
| YouTube `aqz-KE-bpKQ` (10 minutes, 1080p) | Sign in to confirm you're not a bot | 279.5 MB, 3 credits |
| YouTube `dQw4w9WgXcQ` | 80.5 MB, free | 80.5 MB, free |
| 4 YouTube Shorts | Sign in to confirm you're not a bot | 16.0 to 37.3 MB each, 3 credits each |
| A TikTok video | 1.5 MB, free | 1.5 MB, free |
| An Instagram Reel | 22.2 MB, free | 22.2 MB, free |
| **Together** | **3 of 10** | **10 of 10, 21 credits** |

Alone, three other machines of theirs got the same 3 of 10 that evening.

## Good to know

- Through the API: YouTube, TikTok, Instagram, Facebook, X and Vimeo. Private and members-only videos, live streams that are still
  running, and the Vimeo videos shown only to people who pass a check on its page, are not delivered.
- Only some seconds of each video, from a list with start and end times or a dataset such as AudioSet or Kinetics?
  [youtube-dataset-downloader](https://github.com/founden-bot/youtube-dataset-downloader) is built on this and cuts the clips.
- One request at a time in your own app? [video-download-api](https://github.com/founden-bot/video-download-api) is the same
  downloader as a small web server. Already use yt-dlp? The plugin
  [yt-dlp-suprsonic](https://github.com/founden-bot/yt-dlp-suprsonic) leaves your command as it is.
- Prefer no-code in the browser? Bulk-download [Instagram Reels](https://suprsonic.ai/instagram-reels-downloader?utm_source=bulk-video-downloader&utm_medium=readme), transcribe [Instagram Reels](https://suprsonic.ai/instagram-transcript?utm_source=bulk-video-downloader&utm_medium=readme), or reverse-engineer competitor TikTok, Reels & YouTube ads into hooks, scripts, pacing, and scenes at [suprsonic.ai/ad-breakdown](https://suprsonic.ai/ad-breakdown?utm_source=bulk-video-downloader&utm_medium=readme) (`npx video-ad-breakdown`).
- Download only what you have the right to. The sites' own terms apply to you.
- Built on [yt-dlp](https://github.com/yt-dlp/yt-dlp), and not affiliated with it. Made by
  [Suprsonic](https://suprsonic.ai/?utm_source=bulk-video-downloader&utm_medium=readme); questions to support@suprsonic.ai or the
  [issues](https://github.com/founden-bot/bulk-video-downloader/issues).

MIT license.

## Direct S3 / R2 Delivery, 50 Clips for 3 Credits & Credit Packs

- **Direct S3 / Cloudflare R2 / GCS upload (`upload_url`):** Stream finished MP4, MP3, or M4A files straight into your bucket with zero local disk or server egress (`npm install youtube-to-s3` or `npm install youtube-to-r2` or `pip install youtube-to-s3`).
- **Frame-accurate clipping (`start_seconds` / `end_seconds`):** Cut up to **50 clips from one video within 24 hours for 3 credits total** (`npm install video-clip-suprsonic`).
- **Hosted Video MCP (Claude, Codex, Cursor, ChatGPT):** `https://suprsonic.ai/v1/mcp/video` ([Setup](https://suprsonic.ai/mcp?utm_source=github&utm_medium=readme&utm_campaign=bulk-video-gh)).
- **Prepaid packs (valid 12 months, no subscription) & Pro plan (failed calls cost 0 credits):**
  - [Starter Pack ($9 once, 500 credits)](https://suprsonic.ai/get-api-key?buy_pack=starter_500&utm_source=github&utm_medium=readme&utm_campaign=bulk-video-gh): ~166 MP4s or 250 audio files
  - [Builder Pack ($25 once, 2,000 credits)](https://suprsonic.ai/get-api-key?buy_pack=builder_2000&utm_source=github&utm_medium=readme&utm_campaign=bulk-video-gh): ~666 MP4s or 1,000 audio files
  - [Pro Plan ($29/mo, 2,000 credits/mo, 7-day free trial)](https://suprsonic.ai/plans?plan=pro&utm_source=github&utm_medium=readme&utm_campaign=bulk-video-gh)