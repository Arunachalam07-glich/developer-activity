"""Offline tests for analytics.py."""
import datetime
import unittest

from analytics import (commit_day, contributions_by_day, heatmap, level,
                       streaks, build_analytics)


def commit(sha, date, parents=0):
    return {
        "sha": sha,
        "parents": [{"sha": "p%d" % i} for i in range(parents)],
        "commit": {"author": {"date": date}},
    }


class TestAnalytics(unittest.TestCase):
    def test_commit_day_excludes_merges(self):
        self.assertIsNone(commit_day(commit("m", "2026-12-31T10:00:00Z", parents=2)))
        self.assertEqual(commit_day(commit("c", "2026-12-31T10:00:00Z")),
                         datetime.date(2026, 12, 31))

    def test_commit_day_uses_author_date(self):
        c = commit("c", "2026-12-31T23:00:00+02:00")
        self.assertEqual(commit_day(c), datetime.date(2026, 12, 31))

    def test_contributions_by_day(self):
        commits = [commit("a", "2026-12-30T00:00:00Z"),
                   commit("b", "2026-12-30T05:00:00Z"),
                   commit("c", "2026-12-31T00:00:00Z")]
        counts = contributions_by_day(commits)
        self.assertEqual(counts, {datetime.date(2026, 12, 30): 2,
                                  datetime.date(2026, 12, 31): 1})

    def test_heatmap_shape_and_levels(self):
        today = datetime.date(2026, 12, 31)  # Thursday
        days = heatmap([commit("a", "2026-12-30T00:00:00Z")], weeks=1, today=today)
        self.assertEqual(len(days), 5)  # Sunday 12/27 .. Thursday 12/31
        self.assertEqual(days[-1]["count"], 0)
        self.assertEqual([d["level"] for d in days if d["date"] == "2026-12-30"], [1])
        self.assertTrue(all(isinstance(d["weekday"], int) for d in days))

    def test_level_thresholds(self):
        self.assertEqual([level(n) for n in (0, 1, 3, 5, 9)], [0, 1, 2, 3, 4])

    def test_streaks(self):
        today = datetime.date(2026, 12, 31)
        counts = {today: 2, today - datetime.timedelta(days=1): 1,
                  today - datetime.timedelta(days=2): 1}
        self.assertEqual(streaks(counts, today)["current"], 3)

    def test_build_analytics(self):
        today = datetime.date(2026, 12, 31)
        analytics = build_analytics([commit("a", "2026-12-30T00:00:00Z")], today=today)
        self.assertEqual(analytics["total_contributions"], 1)
        self.assertEqual(analytics["active_days"], 1)
        self.assertTrue(analytics["heatmap"])

    def test_calendar_to_analytics(self):
        from analytics import calendar_to_analytics
        calendar = {
            "totalContributions": 5,
            "weeks": [{
                "contributionDays": [
                    {"date": "2026-12-30", "contributionCount": 5, "color": "#333", "weekday": 3}
                ]
            }]
        }
        today = datetime.date(2026, 12, 31)
        analytics = calendar_to_analytics(calendar, today=today)
        self.assertEqual(analytics["total_contributions"], 5)
        self.assertEqual(analytics["active_days"], 1)
        self.assertEqual(analytics["heatmap"][0]["count"], 5)


if __name__ == "__main__":
    unittest.main()
