"""CLI entrypoint for VideoFetch."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from videofetch.config.settings import APP_NAME, APP_VERSION, BROWSER_DISPLAY_NAMES, COOKIES_FILE
from videofetch.core.authentication import get_auth_status
from videofetch.core.browser_detection import detect_installed_browsers
from videofetch.core.config_manager import AppConfig, ConfigManager
from videofetch.core.cookie_manager import CookieManager
from videofetch.core.downloader import DownloadProgress, check_authentication, download_video
from videofetch.core.history import HistoryEntry, HistoryManager


class CLIError(Exception):
    """Safe user-facing error."""


def _eprint(*args: object) -> None:
    print(*args, file=sys.stderr)


def _ok(msg: str) -> None:
    print(msg)


def _warn(msg: str) -> None:
    _eprint(f"Warning: {msg}")


def _err(msg: str) -> None:
    _eprint(f"Error: {msg}")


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


def _format_age(seconds: float) -> str:
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds}s ago"
    minutes, sec = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes}m ago"
    hours, minutes = divmod(minutes, 60)
    if hours < 48:
        return f"{hours}h {minutes}m ago"
    days, hours = divmod(hours, 24)
    return f"{days}d {hours}h ago"


def _cookie_file_info(config: AppConfig) -> str:
    method = str(config.auth.get("method", "none"))
    if method != "file":
        return ""
    raw = str(config.auth.get("cookies_path", "") or "")
    if not raw:
        return "cookies file: (not set)"
    path = Path(raw).expanduser()
    if not path.exists():
        return f"cookies file: {path} (missing)"
    try:
        mtime = path.stat().st_mtime
        import time
        age = _format_age(time.time() - mtime)
        return f"cookies file: {path} (updated {age})"
    except Exception:
        return f"cookies file: {path}"


def _print_progress(progress: DownloadProgress) -> None:
    if progress.status == "downloading":
        total = _format_bytes(progress.total_bytes)
        downloaded = _format_bytes(progress.downloaded_bytes)
        line = (
            f"\r[{progress.percent:5.1f}%] {downloaded}/{total} "
            f"@ {_format_speed(progress.speed)} ETA {_format_eta(progress.eta)}"
        )
        sys.stderr.write(line.ljust(100))
        sys.stderr.flush()
    elif progress.status == "starting":
        _eprint(progress.message or "Starting...")
    elif progress.status == "postprocessing":
        if progress.message:
            sys.stderr.write("\r" + (" " * 100) + "\r")
            _eprint(progress.message)
    elif progress.status == "finished":
        sys.stderr.write("\r" + (" " * 100) + "\r")
        _eprint(progress.message or "Download complete.")


def _yt_dlp_version() -> str:
    try:
        import yt_dlp  # type: ignore

        return str(getattr(yt_dlp.version, "__version__", "unknown"))
    except Exception:
        return "not installed"


def _apply_download_overrides(cfg: AppConfig, args: argparse.Namespace) -> AppConfig:
    # Work on the same object (loaded fresh per command) but make overrides explicit.
    if getattr(args, "output_dir", None):
        cfg.settings["download_dir"] = str(Path(args.output_dir).expanduser())
    if getattr(args, "format", None):
        cfg.settings["preferred_format"] = args.format
    if getattr(args, "resolution", None):
        cfg.settings["max_resolution"] = args.resolution
    if getattr(args, "subs", False):
        cfg.settings["embed_subtitles"] = True
    if getattr(args, "thumbnail", False):
        cfg.settings["embed_thumbnail"] = True
    if getattr(args, "playlist", None) is True:
        cfg.settings["download_playlist"] = True
    if getattr(args, "no_playlist", None) is True:
        cfg.settings["download_playlist"] = False
    cookies_override = getattr(args, "cookies", None)
    if cookies_override:
        cpath = Path(str(cookies_override)).expanduser()
        cfg.auth = {"method": "file", "browser": "", "profile": "", "cookies_path": str(cpath)}
    return cfg


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def _read_url_list_file(path_str: str) -> list[str]:
    path = Path(path_str).expanduser()
    if not path.exists() or not path.is_file():
        raise CLIError(f"URL list file not found: {path}")
    urls: list[str] = []
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        urls.append(line)
    return urls


def _collect_download_urls(args: argparse.Namespace) -> list[str]:
    urls: list[str] = []
    for item in getattr(args, "urls", []) or []:
        if item:
            urls.append(str(item).strip())
    batch_file = getattr(args, "batch_file", None)
    if batch_file:
        urls.extend(_read_url_list_file(str(batch_file)))
    # Deduplicate exact duplicates while preserving order.
    seen: set[str] = set()
    out: list[str] = []
    for u in urls:
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def cmd_download(args: argparse.Namespace) -> int:
    cfg_mgr = ConfigManager()
    cfg = _apply_download_overrides(cfg_mgr.load(), args)
    cfg_mgr.ensure_download_dir(cfg)
    hm = HistoryManager()

    status = get_auth_status(cfg)
    _eprint(f"{APP_NAME} v{APP_VERSION}")
    _eprint(f"Auth: {status.summary}")
    cookie_info = _cookie_file_info(cfg)
    if cookie_info:
        _eprint(cookie_info.capitalize())
    _eprint(f"Save to: {cfg.download_dir.resolve()}")
    if not status.configured:
        _warn("No authentication configured. Some videos may require cookies.")
        _eprint("Tip: run `vfetch setup` to configure cookies once.")

    urls = _collect_download_urls(args)
    if not urls:
        raise CLIError("URL is required. Example: vfetch \"https://www.youtube.com/watch?v=...\"")

    # Fast preflight auth check for batch downloads to avoid wasting time on every URL.
    if len(urls) > 1 and status.configured:
        _eprint("Checking authentication before batch download...")
        pre = check_authentication(urls[0], cfg)
        if pre.ok:
            _eprint("Auth check: OK")
        elif pre.auth_related:
            _err(f"Auth check failed: {pre.message}")
            _eprint("Fix cookies first, then retry the batch:")
            _eprint("  1. vfetch auth import /path/to/cookies.txt")
            _eprint("  2. vfetch auth check " + urls[0])
            return 1
        else:
            _warn(f"Auth precheck could not confirm access: {pre.message}")
            _eprint("Continuing with downloads...")

    ok_count = 0
    fail_count = 0
    for idx, url in enumerate(urls, start=1):
        if not (url.startswith("http://") or url.startswith("https://")):
            _err(f"URL must start with http:// or https://: {url}")
            fail_count += 1
            continue
        if len(urls) > 1:
            _eprint("")
            _eprint(f"[{idx}/{len(urls)}] {url}")

        result = download_video(url, cfg, progress_callback=_print_progress)

        hm.add_entry(
            HistoryEntry.create(
                title=result.title or "Unknown",
                url=result.url,
                download_path=result.file_path or str(cfg.download_dir),
                file_size=result.file_size,
                status="success" if result.success else "failed",
                error=result.error or "",
            )
        )

        if result.success:
            ok_count += 1
            _ok(f"Title: {result.title}")
            _ok(f"Saved to: {result.file_path}")
            if result.file_size:
                _ok(f"Size: {_format_bytes(result.file_size)}")
            continue

        fail_count += 1
        _err(result.error)
        if result.auth_related:
            _eprint("")
            _eprint("What to try:")
            low = (result.error or "").lower()
            if "decrypt" in low or "keyring" in low:
                _eprint("  1. Import cookies.txt:   vfetch auth import /path/to/cookies.txt")
                _eprint("  2. Check auth:           vfetch auth check <url>")
                _eprint("  3. Cookie help:          vfetch help cookies")
            elif "not a bot" in low or "expired" in low:
                _eprint("  1. Export fresh cookies.txt from your logged-in browser")
                _eprint("  2. Import it:            vfetch auth import /path/to/cookies.txt")
                _eprint("  3. Check auth:           vfetch auth check <url>")
                _eprint("  4. Cookie help:          vfetch help cookies")
            else:
                _eprint("  1. Check auth:           vfetch auth check <url>")
                _eprint("  2. Re-import cookies:    vfetch auth import /path/to/cookies.txt")
                _eprint("  3. Update yt-dlp:        ./.venv/bin/pip install -U yt-dlp   (or: pip install -U yt-dlp)")
                _eprint("  4. Cookie help:          vfetch help cookies")
        else:
            low = (result.error or "").lower()
            if "format" in low or "ejs" in low or "js challenge" in low:
                _eprint("")
                _eprint("What to try:")
                _eprint("  1. Update yt-dlp:  ./.venv/bin/pip install -U yt-dlp")
                _eprint("  2. Install Node.js (for YouTube JS challenges): sudo pacman -S nodejs")
                _eprint("  3. Retry the URL with vfetch")

    if len(urls) > 1:
        _eprint("")
        _eprint(f"Summary: {ok_count} succeeded, {fail_count} failed, {len(urls)} total")

    return 0 if fail_count == 0 else 1


def cmd_status(args: argparse.Namespace) -> int:
    cfg = ConfigManager().load()
    auth = get_auth_status(cfg)
    ffmpeg = shutil.which("ffmpeg") or shutil.which("ffmpeg4")
    ytdlp = _yt_dlp_version()

    print(f"{APP_NAME} v{APP_VERSION}")
    print(f"yt-dlp: {ytdlp}")
    print(f"ffmpeg: {ffmpeg or 'not found'}")
    print(f"Auth: {auth.summary}")
    print(f"  {auth.detail}")
    cookie_info = _cookie_file_info(cfg)
    if cookie_info:
        print(f"  {cookie_info}")
    print(f"Download dir: {cfg.download_dir.resolve()} (setting: {cfg.settings.get('download_dir', '.')})")
    print(f"Format: {cfg.settings.get('preferred_format', 'mp4')}")
    print(f"Max resolution: {cfg.settings.get('max_resolution', 'best')}")
    print(f"Config: {ConfigManager().config_file}")
    return 0


def cmd_setup(args: argparse.Namespace) -> int:
    """Interactive/simple auth setup."""
    cfg_mgr = ConfigManager()
    cfg = cfg_mgr.load()

    # Non-interactive path.
    if getattr(args, "browser", None):
        return _save_browser_auth(cfg_mgr, cfg, args.browser, getattr(args, "profile", None) or "Default")
    if getattr(args, "cookies_file", None):
        return _import_cookies_file(cfg_mgr, cfg, args.cookies_file)

    browsers = detect_installed_browsers()
    _ok(f"{APP_NAME} setup")
    _ok("Configure cookies/authentication (needed for some YouTube/site videos).")
    _ok("")
    _ok("  1. Use browser cookies (recommended)")
    _ok("     - Uses cookies from your browser profile via yt-dlp (no manual export).")
    _ok("     - Be logged into the site in that browser/profile.")
    _ok("     - If you get a browser DB lock error, close the browser and retry.")
    _ok("")
    _ok("  2. Import cookies.txt file")
    _ok("     - Install the browser extension: \"Get cookies.txt LOCALLY\".")
    _ok("     - Log into the site, then export cookies in Netscape cookies.txt format.")
    _ok("     - Give the exported file path here; VideoFetch copies it securely.")
    _ok("")
    _ok("  3. Skip (no authentication)")
    _ok("")
    _ok("Security: cookies can grant account access. Never share cookies.txt.")
    _ok("More help: vfetch help cookies")
    _ok("")

    choice = input("Select [1-3, Enter=1]: ").strip() or "1"
    if choice == "3":
        cfg.auth = {"method": "none", "browser": "", "profile": "", "cookies_path": ""}
        cfg_mgr.save(cfg)
        CookieManager().remove_cookies_file()
        _ok("Authentication skipped. You can run `vfetch setup` later.")
        return 0

    if choice == "2":
        _ok("")
        _ok("Cookie file import guide:")
        _ok("  1) Open the site in your browser and make sure you're logged in.")
        _ok("  2) Use \"Get cookies.txt LOCALLY\" to export as Netscape cookies.txt.")
        _ok("  3) Enter the file path below (example: ~/Downloads/cookies.txt).")
        path = input("Path to cookies.txt: ").strip()
        if not path:
            raise CLIError("No file path provided.")
        return _import_cookies_file(cfg_mgr, cfg, path)

    if choice != "1":
        raise CLIError("Invalid choice. Use 1, 2, or 3.")

    if not browsers:
        _warn("No supported browsers detected.")
        _eprint("Manual option: export cookies as Netscape cookies.txt and run:")
        _eprint("  vfetch auth import /path/to/cookies.txt")
        _eprint("Help: vfetch help cookies")
        return 1

    _ok("")
    _ok("Detected browsers (pick the one/profile where you're logged in):")
    for i, b in enumerate(browsers, start=1):
        profiles = ", ".join(b.profiles) if b.profiles else "Default"
        _ok(f"  {i}. {b.name} ({b.key})  profiles: {profiles}")
    _ok("")

    pick = input("Select browser number or name [1]: ").strip() or "1"
    selected = None
    if pick.isdigit():
        idx = int(pick)
        if 1 <= idx <= len(browsers):
            selected = browsers[idx - 1]
    if selected is None:
        key = pick.lower()
        for b in browsers:
            if b.key == key or b.name.lower() == key:
                selected = b
                break
    if selected is None:
        # Allow manual browser key even if not detected.
        _warn(f"Browser '{pick}' was not in the detected list. Saving it anyway.")
        return _save_browser_auth(cfg_mgr, cfg, pick, "Default")

    default_profile = "Default"
    if "Default" in selected.profiles:
        default_profile = "Default"
    elif selected.profiles:
        default_profile = selected.profiles[0]

    profile_prompt = f"Profile [{default_profile}] (common: Default / Profile 1): "
    profile = input(profile_prompt).strip() or default_profile
    return _save_browser_auth(cfg_mgr, cfg, selected.key, profile)


def _save_browser_auth(cfg_mgr: ConfigManager, cfg: AppConfig, browser: str, profile: str) -> int:
    browser = browser.strip().lower()
    profile = (profile or "Default").strip() or "Default"
    if not browser:
        raise CLIError("Browser name is required. Example: vfetch auth browser brave Default")

    available = {b.key for b in detect_installed_browsers()}
    if available and browser not in available:
        _warn(f"'{browser}' was not detected as installed. Saving anyway.")

    cfg.auth = {"method": "browser", "browser": browser, "profile": profile, "cookies_path": ""}
    CookieManager().remove_cookies_file()
    cfg_mgr.save(cfg)
    _ok(f"Saved browser authentication: {BROWSER_DISPLAY_NAMES.get(browser, browser)} ({profile})")
    _ok("This will be reused for future downloads.")
    return 0


def _import_cookies_file(cfg_mgr: ConfigManager, cfg: AppConfig, file_path: str) -> int:
    source = Path(file_path).expanduser()
    ok, msg = CookieManager().import_cookie_file(source)
    if not ok:
        raise CLIError(msg)
    cfg.auth = {"method": "file", "browser": "", "profile": "", "cookies_path": str(COOKIES_FILE)}
    cfg_mgr.save(cfg)
    _ok(msg)
    _ok(f"Stored at: {COOKIES_FILE}")
    return 0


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
        print("Tip: import cookies.txt instead: vfetch auth import /path/to/cookies.txt")
        return 0
    for b in browsers:
        profiles = ", ".join(b.profiles) if b.profiles else "(no profiles detected)"
        print(f"- {b.key}: {b.name} | profiles: {profiles}")
    return 0


def cmd_auth_browser(args: argparse.Namespace) -> int:
    cfg_mgr = ConfigManager()
    cfg = cfg_mgr.load()
    return _save_browser_auth(cfg_mgr, cfg, args.browser, args.profile or "Default")


def cmd_auth_import(args: argparse.Namespace) -> int:
    cfg_mgr = ConfigManager()
    cfg = cfg_mgr.load()
    return _import_cookies_file(cfg_mgr, cfg, args.file)


def cmd_auth_check(args: argparse.Namespace) -> int:
    cfg_mgr = ConfigManager()
    cfg = cfg_mgr.load()
    status = get_auth_status(cfg)
    _eprint(f"Auth: {status.summary}")
    cookie_info = _cookie_file_info(cfg)
    if cookie_info:
        _eprint(cookie_info)

    url = (args.url or "").strip()
    if not url:
        raise CLIError("URL is required. Example: vfetch auth check https://www.youtube.com/watch?v=...")

    _eprint(f"Checking authentication with: {url}")
    res = check_authentication(url, cfg)
    if res.ok:
        _ok(res.message)
        return 0

    _err(res.message)
    if res.auth_related:
        low = (res.message + " " + res.detail).lower()
        _eprint("")
        _eprint("What to try:")
        if "decrypt" in low or "keyring" in low or "could not be decrypted" in low:
            _eprint("  1. Import cookies.txt instead: vfetch auth import /path/to/cookies.txt")
            _eprint("  2. Then recheck:               vfetch auth check <url>")
        else:
            _eprint("  1. Export fresh cookies.txt from your logged-in browser")
            _eprint("  2. Import it:                  vfetch auth import /path/to/cookies.txt")
            _eprint("  3. Recheck:                    vfetch auth check <url>")
        _eprint("  Help: vfetch help cookies")
    return 1


def cmd_auth_clear(args: argparse.Namespace) -> int:
    cfg_mgr = ConfigManager()
    cfg = cfg_mgr.load()
    cfg_mgr.reset_auth(cfg)
    _ok("Authentication cleared.")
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


def cmd_config_path(args: argparse.Namespace) -> int:
    mgr = ConfigManager()
    print(f"config_dir = {mgr.config_dir}")
    print(f"config_file = {mgr.config_file}")
    print(f"cookies_file = {COOKIES_FILE}")
    print(f"history_file = {HistoryManager().history_file}")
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
        raise CLIError("No settings changed. Use `vfetch config set --help` to see options.")

    cfg_mgr.save(cfg)
    cfg_mgr.ensure_download_dir(cfg)
    _ok("Settings saved.")
    return 0


def cmd_history(args: argparse.Namespace) -> int:
    hm = HistoryManager()
    if args.clear:
        hm.clear()
        _ok("History cleared.")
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


def cmd_cookies_help(args: argparse.Namespace) -> int:
    print(
        f"""
{APP_NAME} - Cookie Help

