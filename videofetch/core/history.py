"""Download history persistence."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from videofetch.config.settings import HISTORY_FILE


@dataclass
class HistoryEntry:
    """A single download history record."""

    title: str
    url: str
    downloaded_at: str
    download_path: str
    file_size: int | None
    status: str  # success | failed
    error: str = ""

    @classmethod
    def create(
        cls,
        *,
        title: str,
        url: str,
        download_path: str,
        file_size: int | None,
        status: str,
        error: str = "",
    ) -> "HistoryEntry":
        return cls(
            title=title,
            url=url,
            downloaded_at=datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            download_path=download_path,
            file_size=file_size,
            status=status,
            error=error,
        )


class HistoryManager:
    """Loads and saves download history."""

    def __init__(self, history_file: Path = HISTORY_FILE) -> None:
        self.history_file = history_file

    def ensure_parent(self) -> None:
        self.history_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.history_file.parent, 0o700)
        except OSError:
            pass

    def load(self) -> list[HistoryEntry]:
        if not self.history_file.exists():
            return []
        try:
            data = json.loads(self.history_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        if not isinstance(data, list):
            return []
        entries: list[HistoryEntry] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            try:
                entries.append(
                    HistoryEntry(
                        title=str(item.get("title", "Unknown")),
                        url=str(item.get("url", "")),
                        downloaded_at=str(item.get("downloaded_at", "")),
                        download_path=str(item.get("download_path", "")),
                        file_size=item.get("file_size") if isinstance(item.get("file_size"), int) else None,
                        status=str(item.get("status", "unknown")),
                        error=str(item.get("error", "")),
                    )
                )
            except Exception:
                continue
        return entries

    def save(self, entries: list[HistoryEntry]) -> None:
        self.ensure_parent()
        payload: list[dict[str, Any]] = [asdict(e) for e in entries]
        tmp = self.history_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(self.history_file)
        try:
            os.chmod(self.history_file, 0o600)
        except OSError:
            pass

    def add_entry(self, entry: HistoryEntry, limit: int = 200) -> list[HistoryEntry]:
        entries = self.load()
        entries.insert(0, entry)
        if limit > 0:
            entries = entries[:limit]
        self.save(entries)
        return entries

    def clear(self) -> None:
        self.save([])
