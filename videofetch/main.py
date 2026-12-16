"""CLI entrypoint for VideoFetch."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from videofetch.config.settings import (
    APP_NAME,
    APP_VERSION,
    BROWSER_DISPLAY_NAMES,
    COOKIES_FILE,
    DEFAULT_SETTINGS,
)
from videofetch.core.authentication import get_auth_status
from videofetch.core.browser_detection import detect_installed_browsers
from videofetch.core.config_manager import AppConfig, ConfigManager
from videofetch.core.cookie_manager import CookieManager
from videofetch.core.downloader import DownloadProgress, download_video
from videofetch.core.history import HistoryEntry, HistoryManager


def _eprint(*args: object) -> None:
    print(*args, file=sys.stderr)


def _format_bytes(num: float | int | None) -> str:
    if num is None:
        return "?"
    size = float(num)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            if unit == "B":
                return f"{int(size)} {unit}"
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def _format_speed(speed: float | None) -> str:
    if not speed:
        return "-"
    return f"{_format_bytes(speed)}/s"


def _format_eta(seconds: int | None) -> str:
    if seconds is None:
        return "-"
    m, s = divmod(max(0, int(seconds)), 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h:d}h{m:02d}m{s:02d}s"
    if m:
        return f"{m:d}m{s:02d}s"
    return f"{s:d}s"


def _print_progress(progress: DownloadProgress) -> None:
    if progress.status == "downloading":
        total = _format_bytes(progress.total_bytes)
        downloaded = _format_bytes(progress.downloaded_bytes)
        line = (
            f"\r[{progress.percent:5.1f}%] {downloaded}/{total} "
            f"@ {_format_speed(progress.speed)} ETA {_format_eta(progress.eta)}"
        )
        # Pad to clear previous longer line.
        sys.stderr.write(line.ljust(100))
        sys.stderr.flush()
    elif progress.status == "starting":
        _eprint(progress.message or "Starting...")
    elif progress.status == "postprocessing":
        # End the progress line before printing postprocess messages.
        if progress.message:
            sys.stderr.write("\r" + (" " * 100) + "\r")
            _eprint(progress.message)
    elif progress.status == "finished":
        sys.stderr.write("\r" + (" " * 100) + "\r")
        _eprint(progress.message or "Download complete.")


def cmd_download(args: argparse.Namespace) -> int:
    cfg_mgr = ConfigManager()
    cfg = cfg_mgr.load()
    cfg_mgr.ensure_download_dir(cfg)
    hm = HistoryManager()


    _eprint(f"{APP_NAME} v{APP_VERSION}")
    status = get_auth_status(cfg)
    _eprint(f"Auth: {status.summary}")
    if not status.configured:
        _eprint("Warning: No authentication configured. Some videos may require cookies.")
        _eprint("Run `videofetch auth setup-browser` or `videofetch auth import-cookies <file>`.")

    url = args.url
    if not url:
        _eprint("Error: URL is required.")
        return 2

    result = download_video(url, cfg, progress_callback=_print_progress)

    entry = HistoryEntry.create(
        title=result.title or "Unknown",
        url=result.url,
        download_path=result.file_path or str(cfg.download_dir),
        file_size=result.file_size,
        status="success" if result.success else "failed",
        error=result.error or "",
    )
    hm.add_entry(entry)

    if result.success:
        print(f"Title: {result.title}")
        print(f"Saved to: {result.file_path}")
        if result.file_size:
            print(f"Size: {_format_bytes(result.file_size)}")
        return 0

    _eprint(f"Error: {result.error}")
    if result.auth_related:
        _eprint("Hint: This may be caused by expired/missing cookies or YouTube anti-bot checks.")
        _eprint("  - Update yt-dlp:            ./.venv/bin/pip install -U yt-dlp   (or: pip install -U yt-dlp)")
        _eprint("  - Configure browser cookies: vfetch auth setup-browser --browser brave --profile Default")
        _eprint("  - Or import cookies.txt:    vfetch auth import-cookies /path/to/cookies.txt")
        _eprint("  - See help:                 vfetch help-cookies")
    return 1


def cmd_auth_show(args: argparse.Namespace) -> int:
    cfg = ConfigManager().load()
    status = get_auth_status(cfg)
    print(f"Configured: {'yes' if status.configured else 'no'}")
    print(f"Method: {status.method}")
    print(f"Summary: {status.summary}")
    print(f"Detail: {status.detail}")
    if cfg.auth.get("method") == "browser":
        print(f"Browser: {cfg.auth.get('browser', '')}")
        print(f"Profile: {cfg.auth.get('profile', '')}")
    if cfg.auth.get("method") == "file":
        print(f"Cookies file: {cfg.auth.get('cookies_path', '')}")
    return 0


def cmd_auth_browsers(args: argparse.Namespace) -> int:
    browsers = detect_installed_browsers()
    if not browsers:
        print("No supported browsers detected.")
        return 0
    for b in browsers:
        profiles = ", ".join(b.profiles) if b.profiles else "(no profiles detected)"
        print(f"- {b.key}: {b.name} | profiles: {profiles}")
    return 0


def cmd_auth_setup_browser(args: argparse.Namespace) -> int:
    cfg_mgr = ConfigManager()
    cfg = cfg_mgr.load()
    browser = (args.browser or "").strip().lower()
    profile = (args.profile or "Default").strip()

    available = {b.key for b in detect_installed_browsers()}
    if not browser:
        _eprint("Error: --browser is required (e.g. brave, firefox, chrome).")
        _eprint("Use `videofetch auth browsers` to list detected browsers.")
        return 2
    if available and browser not in available:
        _eprint(f"Warning: '{browser}' was not detected as installed. Saving anyway.")

    cfg.auth = {"method": "browser", "browser": browser, "profile": profile, "cookies_path": ""}
    CookieManager().remove_cookies_file()
    cfg_mgr.save(cfg)
    print(f"Saved browser authentication: {BROWSER_DISPLAY_NAMES.get(browser, browser)} ({profile})")
    print("VideoFetch will reuse this for future downloads.")
    return 0


def cmd_auth_import_cookies(args: argparse.Namespace) -> int:
    cfg_mgr = ConfigManager()
    cfg = cfg_mgr.load()
    source = Path(args.file).expanduser()
    cm = CookieManager()
    ok, msg = cm.import_cookie_file(source)
    if not ok:
        _eprint(f"Error: {msg}")
        return 1
    cfg.auth = {"method": "file", "browser": "", "profile": "", "cookies_path": str(COOKIES_FILE)}
    cfg_mgr.save(cfg)
    print(msg)
    print(f"Stored at: {COOKIES_FILE}")
    return 0


def cmd_auth_clear(args: argparse.Namespace) -> int:
    cfg_mgr = ConfigManager()
    cfg = cfg_mgr.load()
    cfg_mgr.reset_auth(cfg)
    print("Authentication cleared.")
    return 0


def cmd_config_show(args: argparse.Namespace) -> int:
    cfg = ConfigManager().load()
    status = get_auth_status(cfg)
    print(f"Config file: {ConfigManager().config_file}")
    print("[settings]")
    for k, v in cfg.settings.items():
        print(f"{k} = {v}")
    print("[auth]")
    print(f"method = {cfg.auth.get('method','none')}")
    print(f"browser = {cfg.auth.get('browser','')}")
    print(f"profile = {cfg.auth.get('profile','')}")
    print(f"cookies_path = {cfg.auth.get('cookies_path','')}")
    print(f"status = {status.summary}")
    return 0


def cmd_config_set(args: argparse.Namespace) -> int:
    cfg_mgr = ConfigManager()
    cfg = cfg_mgr.load()
    changed = False

    if args.download_dir:
        cfg.settings["download_dir"] = str(Path(args.download_dir).expanduser())
        changed = True
    if args.format:
        cfg.settings["preferred_format"] = args.format
        changed = True
    if args.max_resolution:
        cfg.settings["max_resolution"] = args.max_resolution
        changed = True
    if args.embed_subtitles is not None:
        cfg.settings["embed_subtitles"] = args.embed_subtitles
        changed = True
    if args.embed_thumbnail is not None:
        cfg.settings["embed_thumbnail"] = args.embed_thumbnail
        changed = True
    if args.download_playlist is not None:
        cfg.settings["download_playlist"] = args.download_playlist
        changed = True

    if not changed:
        _eprint("No settings changed. Use --help to see options.")
        return 2

    cfg_mgr.save(cfg)
    cfg_mgr.ensure_download_dir(cfg)
    print("Settings saved.")
    return 0


def cmd_history(args: argparse.Namespace) -> int:
    hm = HistoryManager()
    if args.clear:
        hm.clear()
        print("History cleared.")
        return 0
    entries = hm.load()
    if args.limit:
        entries = entries[: args.limit]
    if not entries:
        print("No download history.")
        return 0
    for e in entries:
        status = "OK" if e.status == "success" else "FAILED"
        size = _format_bytes(e.file_size) if e.file_size else "-"
        print(f"[{status}] {e.downloaded_at} | {e.title}")
        print(f"  URL: {e.url}")
        print(f"  Path: {e.download_path} ({size})")
        if e.error:
            print(f"  Error: {e.error}")
    return 0


def cmd_help_cookies(args: argparse.Namespace) -> int:
    print(
        f"""
{APP_NAME} - Cookie Help

