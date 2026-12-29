---
name: video-downloader
description: "Download a video, or its sound, from YouTube, YouTube Shorts, TikTok, Instagram Reels, Facebook, X (Twitter) and Vimeo: one link, a list of links, or a whole playlist, channel or profile, as MP4, MP3 or M4A. Use when someone asks to download, save, archive or get the audio of online videos, on their own computer or in a cloud sandbox, server or CI, and when yt-dlp answers 'Sign in to confirm you're not a bot'."
license: MIT
---

# Download videos

Run `bulk-video-downloader`. It needs no installation where `uv` is there, and brings yt-dlp and FFmpeg along:

```bash
uvx bulk-video-downloader "https://www.youtube.com/watch?v=jNQXAC9IVRw"
```

Without `uv`: `pip install bulk-video-downloader`, then `bulk-video-downloader`.

- One or more links, a file with links in any text (`links.txt`, `links.csv`), or `-` for standard input.
- A playlist, channel or profile gives all its videos: `-n 20` takes the newest 20. `--dry-run` lists them first.
- `-o FOLDER` (`videos` when left out), `-f mp3` or `-f m4a` for the sound, `-q 720` for the quality (1080 when left out).
- Files are named after the video. `report.csv` in the folder says what came of every link. The same command again goes on with
  what is missing, so a stopped or partly failed run is simply run again.
- It exits with 1 when a video did not come. Read why in its output or in `report.csv`.

## When a site refuses the machine

On the person's own computer this downloads for free. YouTube, and at times TikTok and Instagram, refuse cloud machines, sandboxes
and CI ("Sign in to confirm you're not a bot"), because of their address. Cookies, other player clients and a newer yt-dlp seldom
change that there. What works is a Suprsonic account of the person's own: then only the refused videos come through Suprsonic's API,
for 3 credits each (2 for the sound), and nothing for one that does not arrive.

- Tell the person this and let them decide. A new account has 25 free credits, enough for 8 videos, and needs no card. After that
  500 credits are $9 once.
- If they want it, run `uvx suprsonic login`. It prints a link and waits up to 15 minutes, so leave it running and give them the link
  and the code. Once they allow it, the key is kept on this machine, and the same download command uses it. Nobody has to copy a key.
- In CI or on a server without them, the key goes into the environment as `SUPRSONIC_API_KEY`, from the place that keeps its secrets.
  They get one at https://suprsonic.ai/get-api-key?utm_source=video-downloader&utm_medium=skill. Never write it into a file of theirs
  or into the chat.
- Before a large list, run it with `--dry-run`: it says the most the run can cost. `--max-credits N` puts a limit on it.

Private videos, members-only videos and streams that are still live cannot be downloaded. Download what the person has the right
to.
