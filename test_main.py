import datetime
import pathlib
import tempfile
import unittest

from main import events_on_date, save_github_report


class ReportTests(unittest.TestCase):
    def test_date_filter(self):
        events = [
            {"created_at": "2026-12-30T23:00:00Z"},
            {"created_at": "2026-12-31T01:00:00+02:00"},
            {"created_at": "2026-12-31T00:00:00Z"},
            {"created_at": "invalid"},
            {},
        ]
        self.assertEqual(events_on_date(events, datetime.date(2026, 12, 30)), events[:2])

    def test_report_deduplication(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / "activity.md"
            day = datetime.date(2026, 12, 30)
            events = [{"created_at": "2026-12-30T12:00:00Z", "type": "PushEvent",
                       "repo": {"name": "user/project"}}]
            self.assertFalse(save_github_report([], day, path))
            self.assertTrue(save_github_report(events, day, path))
            self.assertFalse(save_github_report(events, day, path))
            self.assertIn("user/project", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
