"""Configuration management for VideoFetch."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from videofetch.config.settings import (
    CONFIG_DIR,
    CONFIG_FILE,
    COOKIES_FILE,
    DEFAULT_SETTINGS,
)


def _toml_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _format_toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return f'"{_toml_escape(value)}"'
    raise TypeError(f"Unsupported TOML value type: {type(value)!r}")


def _dumps_toml(data: dict[str, dict[str, Any]]) -> str:
    lines: list[str] = []
    for section, values in data.items():
        lines.append(f"[{section}]")
        for key, value in values.items():
            lines.append(f"{key} = {_format_toml_value(value)}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


@dataclass
class AppConfig:
    """In-memory application configuration."""

    settings: dict[str, Any] = field(default_factory=lambda: dict(DEFAULT_SETTINGS))
    auth: dict[str, Any] = field(
        default_factory=lambda: {
            "method": "none",  # none | browser | file
            "browser": "",
            "profile": "",
            "cookies_path": "",
        }
    )

    @property
    def download_dir(self) -> Path:
        path = Path(str(self.settings.get("download_dir", DEFAULT_SETTINGS["download_dir"]))).expanduser()
        # Keep relative paths (like ".") relative to the current working directory.
        return path

    @property
    def is_configured(self) -> bool:
        method = self.auth.get("method", "none")
        if method == "browser":
            return bool(self.auth.get("browser"))
        if method == "file":
            path = Path(str(self.auth.get("cookies_path", ""))).expanduser()
            return path.is_file()
        return False

    def auth_summary(self) -> str:
        method = self.auth.get("method", "none")
        if method == "browser":
            browser = str(self.auth.get("browser") or "browser")
            profile = str(self.auth.get("profile") or "Default")
            return f"Configured ({browser}, {profile})"
        if method == "file":
            return "Configured (cookies.txt)"
        return "Not configured"

    def to_dict(self) -> dict[str, dict[str, Any]]:
        return {"settings": dict(self.settings), "auth": dict(self.auth)}


class ConfigManager:
    """Loads and persists application configuration."""

    def __init__(self, config_dir: Path = CONFIG_DIR, config_file: Path = CONFIG_FILE) -> None:
        self.config_dir = config_dir
        self.config_file = config_file

    def ensure_dirs(self) -> None:
        self.config_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.config_dir, 0o700)
        except OSError:
            pass

    def load(self) -> AppConfig:
        self.ensure_dirs()
        config = AppConfig()
        if not self.config_file.exists():
            return config
        try:
            with self.config_file.open("rb") as f:
                data = tomllib.load(f)
        except (OSError, tomllib.TOMLDecodeError):
            # Corrupt config: keep defaults but don't crash the app.
            return config

        settings = data.get("settings", {})
        auth = data.get("auth", {})
        if isinstance(settings, dict):
            merged = dict(DEFAULT_SETTINGS)
            merged.update({k: v for k, v in settings.items() if k in DEFAULT_SETTINGS})
            # Migrate old hardcoded default to CWD-based default.
            old_default = str(Path.home() / "Videos" / "VideoFetch")
            if str(merged.get("download_dir", "")) == old_default:
                merged["download_dir"] = "."
            config.settings = merged
        if isinstance(auth, dict):
            config.auth.update({k: v for k, v in auth.items() if k in config.auth})
        return config

    def save(self, config: AppConfig) -> None:
        self.ensure_dirs()
        data = config.to_dict()
        # Preserve the configured path as-is (e.g. "." for current working directory).
        data["settings"]["download_dir"] = str(config.settings.get("download_dir", DEFAULT_SETTINGS["download_dir"]))
        if data["auth"].get("cookies_path"):
            data["auth"]["cookies_path"] = str(Path(str(data["auth"]["cookies_path"])).expanduser())
        text = _dumps_toml(data)
        tmp = self.config_file.with_suffix(".tmp")
        tmp.write_text(text, encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(self.config_file)
        try:
            os.chmod(self.config_file, 0o600)
        except OSError:
            pass

    def ensure_download_dir(self, config: AppConfig) -> Path:
        path = config.download_dir
        path.mkdir(parents=True, exist_ok=True)
        return path

    def reset_auth(self, config: AppConfig) -> AppConfig:
        config.auth = {"method": "none", "browser": "", "profile": "", "cookies_path": ""}
        # Remove managed cookies file if present.
        if COOKIES_FILE.exists():
            try:
                COOKIES_FILE.unlink()
            except OSError:
                pass
        self.save(config)
        return config