Some videos require authentication (age-restricted, members-only, bot checks).
{APP_NAME} can reuse your browser cookies so you only configure this once.

EASIEST WAY
  vfetch setup

MANUAL: Browser cookie extraction
  1. List detected browsers:
       vfetch auth browsers
  2. Save your browser/profile:
       vfetch auth browser brave Default
  3. Test it:
       vfetch auth check "https://www.youtube.com/watch?v=..."
  4. Download as usual:
       vfetch "https://..."

This uses yt-dlp's built-in cookies-from-browser mechanism (no custom decryption).

MANUAL: Import cookies.txt (Netscape format) - BEST FALLBACK
  1. Install a browser extension like "Get cookies.txt LOCALLY".
  2. Log into the target site in your browser.
  3. Export cookies in Netscape cookies.txt format.
  4. Import the file:
       vfetch auth import /path/to/cookies.txt
  5. Verify:
       vfetch auth check "https://www.youtube.com/watch?v=..."

Tips
  - Brave/Chrome/Chromium/Vivaldi/Edge profiles are usually Default, Profile 1, etc.
  - On Linux, Brave/Chromium cookie extraction may fail with decrypt/keyring errors.
    If that happens, use cookies.txt import (most reliable).
  - If you see "Sign in to confirm you're not a bot", your cookies are stale/blocked.
    Export fresh cookies.txt from a logged-in browser and import again.
  - If extraction fails due to locked DB, close the browser and retry.
  - One-off test without changing saved config:
       vfetch --cookies /path/to/cookies.txt "https://..."