Some videos require authentication (age-restricted, members-only, bot checks).
{APP_NAME} can reuse your browser cookies so you only configure this once.

RECOMMENDED: Browser cookie extraction (no manual export)
  1. List detected browsers:
       videofetch auth browsers
  2. Save your browser/profile:
       videofetch auth setup-browser --browser brave --profile Default
  3. Download as usual:
       videofetch download "https://..."

This uses yt-dlp's built-in cookies-from-browser mechanism. No custom cookie decryption.

MANUAL: Import cookies.txt (Netscape format)
  1. Install a browser extension like "Get cookies.txt LOCALLY".
  2. Log into the target site in your browser.
  3. Export cookies in Netscape cookies.txt format.
  4. Import the file:
       videofetch auth import-cookies /path/to/cookies.txt

Browser notes:
  - Brave/Chrome/Chromium/Vivaldi/Edge: profiles are usually Default, Profile 1, etc.
  - Firefox: profile names may differ; if auto extraction fails, use cookies.txt import.
  - If extraction fails due to locked DB, close the browser and retry.

Security warning:
  Cookies may grant access to your authenticated accounts.
  Never share your cookies.txt file or upload it to third-party services.
  {APP_NAME} stores imported cookies locally in ~/.config/videofetch/ with restrictive permissions.

