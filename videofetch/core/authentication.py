"""Authentication configuration helpers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from videofetch.core.config_manager import AppConfig


@dataclass(frozen=True)
class AuthStatus:
    configured: bool
    method: str
    summary: str
    detail: str


def get_auth_status(config: AppConfig) -> AuthStatus:
    """Describe the current authentication configuration."""
    method = str(config.auth.get("method", "none"))
    if method == "browser":
        browser = str(config.auth.get("browser") or "")
        profile = str(config.auth.get("profile") or "Default")
        if browser:
            return AuthStatus(
                configured=True,
                method=method,
                summary=config.auth_summary(),
                detail=f"Using browser cookies from {browser} ({profile}).",
            )
    if method == "file":
        cookies_path = str(config.auth.get("cookies_path") or "")
        if cookies_path and Path(cookies_path).expanduser().is_file():
            return AuthStatus(
                configured=True,
                method=method,
                summary=config.auth_summary(),
                detail=f"Using cookies file: {Path(cookies_path).expanduser()}",
            )
        return AuthStatus(
            configured=False,
            method="none",
            summary="Not configured",
            detail="Cookie file is configured but missing. Re-import or reconfigure authentication.",
        )
    return AuthStatus(
        configured=False,
        method="none",
        summary="Not configured",
        detail="No authentication configured. Some videos may require cookies.",
    )


def build_cookie_args(config: AppConfig) -> dict[str, object]:
    """Build yt-dlp cookie-related options from config."""
    method = str(config.auth.get("method", "none"))
    if method == "browser":
        browser = str(config.auth.get("browser") or "").strip()
        profile = str(config.auth.get("profile") or "").strip()
        if browser:
            # yt-dlp expects "browser" or "browser:profile" (or browser+profile forms depending on platform).
            # The Python API accepts a tuple as well; tuple is safest.
            if profile:
                return {"cookiesfrombrowser": (browser, profile)}
            return {"cookiesfrombrowser": (browser,)}
    if method == "file":
        cookies_path = str(config.auth.get("cookies_path") or "").strip()
        if cookies_path:
            path = Path(cookies_path).expanduser()
            if path.is_file():
                return {"cookiefile": str(path)}
    return {}