Security warning
  Cookies may grant access to your authenticated accounts.
  Never share your cookies.txt file or upload it to third-party services.
  {APP_NAME} stores imported cookies locally in ~/.config/videofetch/ with restrictive permissions.
""".strip()
    )
    return 0


def _add_download_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("-o", "--output-dir", help="Download directory for this command")
    parser.add_argument("-f", "--format", choices=["mp4", "webm", "best"], help="Preferred format")
    parser.add_argument("-r", "--resolution", choices=["best", "2160", "1440", "1080", "720", "480", "360"], help="Max resolution")
    parser.add_argument("--subs", action="store_true", help="Embed subtitles when available")
    parser.add_argument("--thumbnail", action="store_true", help="Embed thumbnail (requires ffmpeg)")
    parser.add_argument("--playlist", action="store_true", help="Allow playlist download for playlist URLs")
    parser.add_argument("--no-playlist", action="store_true", help="Force single-video download")
    parser.add_argument("--cookies", help="Use a specific cookies.txt file for this command only")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vfetch",
        description=f"{APP_NAME} - simple CLI video downloader (yt-dlp)",
        epilog=(
            "Examples:\n"
            "  vfetch \"https://www.youtube.com/watch?v=...\"\n"
            "  vfetch dl URL1 URL2 URL3\n"
            "  vfetch setup\n"
            "  vfetch auth browser brave Default\n"
            "  vfetch config set --download-dir ~/Videos/VideoFetch\n"
            "  vfetch history\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="store_true", help="Show version and exit")
    sub = parser.add_subparsers(dest="command")

    # download (explicit)
    p_dl = sub.add_parser("download", help="Download one or more video URLs", aliases=["dl"])
    p_dl.add_argument("urls", nargs="+", help="Video URL(s)")
    p_dl.add_argument("-i", "--batch-file", help="Text file with one URL per line (# comments allowed)")
    _add_download_options(p_dl)
    p_dl.set_defaults(func=cmd_download)

    # setup (easy auth wizard)
    p_setup = sub.add_parser(
        "setup",
        help="Configure authentication (interactive)",
        description=(
            "Configure cookie authentication for downloads.\n\n"
            "Recommended: use browser cookies (yt-dlp cookiesfrombrowser).\n"
            "Alternative: import a Netscape cookies.txt exported by a browser extension\n"
            "such as 'Get cookies.txt LOCALLY'."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p_setup.add_argument("--browser", help="Browser key (brave, firefox, chrome, chromium, vivaldi, edge)")
    p_setup.add_argument("--profile", default="Default", help="Browser profile (default: Default)")
    p_setup.add_argument("--cookies-file", help="Import a Netscape cookies.txt file instead of browser mode")
    p_setup.set_defaults(func=cmd_setup)

    # status
    p_status = sub.add_parser("status", help="Show current status/config summary")
    p_status.set_defaults(func=cmd_status)

    # auth
    p_auth = sub.add_parser("auth", help="Manage authentication/cookies")
    auth_sub = p_auth.add_subparsers(dest="auth_command")

    p_auth_show = auth_sub.add_parser("show", help="Show current auth status")
    p_auth_show.set_defaults(func=cmd_auth_show)

    p_auth_browsers = auth_sub.add_parser("browsers", help="List detected browsers and profiles", aliases=["list"])
    p_auth_browsers.set_defaults(func=cmd_auth_browsers)

    p_auth_browser = auth_sub.add_parser("browser", help="Use browser cookies via yt-dlp", aliases=["use", "use-browser", "setup-browser"])
    p_auth_browser.add_argument("browser", help="Browser key (brave, firefox, chrome, chromium, vivaldi, edge)")
    p_auth_browser.add_argument("profile", nargs="?", default="Default", help="Browser profile (default: Default)")
    p_auth_browser.set_defaults(func=cmd_auth_browser)

    p_auth_import = auth_sub.add_parser("import", help="Import a Netscape cookies.txt file", aliases=["import-cookies"])
    p_auth_import.add_argument("file", help="Path to cookies.txt")
    p_auth_import.set_defaults(func=cmd_auth_import)

    p_auth_check = auth_sub.add_parser("check", help="Quickly verify cookies/auth work for a URL")
    p_auth_check.add_argument("url", help="Video URL to test (no download)")
    p_auth_check.set_defaults(func=cmd_auth_check)

    p_auth_clear = auth_sub.add_parser("clear", help="Clear saved authentication")
    p_auth_clear.set_defaults(func=cmd_auth_clear)

    # config
    p_cfg = sub.add_parser("config", help="View or change settings")
    cfg_sub = p_cfg.add_subparsers(dest="config_command")

    p_cfg_show = cfg_sub.add_parser("show", help="Show current config")
    p_cfg_show.set_defaults(func=cmd_config_show)

    p_cfg_path = cfg_sub.add_parser("path", help="Show config/history file paths")
    p_cfg_path.set_defaults(func=cmd_config_path)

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
    p_hist.add_argument("-n", "--limit", type=int, default=20, help="Number of entries to show (default: 20)")
    p_hist.add_argument("--clear", action="store_true", help="Clear history")
    p_hist.set_defaults(func=cmd_history)

    # help topics
    p_help = sub.add_parser("help", help="Show help (or topic help)")
    p_help.add_argument("topic", nargs="?", choices=["cookies", "auth"], help="Help topic")
    p_help.set_defaults(func=lambda args: cmd_cookies_help(args) if args.topic in {"cookies", "auth"} else (parser.print_help() or 0))

    return parser


def _normalize_argv(argv: list[str]) -> list[str]:
    out = list(argv)
    if not out:
        return out

    known_commands = {"download", "dl", "setup", "status", "auth", "config", "history", "help"}

    # Alias: `vfetch auth use brave Default` -> `vfetch auth browser ...`
    if len(out) >= 2 and out[0] == "auth" and out[1] in {"use", "set"}:
        out[1] = "browser"

    # Convenience: `vfetch <url> [url2 ...]` => download
    if out and not out[0].startswith("-") and out[0] not in known_commands:
        out = ["download", *out]
    return out


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    raw = list(argv) if argv is not None else sys.argv[1:]
    argv_list = _normalize_argv(raw)

    try:
        args = parser.parse_args(argv_list)

        if getattr(args, "version", False):
            print(f"{APP_NAME} {APP_VERSION}")
            return 0

        func = getattr(args, "func", None)
        if func is None:
            # Bare subcommands
            if getattr(args, "command", None) == "auth":
                return cmd_auth_show(args)
            if getattr(args, "command", None) == "config":
                return cmd_config_show(args)
            parser.print_help()
            return 0

        return int(func(args))
    except CLIError as exc:
        _err(str(exc))
        return 2
    except (KeyboardInterrupt, EOFError):
        _err("Cancelled.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