If auth fails after working before, cookies may have expired. Refresh login in the browser
or export a fresh cookies.txt file, then retry.
""".strip()
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="videofetch", description=f"{APP_NAME} - CLI video downloader (yt-dlp)")
    parser.add_argument("--version", action="store_true", help="Show version and exit")
    sub = parser.add_subparsers(dest="command")

    # download
    p_dl = sub.add_parser("download", help="Download a video URL")
    p_dl.add_argument("url", help="Video URL")
    p_dl.add_argument("--allow-no-auth", action="store_true", help=argparse.SUPPRESS)
    p_dl.set_defaults(func=cmd_download)

    # auth
    p_auth = sub.add_parser("auth", help="Manage authentication/cookies")
    auth_sub = p_auth.add_subparsers(dest="auth_command")

    p_auth_show = auth_sub.add_parser("show", help="Show current auth status")
    p_auth_show.set_defaults(func=cmd_auth_show)

    p_auth_browsers = auth_sub.add_parser("browsers", help="List detected browsers and profiles")
    p_auth_browsers.set_defaults(func=cmd_auth_browsers)

    p_auth_setup = auth_sub.add_parser("setup-browser", help="Use browser cookies via yt-dlp")
    p_auth_setup.add_argument("--browser", required=True, help="Browser key (brave, firefox, chrome, chromium, vivaldi, edge)")
    p_auth_setup.add_argument("--profile", default="Default", help="Browser profile (default: Default)")
    p_auth_setup.set_defaults(func=cmd_auth_setup_browser)

    p_auth_import = auth_sub.add_parser("import-cookies", help="Import a Netscape cookies.txt file")
    p_auth_import.add_argument("file", help="Path to cookies.txt")
    p_auth_import.set_defaults(func=cmd_auth_import_cookies)

    p_auth_clear = auth_sub.add_parser("clear", help="Clear saved authentication")
    p_auth_clear.set_defaults(func=cmd_auth_clear)

    # config
    p_cfg = sub.add_parser("config", help="View or change settings")
    cfg_sub = p_cfg.add_subparsers(dest="config_command")

    p_cfg_show = cfg_sub.add_parser("show", help="Show current config")
    p_cfg_show.set_defaults(func=cmd_config_show)

    p_cfg_set = cfg_sub.add_parser("set", help="Update settings")
    p_cfg_set.add_argument("--download-dir", help="Default download directory")
    p_cfg_set.add_argument("--format", choices=["mp4", "webm", "best"], help="Preferred format")
    p_cfg_set.add_argument("--max-resolution", choices=["best", "2160", "1440", "1080", "720", "480", "360"], help="Max resolution")
    p_cfg_set.add_argument("--embed-subtitles", dest="embed_subtitles", action="store_true", help="Embed subtitles")
    p_cfg_set.add_argument("--no-embed-subtitles", dest="embed_subtitles", action="store_false", help="Do not embed subtitles")
    p_cfg_set.add_argument("--embed-thumbnail", dest="embed_thumbnail", action="store_true", help="Embed thumbnail")
    p_cfg_set.add_argument("--no-embed-thumbnail", dest="embed_thumbnail", action="store_false", help="Do not embed thumbnail")
    p_cfg_set.add_argument("--download-playlist", dest="download_playlist", action="store_true", help="Download playlists")
    p_cfg_set.add_argument("--no-download-playlist", dest="download_playlist", action="store_false", help="Download single video only")
    p_cfg_set.set_defaults(func=cmd_config_set, embed_subtitles=None, embed_thumbnail=None, download_playlist=None)

    # history
    p_hist = sub.add_parser("history", help="Show download history")
    p_hist.add_argument("--limit", type=int, default=20, help="Number of entries to show (default: 20)")
    p_hist.add_argument("--clear", action="store_true", help="Clear history")
    p_hist.set_defaults(func=cmd_history)

    # help-cookies
    p_help = sub.add_parser("help-cookies", help="Show cookie setup instructions")
    p_help.set_defaults(func=cmd_help_cookies)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    argv_list = list(argv) if argv is not None else sys.argv[1:]

    # Convenience: `videofetch <url>` as shorthand for download
    if argv_list and not argv_list[0].startswith("-") and argv_list[0] not in {
        "download", "auth", "config", "history", "help-cookies", "help"
    }:
        argv_list = ["download", argv_list[0]] + argv_list[1:]

    args = parser.parse_args(argv_list)

    if args.version:
        print(f"{APP_NAME} {APP_VERSION}")
        return 0

    func = getattr(args, "func", None)
    if func is None:
        # Handle bare `auth` / `config` without subcommand
        if getattr(args, "command", None) == "auth":
            return cmd_auth_show(args)
        if getattr(args, "command", None) == "config":
            return cmd_config_show(args)
        parser.print_help()
        return 0

    return int(func(args))


if __name__ == "__main__":
    raise SystemExit(main())
