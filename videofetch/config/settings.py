"""Application constants and default settings."""

from __future__ import annotations

from pathlib import Path

APP_NAME = "VideoFetch"
APP_VERSION = "1.0.0"
APP_TAGLINE = "Personal Video Downloader"

CONFIG_DIR = Path.home() / ".config" / "videofetch"
CONFIG_FILE = CONFIG_DIR / "config.toml"
COOKIES_FILE = CONFIG_DIR / "cookies.txt"
HISTORY_FILE = CONFIG_DIR / "history.json"

# Default: current working directory (where vfetch is run)
DEFAULT_DOWNLOAD_DIR = Path(".")

DEFAULT_SETTINGS: dict[str, object] = {
    "download_dir": ".",
    "preferred_format": "mp4",  # mp4, webm, best
    "max_resolution": "best",  # best, 2160, 1440, 1080, 720, 480, 360
    "embed_subtitles": False,
    "embed_thumbnail": False,
    "download_playlist": False,
    "concurrent_fragments": 1,
}

SUPPORTED_BROWSERS = [
    "brave",
    "firefox",
    "chromium",
    "chrome",
    "vivaldi",
    "edge",
]

BROWSER_DISPLAY_NAMES = {
    "brave": "Brave",
    "firefox": "Firefox",
    "chromium": "Chromium",
    "chrome": "Google Chrome",
    "vivaldi": "Vivaldi",
    "edge": "Microsoft Edge",
}

CHROMIUM_BROWSERS = {"brave", "chromium", "chrome", "vivaldi", "edge"}
