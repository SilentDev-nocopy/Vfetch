"""Cookie import and storage management."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from videofetch.config.settings import COOKIES_FILE


class CookieManager:
    """Handles storing and validating cookie files."""

    def __init__(self, cookies_file: Path = COOKIES_FILE) -> None:
        self.cookies_file = cookies_file

    def ensure_parent(self) -> None:
        self.cookies_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.cookies_file.parent, 0o700)
        except OSError:
            pass

    def has_cookies_file(self) -> bool:
        return self.cookies_file.is_file() and self.cookies_file.stat().st_size > 0

    def validate_netscape_cookie_file(self, path: Path) -> tuple[bool, str]:
        """Basic validation for Netscape cookies.txt format."""
        if not path.exists() or not path.is_file():
            return False, "The selected file does not exist."
        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
        except OSError as e:
            return False, f"Could not read the file: {e}"

        lines = [line.strip() for line in content.splitlines() if line.strip()]
        if not lines:
            return False, "The file is empty."

        has_header = any(line.startswith("# Netscape HTTP Cookie File") for line in lines[:5])
        data_lines = [line for line in lines if not line.startswith("#")]
        if not data_lines:
            return False, "The file does not contain any cookie entries."

        # Netscape format usually has 7 tab-separated fields.
        malformed = 0
        for line in data_lines[:50]:
            parts = line.split("\t")
            if len(parts) != 7:
                malformed += 1
        if malformed == len(data_lines[:50]) and not has_header:
            return False, "This does not look like a Netscape cookies.txt file."

        if malformed > 0 and malformed == len(data_lines[:50]):
            return False, "Cookie entries appear malformed. Export in Netscape format."

        return True, "Cookie file looks valid."

    def import_cookie_file(self, source: Path) -> tuple[bool, str]:
        """Copy a cookies.txt file into the app config directory securely."""
        source = source.expanduser()
        ok, msg = self.validate_netscape_cookie_file(source)
        if not ok:
            return False, msg

        self.ensure_parent()
        tmp = self.cookies_file.with_suffix(".tmp")
        try:
            shutil.copy2(source, tmp)
            os.chmod(tmp, 0o600)
            tmp.replace(self.cookies_file)
            os.chmod(self.cookies_file, 0o600)
        except OSError as e:
            try:
                if tmp.exists():
                    tmp.unlink()
            except OSError:
                pass
            return False, f"Failed to import cookie file: {e}"
        return True, "Cookies imported successfully."

    def remove_cookies_file(self) -> None:
        try:
            if self.cookies_file.exists():
                self.cookies_file.unlink()
        except OSError:
            pass

    def get_cookie_file_path(self) -> Path:
        return self.cookies_file
