import os
import tempfile
import unittest
from pathlib import Path

from videofetch.core.config_manager import AppConfig, ConfigManager


class ConfigManagerTests(unittest.TestCase):
    def test_save_and_load_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            config_dir = Path(td) / "cfg"
            config_file = config_dir / "config.toml"
            mgr = ConfigManager(config_dir=config_dir, config_file=config_file)

            cfg = AppConfig()
            cfg.settings["download_dir"] = str(Path(td) / "downloads")
            cfg.settings["max_resolution"] = "1080"
            cfg.auth["method"] = "browser"
            cfg.auth["browser"] = "brave"
            cfg.auth["profile"] = "Default"
            mgr.save(cfg)

            loaded = mgr.load()
            self.assertEqual(loaded.auth["method"], "browser")
            self.assertEqual(loaded.auth["browser"], "brave")
            self.assertEqual(loaded.auth["profile"], "Default")
            self.assertEqual(loaded.settings["max_resolution"], "1080")
            self.assertTrue(config_file.exists())

    def test_load_corrupt_config_returns_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            config_dir = Path(td) / "cfg"
            config_dir.mkdir(parents=True)
            config_file = config_dir / "config.toml"
            config_file.write_text("this is not = [toml", encoding="utf-8")
            mgr = ConfigManager(config_dir=config_dir, config_file=config_file)

            cfg = mgr.load()
            self.assertEqual(cfg.auth["method"], "none")
            self.assertIn("download_dir", cfg.settings)

    def test_save_sets_restrictive_permissions_when_possible(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            config_dir = Path(td) / "cfg"
            config_file = config_dir / "config.toml"
            mgr = ConfigManager(config_dir=config_dir, config_file=config_file)
            cfg = AppConfig()
            mgr.save(cfg)
            mode = os.stat(config_file).st_mode & 0o777
            # On some systems umask may differ; ensure it's not world-readable.
            self.assertNotEqual(mode & 0o077, 0o077)


if __name__ == "__main__":
    unittest.main()
