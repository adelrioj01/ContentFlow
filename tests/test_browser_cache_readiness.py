"""Read-only default browser cache checks using synthetic local files."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from contentflow.preflight import browser_cache_readiness


class BrowserCacheReadinessTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "node_modules/@remotion/renderer/dist/browser/get-chrome-download-url.js"
        self.cache = self.root / "node_modules/.remotion/chrome-headless-shell"
        self.executable = self.cache / "win64/chrome-headless-shell-win64/chrome-headless-shell.exe"
        self.source.parent.mkdir(parents=True)
        self.executable.parent.mkdir(parents=True)
        self.source.write_text("exports.TESTED_VERSION = '149.0.7790.0';", encoding="utf-8")
        (self.cache / "VERSION").write_text("149.0.7790.0\n", encoding="utf-8")
        self.executable.touch()
        for context in (patch("contentflow.preflight.platform.system", return_value="Windows"),
                        patch("contentflow.preflight.platform.machine", return_value="AMD64"),
                        patch.dict(os.environ, {}, clear=True)):
            context.start()
            self.addCleanup(context.stop)

    def report(self):
        result = browser_cache_readiness(self.root)
        self.assertFalse(result["browser_launched"])
        self.assertFalse(result["execution_authorization_verified"])
        return result

    def test_matching_version_and_default_file(self):
        result = self.report()
        self.assertEqual(result["status"], "matching_cache_candidate")
        self.assertEqual(result["cached_version"], result["expected_version"])
        self.assertTrue(result["executable_candidate_present"])

    def test_mismatch_and_missing_executable(self):
        (self.cache / "VERSION").write_text("148.0.0.0", encoding="utf-8")
        self.assertEqual(self.report()["status"], "version_mismatch")
        self.executable.unlink()
        self.assertEqual(self.report()["status"], "cache_missing_or_incomplete")

    def test_unknown_package_layout_is_unverified(self):
        self.source.write_text("// no version in recognized format", encoding="utf-8")
        self.assertEqual(self.report()["status"], "unverified")
        self.assertIsNone(self.report()["expected_version"])

    def test_custom_browser_is_not_claimed_ready_or_disclosed(self):
        with patch.dict(os.environ, {"REMOTION_BROWSER_EXECUTABLE": "private-fixture-path"}):
            result = self.report()
        self.assertEqual(result["status"], "custom_browser_unverified")
        self.assertTrue(result["custom_browser_configured"])
        self.assertNotIn("private-fixture-path", str(result))

    def test_bad_cache_version_is_not_echoed(self):
        (self.cache / "VERSION").write_text("untrusted-fixture-text", encoding="utf-8")
        result = self.report()
        self.assertIsNone(result["cached_version"])
        self.assertEqual(result["status"], "cache_missing_or_incomplete")
        self.assertNotIn("untrusted-fixture-text", str(result))

    def test_unknown_platform_is_unverified(self):
        with patch("contentflow.preflight.platform.system", return_value="Unknown"):
            self.assertEqual(self.report()["status"], "unverified")
