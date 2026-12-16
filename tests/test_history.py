import tempfile
import unittest
from pathlib import Path

from videofetch.core.history import HistoryEntry, HistoryManager


class HistoryManagerTests(unittest.TestCase):
    def test_add_and_load_history(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            hm = HistoryManager(Path(td) / "history.json")
            entry = HistoryEntry.create(
                title="Test Video",
                url="https://example.com/watch?v=1",
                download_path="/tmp/video.mp4",
                file_size=1234,
                status="success",
            )
            hm.add_entry(entry)
            entries = hm.load()
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0].title, "Test Video")
            self.assertEqual(entries[0].status, "success")
            self.assertEqual(entries[0].file_size, 1234)

    def test_load_corrupt_history_returns_empty(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "history.json"
            p.write_text("{not json", encoding="utf-8")
            hm = HistoryManager(p)
            self.assertEqual(hm.load(), [])

    def test_clear_history(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            hm = HistoryManager(Path(td) / "history.json")
            hm.add_entry(HistoryEntry.create(title="A", url="u", download_path="p", file_size=None, status="failed"))
            hm.clear()
            self.assertEqual(hm.load(), [])


if __name__ == "__main__":
    unittest.main()
