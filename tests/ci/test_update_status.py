"""Only current automation proposals produce acceptance notifications."""

import importlib.util
import os
import unittest

spec = importlib.util.spec_from_file_location("report_status", os.environ["STATUS_SCRIPT"])
status = importlib.util.module_from_spec(spec)
spec.loader.exec_module(status)


class Acceptance(unittest.TestCase):
    def setUp(self):
        self.payload = {
            "pullRequest": {
                "headRef": "automation/updates",
                "baseRef": "main",
                "headRev": "current",
                "url": "https://github.com/owner/project/pull/1",
                "isFork": False,
                "merged": False,
            },
            "build": {"rev": "current", "url": "https://nixbot.example/builds/1"},
        }

    def notice(self, kind):
        return status.acceptance(kind, self.payload, "automation/updates", "main")

    def test_blocked_and_recovered_use_different_severity(self):
        self.assertEqual(self.notice("blocked")[0], "warning")
        self.assertEqual(self.notice("recovered")[0], "info")

    def test_ignore_stale_builds_and_forks(self):
        self.payload["build"]["rev"] = "old"
        self.assertIsNone(self.notice("blocked"))
        self.payload["build"]["rev"] = "current"
        self.payload["pullRequest"]["isFork"] = True
        self.assertIsNone(self.notice("blocked"))

    def test_closed_without_merge_is_silent(self):
        self.assertIsNone(self.notice("merged"))
        self.payload["pullRequest"]["merged"] = True
        self.assertEqual(self.notice("merged")[0], "info")


if __name__ == "__main__":
    unittest.main()
