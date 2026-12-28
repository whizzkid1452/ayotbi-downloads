import importlib.util
from datetime import datetime, timezone
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "publish_beta", Path(__file__).with_name("publish-beta.py"))
publish_beta = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publish_beta)


class ReleaseWindowTest(unittest.TestCase):
    def test_kst_write_window_and_completion_margin(self):
        # UTC times on the release date correspond to KST 21:59, 22:00,
        # 01:54:59, 01:55, and 02:00 respectively.
        for utc, allowed in (
            (datetime(2026, 12, 28, 12, 59, tzinfo=timezone.utc), False),
            (datetime(2026, 12, 28, 13, 0, tzinfo=timezone.utc), True),
            (datetime(2026, 12, 28, 16, 54, 59, tzinfo=timezone.utc), True),
            (datetime(2026, 12, 28, 16, 55, tzinfo=timezone.utc), False),
            (datetime(2026, 12, 28, 17, 0, tzinfo=timezone.utc), False),
        ):
            with self.subTest(utc=utc):
                self.assertEqual(publish_beta.release_write_window_open(utc), allowed)

    @patch.object(publish_beta, "get_release")
    @patch.object(publish_beta, "release_write_window_open", return_value=False)
    def test_stage_and_publish_fail_before_any_remote_call(self, window, get_release):
        with self.assertRaisesRegex(ValueError, "Release writes"):
            publish_beta.stage("0.1.26", "a" * 40, Path("."))
        with self.assertRaisesRegex(ValueError, "Release writes"):
            publish_beta.publish("resume", "0.1.26", "a" * 40)
        get_release.assert_not_called()

    @patch.object(publish_beta, "run")
    @patch.object(publish_beta, "release_write_window_open", side_effect=(True, False))
    def test_each_write_rechecks_window_and_has_timeout(self, window, run):
        command = ["gh", "release", "upload", "v0.1.26"]
        publish_beta.run_release_write(command)
        run.assert_called_once_with(command, timeout=300)
        with self.assertRaisesRegex(ValueError, "Release writes"):
            publish_beta.run_release_write(command)
        run.assert_called_once()

    @patch.dict(publish_beta.os.environ, {"SPARKLE_EDDSA_KEY": "test-only"})
    @patch.object(publish_beta, "get_release", return_value=None)
    @patch.object(publish_beta, "require_release_write_window")
    def test_read_only_verify_does_not_require_write_window(self, guard, get_release):
        with self.assertRaisesRegex(ValueError, "Expected a macOS beta release"):
            publish_beta.publish("verify", "0.1.25", "")
        guard.assert_not_called()
        get_release.assert_called_once_with("0.1.25")

    def test_schedule_has_no_package_or_publish_path(self):
        workflow = (Path(__file__).parents[1] / "workflows" / "macos-beta.yml").read_text()
        event_section = workflow.split("permissions:", 1)[0]
        self.assertEqual(event_section.count("cron:"), 1)
        self.assertNotIn("\n  push:", event_section)
        self.assertNotIn("\n  pull_request:", event_section)
        for job in ("test", "package", "publish"):
            with self.subTest(job=job):
                definition = workflow.split(f"\n  {job}:\n", 1)[1].split("runs-on:", 1)[0]
                self.assertIn("github.event_name == 'workflow_dispatch'", definition)


if __name__ == "__main__":
    unittest.main()
