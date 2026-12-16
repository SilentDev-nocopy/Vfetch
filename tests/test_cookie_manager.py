import os
import tempfile
import unittest
from pathlib import Path

from videofetch.core.cookie_manager import CookieManager


class CookieManagerTests(unittest.TestCase):
    def test_validate_netscape_cookie_file_accepts_valid_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "cookies.txt"
            p.write_text(
                "# Netscape HTTP Cookie File\n"
                ".example.com\tTRUE\t/\tTRUE\t0\tname\tvalue\n",
                encoding="utf-8",
            )
            cm = CookieManager(Path(td) / "stored.txt")
            ok, msg = cm.validate_netscape_cookie_file(p)
            self.assertTrue(ok, msg)

    def test_validate_rejects_empty_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "cookies.txt"
            p.write_text("", encoding="utf-8")
            cm = CookieManager(Path(td) / "stored.txt")
            ok, _ = cm.validate_netscape_cookie_file(p)
            self.assertFalse(ok)

    def test_import_cookie_file_copies_and_sets_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "cookies.txt"
            src.write_text(
                "# Netscape HTTP Cookie File\n"
                ".example.com\tTRUE\t/\tTRUE\t0\tname\tvalue\n",
                encoding="utf-8",
            )
            dest = Path(td) / "config" / "cookies.txt"
            cm = CookieManager(dest)
            ok, msg = cm.import_cookie_file(src)
            self.assertTrue(ok, msg)
            self.assertTrue(dest.exists())
            self.assertEqual(dest.read_text(encoding="utf-8"), src.read_text(encoding="utf-8"))
            mode = os.stat(dest).st_mode & 0o777
            self.assertEqual(mode, 0o600)


if __name__ == "__main__":
    unittest.main()
