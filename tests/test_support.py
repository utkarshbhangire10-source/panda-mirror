import unittest
import tempfile
from pathlib import Path

from panda_mirror_core import (
    is_valid_saved_endpoint,
    is_verified_release_asset,
    parse_devices,
    release_asset_for,
    valid_endpoint,
    version_key,
)
from tools.fetch_runtime import asset_for, safe_member_path


class DeviceParsingTests(unittest.TestCase):
    def test_device_states_are_parsed_without_header(self):
        self.assertEqual(
            parse_devices(
                "List of devices attached\n"
                "USB123 device product:phone\n"
                "192.168.1.4:5555 unauthorized\n"
                "offline-serial offline\n"
            ),
            [
                ("USB123", "device"),
                ("192.168.1.4:5555", "unauthorized"),
                ("offline-serial", "offline"),
            ],
        )

    def test_endpoint_validation_rejects_argument_injection(self):
        with self.assertRaises(ValueError):
            valid_endpoint("phone; rm -rf /", "5555")
        with self.assertRaises(ValueError):
            valid_endpoint("192.168.1.4", "0")

    def test_ipv6_endpoint_is_bracketed(self):
        self.assertEqual(valid_endpoint("[fd00::1]", "03700"), "[fd00::1]:3700")
        self.assertTrue(is_valid_saved_endpoint("[fd00::1]:3700"))
        self.assertFalse(is_valid_saved_endpoint("192.168.1.1:99999"))


class RuntimeAssetTests(unittest.TestCase):
    def test_supported_official_runtime_assets(self):
        self.assertEqual(
            asset_for("Windows", "AMD64", "v5.2"),
            "scrcpy-win64-v5.2.zip",
        )
        self.assertEqual(
            asset_for("Darwin", "arm64", "v5.2"),
            "scrcpy-macos-aarch64-v5.2.tar.gz",
        )
        self.assertEqual(
            asset_for("Linux", "x86_64", "v5.2"),
            "scrcpy-linux-x86_64-v5.2.tar.gz",
        )
        with self.assertRaises(RuntimeError):
            asset_for("Linux", "aarch64", "v5.2")

    def test_archive_path_traversal_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            with self.assertRaises(RuntimeError):
                safe_member_path(root, "../../outside.txt")

    def test_update_release_must_match_platform_and_have_published_digest(self):
        release_assets = [
            {
                "name": "PandaMirror-macos-ARM64.dmg",
                "browser_download_url": "https://github.com/acme/panda/releases/download/v1/PandaMirror-macos-ARM64.dmg",
                "digest": "sha256:" + "a" * 64,
                "size": 1024,
            }
        ]
        asset = release_asset_for(release_assets, "Darwin", "arm64")
        self.assertIsNotNone(asset)
        self.assertTrue(is_verified_release_asset(asset))
        self.assertIsNone(release_asset_for(release_assets, "Linux", "aarch64"))
        self.assertFalse(
            is_verified_release_asset(
                {
                    **asset,
                    "browser_download_url": "https://example.com/payload",
                }
            )
        )

    def test_version_comparison_uses_numeric_components(self):
        self.assertGreater(version_key("v0.10.0"), version_key("v0.9.9"))


if __name__ == "__main__":
    unittest.main()
