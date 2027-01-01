"""Offline tests for scheduling helpers, retry/recovery and commit-only-meaningful."""
import unittest
from unittest import mock

import main
from cron_check import valid_cron, schedule_issues


class TestCron(unittest.TestCase):
    def test_current_cron_valid(self):
        self.assertTrue(valid_cron("17 1 * * *"))

    def test_invalid_crons(self):
        for bad in ("", "17 1 * *", "60 * * * *", "0 25 * * *", "x 1 * * *", "17 1 * * * *"):
            self.assertFalse(valid_cron(bad), bad)

    def test_schedule_issues_flags_top_of_hour(self):
        self.assertTrue(any("top-of-hour" in i for i in schedule_issues("0 1 * * *")))
        self.assertEqual(schedule_issues("17 1 * * *"), [])


class TestRecovery(unittest.TestCase):
    def test_push_retries_with_rebase_then_succeeds(self):
        calls = []
        state = {"pushes": 0}

        def fake_run(args, **kwargs):
            calls.append(args)
            if args[:2] == ["git", "push"]:
                state["pushes"] += 1
                return mock.Mock(returncode=0 if state["pushes"] == 3 else 1)
            return mock.Mock(returncode=0)

        with mock.patch.object(main.subprocess, "run", side_effect=fake_run):
            assert main.push_with_retry(attempts=3, sleep=lambda s: None) is True
        # push(fail) -> pull --rebase -> push(fail) -> pull --rebase -> push(ok)
        self.assertEqual(state["pushes"], 3)
        self.assertEqual(sum(1 for c in calls if c[:3] == ["git", "pull", "--rebase"]), 2)
        self.assertTrue(all("--force" not in c for c in calls))

    def test_push_gives_up_without_force(self):
        with mock.patch.object(main.subprocess, "run",
                               return_value=mock.Mock(returncode=1)):
            self.assertFalse(main.push_with_retry(attempts=2, sleep=lambda s: None))

    def test_commit_skips_when_nothing_changed(self):
        with mock.patch.object(main.subprocess, "run",
                               return_value=mock.Mock(returncode=0)) as run:
            self.assertFalse(main.commit_paths(["activity.md"], "msg"))
        self.assertFalse(any(
            isinstance(c.args[0], list) and c.args[0][:2] == ["git", "commit"]
            for c in run.call_args_list))

    def test_save_if_changed_deduplicates(self):
        import tempfile, pathlib
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / "report.md"
            self.assertTrue(main.save_if_changed(path, "same"))
            self.assertFalse(main.save_if_changed(path, "same"))
            self.assertTrue(main.save_if_changed(path, "new"))


if __name__ == "__main__":
    unittest.main()
