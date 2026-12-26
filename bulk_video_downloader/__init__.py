"""Download many videos from a list of links: YouTube, Shorts, TikTok, Instagram Reels, Facebook, X, Vimeo and every
other site yt-dlp reads. Also on a server those sites block.

    from bulk_video_downloader import download

    for video in download(["https://www.youtube.com/watch?v=jNQXAC9IVRw"], out="videos", quality="720"):
        print(video.status, video.file)

yt-dlp does the work, free. Only a video its site refuses to this machine goes through Suprsonic's API
(https://suprsonic.ai), and only when SUPRSONIC_API_KEY holds a key.
"""

from .engine import (
    AUDIO_CREDITS,
    FORMATS,
    QUALITIES,
    VIDEO_CREDITS,
    Budget,
    Video,
    download,
    expand,
    fetch,
    links_in,
)

__version__ = "0.1.11"
__all__ = ["AUDIO_CREDITS", "FORMATS", "QUALITIES", "VIDEO_CREDITS", "Budget", "Video", "download", "expand", "fetch",
           "links_in", "__version__"]
