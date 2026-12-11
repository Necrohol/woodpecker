import importlib.util
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "update-upstream-releases.py"
SPEC = importlib.util.spec_from_file_location("update_upstream_releases", SCRIPT)
update_upstream_releases = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(update_upstream_releases)


class WoodpeckerReleaseTests(unittest.TestCase):
    def test_release_tag_regex_accepts_stable_tag(self):
        match = update_upstream_releases.VERSION_RE.fullmatch("v3.21.0")
        self.assertIsNotNone(match)
        self.assertEqual(match.group("version"), "3.21.0")

    def test_release_tag_regex_rejects_prerelease_tag(self):
        self.assertIsNone(
            update_upstream_releases.VERSION_RE.fullmatch("v3.21.0-rc.1")
        )

    def test_manifest_line_has_gentoo_dist_format(self):
        line = update_upstream_releases.manifest_line(
            "woodpecker-agent_linux_amd64.tar.gz", b"test"
        )
        self.assertTrue(line.startswith("DIST woodpecker-agent_linux_amd64.tar.gz 4 "))
        self.assertIn("BLAKE2B ", line)
        self.assertIn("SHA512 ", line)


if __name__ == "__main__":
    unittest.main()
