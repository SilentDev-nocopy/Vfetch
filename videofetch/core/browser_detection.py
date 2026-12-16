"""Browser detection helpers for cookie extraction."""

from __future__ import annotations

import configparser
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from videofetch.config.settings import BROWSER_DISPLAY_NAMES, CHROMIUM_BROWSERS, SUPPORTED_BROWSERS


@dataclass(frozen=True)
class BrowserInfo:
    """Represents an installed browser."""

    key: str
    name: str
    profiles: list[str]

    @property
    def supports_profiles(self) -> bool:
        return self.key in CHROMIUM_BROWSERS


def _config_home() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))


def _browser_config_dirs() -> dict[str, list[Path]]:
    cfg = _config_home()
    home = Path.home()
    return {
        "brave": [cfg / "BraveSoftware" / "Brave-Browser"],
        "firefox": [home / ".mozilla" / "firefox", home / "snap" / "firefox" / "common" / ".mozilla" / "firefox"],
        "chromium": [cfg / "chromium", home / "snap" / "chromium" / "common" / "chromium"],
        "chrome": [cfg / "google-chrome", cfg / "google-chrome-beta", cfg / "google-chrome-unstable"],
        "vivaldi": [cfg / "vivaldi", cfg / "vivaldi-snapshot"],
        "edge": [cfg / "microsoft-edge", cfg / "microsoft-edge-beta", cfg / "microsoft-edge-dev"],
    }


def _browser_executables() -> dict[str, list[str]]:
    return {
        "brave": ["brave-browser", "brave", "brave-browser-stable"],
        "firefox": ["firefox"],
        "chromium": ["chromium", "chromium-browser"],
        "chrome": ["google-chrome-stable", "google-chrome", "chrome"],
        "vivaldi": ["vivaldi-stable", "vivaldi"],
        "edge": ["microsoft-edge-stable", "microsoft-edge", "microsoft-edge-dev"],
    }


def _is_installed(browser_key: str) -> bool:
    for exe in _browser_executables().get(browser_key, []):
        if shutil.which(exe):
            return True
    for path in _browser_config_dirs().get(browser_key, []):
        if path.exists():
            return True
    return False


def _detect_chromium_profiles(paths: list[Path]) -> list[str]:
    profiles: list[str] = []
    for base in paths:
        if not base.is_dir():
            continue
        # Common profile dirs: Default, Profile 1, Profile 2...
        for child in sorted(base.iterdir()):
            if not child.is_dir():
                continue
            name = child.name
            if name == "Default" or name.startswith("Profile "):
                cookies_db = child / "Cookies"  # typical location
                # Accept profile even if Cookies DB missing; yt-dlp may still work.
                if name not in profiles:
                    profiles.append(name)
                _ = cookies_db  # keep intent explicit
        # Also parse Local State for profile info if available.
        local_state = base / "Local State"
        if local_state.exists():
            # Avoid JSON parsing dependency complexity; profile dirs already give us enough.
            pass
    if not profiles:
        profiles = ["Default"]
    # Stable ordering: Default first, then Profile N numerically.
    def sort_key(p: str) -> tuple[int, str]:
        if p == "Default":
            return (0, p)
        if p.startswith("Profile "):
            try:
                return (int(p.split()[-1]), p)
            except ValueError:
                return (999, p)
        return (500, p)

    return sorted(set(profiles), key=sort_key)


def _detect_firefox_profiles(paths: list[Path]) -> list[str]:
    profiles: list[str] = []
    for base in paths:
        ini = base / "profiles.ini"
        if not ini.exists():
            continue
        parser = configparser.ConfigParser()
        try:
            parser.read(ini)
        except (configparser.Error, OSError):
            continue
        for section in parser.sections():
            if not section.lower().startswith("profile"):
                continue
            name = parser.get(section, "Name", fallback="").strip()
            path = parser.get(section, "Path", fallback="").strip()
            is_default = parser.get(section, "Default", fallback="0").strip() == "1"
            label = name or Path(path).name or "default"
            if is_default and label not in profiles:
                profiles.insert(0, label)
            elif label and label not in profiles:
                profiles.append(label)
    # Firefox profile selection is less predictable across yt-dlp versions;
    # expose detected names but default to "default" when none found.
    if not profiles:
        profiles = ["default-release", "default"]
    # Deduplicate preserving order.
    seen: set[str] = set()
    out: list[str] = []
    for p in profiles:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


def detect_profiles(browser_key: str) -> list[str]:
    """Detect available profiles for a browser."""
    paths = _browser_config_dirs().get(browser_key, [])
    if browser_key in CHROMIUM_BROWSERS:
        return _detect_chromium_profiles(paths)
    if browser_key == "firefox":
        return _detect_firefox_profiles(paths)
    return []


def detect_installed_browsers() -> list[BrowserInfo]:
    """Return installed browsers in preferred order."""
    found: list[BrowserInfo] = []
    for key in SUPPORTED_BROWSERS:
        if not _is_installed(key):
            continue
        profiles = detect_profiles(key)
        found.append(BrowserInfo(key=key, name=BROWSER_DISPLAY_NAMES.get(key, key.title()), profiles=profiles))
    return found


def get_browser_display_name(key: str) -> str:
    return BROWSER_DISPLAY_NAMES.get(key, key.title())
