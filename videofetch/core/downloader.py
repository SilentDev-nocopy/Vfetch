"""yt-dlp download wrapper used by the CLI."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from videofetch.config.settings import DEFAULT_SETTINGS
from videofetch.core.authentication import build_cookie_args
from videofetch.core.config_manager import AppConfig


class DownloadError(Exception):
    """User-facing download error."""

    def __init__(self, message: str, *, auth_related: bool = False, original: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.auth_related = auth_related
        self.original = original


@dataclass
class DownloadProgress:
    status: str = "idle"  # idle | starting | downloading | postprocessing | finished | error
    title: str = ""
    url: str = ""
    percent: float = 0.0
    downloaded_bytes: int = 0
    total_bytes: int | None = None
    speed: float | None = None
    eta: int | None = None
    filename: str = ""
    message: str = ""


@dataclass
class DownloadResult:
    success: bool
    title: str
    url: str
    file_path: str
    file_size: int | None
    error: str = ""
    auth_related: bool = False
    info: dict[str, Any] = field(default_factory=dict)


ProgressCallback = Callable[[DownloadProgress], None]


def _is_auth_error(message: str) -> bool:
    m = message.lower()
    simple = [
        "sign in to confirm",
        "login required",
        "logged in",
        "authentication required",
        "cookies are no longer valid",
        "cookies have likely expired",
        "this content isn't available, try signing in",
        "members-only",
        "private video",
        "age-restricted",
        "use --cookies",
    ]
    if any(s in m for s in simple):
        return True
    if "cookie" in m and ("expired" in m or "invalid" in m or "refresh" in m):
        return True
    if "confirm you" in m and "bot" in m:
        return True
    return False


def humanize_yt_dlp_error(exc: Exception) -> DownloadError:
    """Convert yt-dlp exceptions into friendly messages."""
    raw = str(exc).strip() or exc.__class__.__name__
    low = raw.lower()

    if "unsupported url" in low or "no suitable extractor" in low:
        return DownloadError("This URL is not supported by yt-dlp.", original=raw)
    if "is not a valid url" in low:
        return DownloadError("That doesn't look like a valid URL.", original=raw)
    if "video unavailable" in low or "unavailable" in low and "youtube" in low:
        return DownloadError("This video is unavailable.", original=raw)
    if "private video" in low:
        return DownloadError("This video is private. You may need valid account cookies to access it.", auth_related=True, original=raw)
    if "age" in low and "restricted" in low:
        return DownloadError("This video is age-restricted. Refresh your browser cookies and try again.", auth_related=True, original=raw)
    if "members-only" in low or "join this channel" in low:
        return DownloadError("This video is members-only. Use cookies from an account with access.", auth_related=True, original=raw)
    if "geo restricted" in low or "not available in your country" in low:
        return DownloadError("This video is restricted in your region.", original=raw)
    if "requested format is not available" in low:
        return DownloadError("The requested format/resolution is not available for this video.", original=raw)
    if "ffmpeg" in low or "ffprobe" in low or "merger" in low and "not found" in low:
        return DownloadError("FFmpeg is required for this download/merge but was not found. Install ffmpeg and try again.", original=raw)
    if "no space left on device" in low:
        return DownloadError("Not enough disk space to complete the download.", original=raw)
    if "network is unreachable" in low or "name or service not known" in low or "temporary failure in name resolution" in low:
        return DownloadError("Network error: could not reach the server. Check your connection.", original=raw)
    if "timed out" in low or "timeout" in low:
        return DownloadError("The connection timed out. Please try again.", original=raw)
    if "http error 429" in low:
        return DownloadError("The site is rate-limiting requests (HTTP 429). Wait a bit and try again.", original=raw)
    if "http error 403" in low:
        if _is_auth_error(raw):
            return DownloadError(
                "Access was denied (HTTP 403). Your cookies may be expired; refresh them and try again.",
                auth_related=True,
                original=raw,
            )
        return DownloadError(
            "Access was denied (HTTP 403). The site may be blocking this request. "
            "Try updating yt-dlp (pip install -U yt-dlp), then retry. "
            "If it persists, configure browser cookies (vfetch auth setup-browser --browser brave --profile Default) "
            "or import cookies.txt (vfetch help-cookies).",
            auth_related=True,
            original=raw,
        )
    if "http error 404" in low:
        return DownloadError("The video was not found (HTTP 404).", original=raw)
    if _is_auth_error(raw):
        return DownloadError(
            "Authentication failed or cookies appear expired. Refresh your cookies and try again.",
            auth_related=True,
            original=raw,
        )

    # Fall back to a trimmed yt-dlp message.
    cleaned = raw.splitlines()[-1]
    cleaned = cleaned.replace("ERROR:", "").strip()
    if len(cleaned) > 220:
        cleaned = cleaned[:217] + "..."
    return DownloadError(cleaned or "Download failed.", original=raw)


def _format_selector(config: AppConfig) -> str:
    pref = str(config.settings.get("preferred_format", DEFAULT_SETTINGS["preferred_format"]))
    max_res = str(config.settings.get("max_resolution", DEFAULT_SETTINGS["max_resolution"]))

    height_filter = ""
    if max_res.isdigit():
        height_filter = f"[height<={max_res}]"

    if pref == "webm":
        # Prefer webm/vp9/opus when possible, fall back gracefully.
        return (
            f"bestvideo{height_filter}[ext=webm]+bestaudio[ext=webm]/"
            f"bestvideo{height_filter}+bestaudio/"
            f"best{height_filter}[ext=webm]/best{height_filter}/best"
        )
    if pref == "best":
        return f"bestvideo{height_filter}+bestaudio/best{height_filter}/best"

    # mp4 default
    return (
        f"bestvideo{height_filter}[ext=mp4]+bestaudio[ext=m4a]/"
        f"bestvideo{height_filter}+bestaudio/"
        f"best{height_filter}[ext=mp4]/best{height_filter}/best"
    )


def _build_ydl_options(config: AppConfig, progress_hook: ProgressCallback) -> dict[str, Any]:
    download_dir = Path(str(config.settings.get("download_dir", DEFAULT_SETTINGS["download_dir"]))).expanduser()
    download_dir.mkdir(parents=True, exist_ok=True)

    outtmpl = str(download_dir / "%(title).200s [%(id)s].%(ext)s")
    opts: dict[str, Any] = {
        "outtmpl": {"default": outtmpl},
        "format": _format_selector(config),
        "noplaylist": not bool(config.settings.get("download_playlist", False)),
        "progress_hooks": [lambda d: _dispatch_progress_hook(d, progress_hook)],
        "postprocessor_hooks": [lambda d: _dispatch_postprocessor_hook(d, progress_hook)],
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "restrictfilenames": False,
        "windowsfilenames": True,
        "overwrites": False,
        "continuedl": True,
        "ignoreerrors": False,
        "retries": 3,
        "fragment_retries": 3,
        "concurrent_fragment_downloads": int(config.settings.get("concurrent_fragments", 1) or 1),
        "merge_output_format": "mp4" if str(config.settings.get("preferred_format", "mp4")) == "mp4" else None,
        "final_ext": "mp4" if str(config.settings.get("preferred_format", "mp4")) == "mp4" else None,
    }

    # Subtitles / thumbnail options
    if bool(config.settings.get("embed_subtitles", False)):
        opts.update(
            {
                "writesubtitles": True,
                "writeautomaticsub": True,
                "subtitlesformat": "best",
                "embedsubtitles": True,
            }
        )
    if bool(config.settings.get("embed_thumbnail", False)):
        opts.update({"writethumbnail": True, "embedthumbnail": True})
        # Ensure mp3 thumbnail embedding etc. doesn't interfere; mostly for video.
        postprocessors = list(opts.get("postprocessors", []))
        # yt-dlp handles thumbnail embedding via postprocessors when embedthumbnail is True in many cases,
        # but add explicit postprocessor for robustness.
        postprocessors.append({"key": "EmbedThumbnail"})
        if bool(config.settings.get("embed_subtitles", False)):
            postprocessors.append({"key": "FFmpegEmbedSubtitle"})
        opts["postprocessors"] = postprocessors
    elif bool(config.settings.get("embed_subtitles", False)):
        postprocessors = list(opts.get("postprocessors", []))
        postprocessors.append({"key": "FFmpegEmbedSubtitle"})
        opts["postprocessors"] = postprocessors

    # Auth
    opts.update(build_cookie_args(config))

    # Remove None values (yt-dlp dislikes some None options)
    return {k: v for k, v in opts.items() if v is not None}


def _dispatch_progress_hook(data: dict[str, Any], callback: ProgressCallback) -> None:
    status = str(data.get("status", ""))
    info = data.get("info_dict") or {}
    title = str(info.get("title") or data.get("filename") or "Video")
    filename = str(data.get("filename") or "")

    if status == "downloading":
        total = data.get("total_bytes") or data.get("total_bytes_estimate")
        downloaded = int(data.get("downloaded_bytes") or 0)
        total_int = int(total) if total else None
        percent = (downloaded / total_int * 100.0) if total_int else 0.0
        # yt-dlp sometimes provides _percent_str; prefer computed when total known.
        callback(
            DownloadProgress(
                status="downloading",
                title=title,
                percent=max(0.0, min(100.0, percent)),
                downloaded_bytes=downloaded,
                total_bytes=total_int,
                speed=float(data["speed"]) if data.get("speed") else None,
                eta=int(data["eta"]) if data.get("eta") is not None else None,
                filename=filename,
                message="Downloading...",
            )
        )
    elif status == "finished":
        total = data.get("total_bytes") or data.get("downloaded_bytes")
        total_int = int(total) if total else None
        callback(
            DownloadProgress(
                status="postprocessing",
                title=title,
                percent=100.0,
                downloaded_bytes=int(data.get("downloaded_bytes") or (total_int or 0)),
                total_bytes=total_int,
                filename=filename,
                message="Download finished. Processing file...",
            )
        )


def _dispatch_postprocessor_hook(data: dict[str, Any], callback: ProgressCallback) -> None:
    status = str(data.get("status", ""))
    info = data.get("info_dict") or {}
    title = str(info.get("title") or "Video")
    if status == "started":
        callback(DownloadProgress(status="postprocessing", title=title, percent=100.0, message="Post-processing..."))
    elif status == "finished":
        callback(DownloadProgress(status="postprocessing", title=title, percent=100.0, message="Post-processing complete."))


def check_ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None or shutil.which("ffmpeg4") is not None


def download_video(
    url: str,
    config: AppConfig,
    *,
    progress_callback: ProgressCallback | None = None,
) -> DownloadResult:
    """Download a video (blocking). Run this in a worker thread."""
    url = url.strip()
    if not url:
        return DownloadResult(False, "", url, "", None, error="Please enter a video URL.")

    def emit(progress: DownloadProgress) -> None:
        if progress_callback:
            progress.url = url
            if not progress.title:
                progress.title = progress.title or ""
            progress_callback(progress)

    emit(DownloadProgress(status="starting", url=url, message="Starting download..."))

    try:
        import yt_dlp  # type: ignore
    except Exception as e:
        return DownloadResult(
            False,
            "",
            url,
            "",
            None,
            error=f"yt-dlp is not installed or could not be imported: {e}",
        )

    ydl_opts = _build_ydl_options(config, emit)

    # If merge/embed likely needed, warn early with clearer message when ffmpeg missing.
    needs_ffmpeg = True  # safest default because merges are common
    if needs_ffmpeg and not check_ffmpeg_available():
        # Don't block all downloads; yt-dlp may still succeed for pre-merged formats.
        # But give a clear error only if it fails later. We just note it here.
        pass

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            if info is None:
                raise DownloadError("No video information was returned.")
            # Handle playlists (when enabled) by taking first entry for summary.
            title = str(info.get("title") or "Video")
            file_path = ""
            file_size: int | None = None

            if "requested_downloads" in info and info["requested_downloads"]:
                rd = info["requested_downloads"][0]
                file_path = str(rd.get("filepath") or rd.get("filename") or "")
                file_size = rd.get("filesize") or rd.get("filesize_approx")
            else:
                # For playlists, ydl.prepare_filename may not be meaningful; use download dir.
                if info.get("entries"):
                    entries = [e for e in info.get("entries", []) if e]
                    if entries:
                        first = entries[0]
                        title = str(info.get("title") or first.get("title") or "Playlist")
                        # Try to compute a path from first entry
                        try:
                            file_path = ydl.prepare_filename(first)
                        except Exception:
                            file_path = str(Path(str(config.settings.get("download_dir"))).expanduser())
                    else:
                        file_path = str(Path(str(config.settings.get("download_dir"))).expanduser())
                else:
                    try:
                        file_path = ydl.prepare_filename(info)
                    except Exception:
                        file_path = str(Path(str(config.settings.get("download_dir"))).expanduser())

            if file_path:
                p = Path(file_path)
                if p.exists() and p.is_file():
                    file_size = p.stat().st_size
                elif p.exists() and p.is_dir():
                    # playlist case
                    file_size = None

            result = DownloadResult(
                success=True,
                title=title,
                url=url,
                file_path=file_path,
                file_size=int(file_size) if isinstance(file_size, (int, float)) and file_size else None,
                info={k: info.get(k) for k in ("id", "webpage_url", "uploader", "duration", "resolution") if k in info},
            )
            emit(DownloadProgress(status="finished", title=title, percent=100.0, filename=file_path, message="Download complete."))
            return result
    except DownloadError as e:
        emit(DownloadProgress(status="error", message=e.message))
        return DownloadResult(False, "", url, "", None, error=e.message, auth_related=e.auth_related)
    except Exception as e:
        friendly = humanize_yt_dlp_error(e)
        # Add a hint when ffmpeg missing and message smells like postprocessing/merge.
        if not check_ffmpeg_available() and ("ffmpeg" in friendly.original.lower() or "postprocess" in friendly.original.lower() or "merge" in friendly.original.lower()):
            friendly = DownloadError(
                "FFmpeg is required to merge or post-process this download. Install ffmpeg and try again.",
                auth_related=friendly.auth_related,
                original=friendly.original,
            )
        emit(DownloadProgress(status="error", message=friendly.message))
        return DownloadResult(False, "", url, "", None, error=friendly.message, auth_related=friendly.auth_related)
