import tempfile
import unittest
from pathlib import Path

from app import build_config_line
from bootstrap import BootstrapError, find_cargo, rustup_download_url


class ConfigLineTests(unittest.TestCase):
    def test_formats_valid_settings(self):
        self.assertEqual(
            build_config_line(1.2, 0.18, 700),
            "1.20 0.18 700 1.35 0.18 0",
        )

    def test_pro_mode_unlocks_wider_control_ranges(self):
        self.assertEqual(
            build_config_line(4.5, 0.45, 2200, 1.8, 0.65, pro_mode=True),
            "4.50 0.45 2200 1.80 0.65 1",
        )

    def test_rejects_values_outside_ui_ranges(self):
        with self.assertRaises(ValueError):
            build_config_line(2.0, 0.18, 700)
        with self.assertRaises(ValueError):
            build_config_line(1.2, 0.01, 700)
        with self.assertRaises(ValueError):
            build_config_line(1.2, 0.18, 1200)
        with self.assertRaises(ValueError):
            build_config_line(1.2, 0.18, 700.5)


class BootstrapTests(unittest.TestCase):
    def test_finds_cargo_in_standard_rustup_location(self):
        with tempfile.TemporaryDirectory() as directory:
            cargo = Path(directory) / ".cargo" / "bin" / "cargo"
            cargo.parent.mkdir(parents=True)
            cargo.touch()
            self.assertEqual(find_cargo(path="", home=directory), cargo)

    def test_rustup_download_url_matches_supported_mac_architectures(self):
        self.assertIn("aarch64-apple-darwin", rustup_download_url("arm64"))
        self.assertIn("x86_64-apple-darwin", rustup_download_url("x86_64"))
        with self.assertRaises(BootstrapError):
            rustup_download_url("unsupported")


if __name__ == "__main__":
    unittest.main()
