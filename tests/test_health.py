"""Offline tests for health.py."""
import datetime
import unittest

from health import failing_workflows, stale_pulls, stale_issues, repo_health, health_markdown

NOW = datetime.datetime(2026, 12, 31, tzinfo=datetime.timezone.utc)


class StubClient:
    def __init__(self, runs=(), pulls=(), issues=(), alerts=(), manifests=()):
        self.runs, self.pulls = list(runs), list(pulls)
        self.issues, self.alerts, self.manifests = list(issues), list(alerts), list(manifests)

    def get_workflow_runs(self, owner, repo):
        return self.runs

    def get_open_pulls(self, owner, repo):
        return self.pulls

    def get_open_issues(self, owner, repo):
        return self.issues

    def get_dependabot_alerts(self, owner, repo):
        return self.alerts

    def get_manifests(self, owner, repo):
        return self.manifests


class TestHealth(unittest.TestCase):
    def test_failing_workflows_keeps_latest_per_workflow(self):
        runs = [
            {"workflow_id": 1, "run_number": 5, "conclusion": "success"},
            {"workflow_id": 1, "run_number": 6, "conclusion": "failure"},
            {"workflow_id": 2, "run_number": 2, "conclusion": "success"},
        ]
        failing = failing_workflows(runs)
        self.assertEqual(len(failing), 1)
        self.assertEqual(failing[0]["run_number"], 6)

    def test_failing_workflows_recovers_when_fixed(self):
        runs = [
            {"workflow_id": 1, "run_number": 6, "conclusion": "failure"},
            {"workflow_id": 1, "run_number": 7, "conclusion": "success"},
        ]
        self.assertEqual(failing_workflows(runs), [])

    def test_stale_pulls(self):
        old = {"number": 1, "title": "Old PR", "updated_at": "2026-12-01T00:00:00Z"}
        fresh = {"number": 2, "title": "Fresh PR", "updated_at": "2026-12-30T00:00:00Z"}
        stale = stale_pulls([old, fresh], now=NOW)
        self.assertEqual([s["number"] for s in stale], [1])
        self.assertEqual(stale[0]["age_days"], 30)

    def test_stale_issues(self):
        issue = {"number": 3, "title": "Bug", "updated_at": "2026-12-01T00:00:00Z"}
        self.assertEqual(stale_issues([issue], now=NOW)[0]["number"], 3)
        self.assertEqual(stale_issues([], now=NOW), [])

    def test_repo_health_snapshot(self):
        client = StubClient(
            runs=[{"workflow_id": 1, "run_number": 3, "conclusion": "failure",
                   "name": "CI", "created_at": "2026-12-30T00:00:00Z"}],
            pulls=[{"number": 1, "title": "Old", "updated_at": "2026-12-01T00:00:00Z"}],
            issues=[{"number": 5, "title": "Stale bug", "updated_at": "2026-11-01T00:00:00Z"}],
            alerts=[{"dependency": {"package": {"name": "requests"}},
                     "security_advisory": {"severity": "medium"}}],
            manifests=["requirements.txt"])
        snapshot = repo_health(client, "owner", "repo", now=NOW)
        self.assertEqual(snapshot["repository"], "owner/repo")
        self.assertEqual(snapshot["score"], 63)  # 100 - (20+5+2+10)
        self.assertEqual(len(snapshot["ci"]["failing"]), 1)
        self.assertEqual(snapshot["stale_pull_requests"][0]["number"], 1)
        self.assertEqual(snapshot["stale_issues"][0]["number"], 5)
        self.assertEqual(snapshot["dependencies"]["alerts"][0]["package"], "requests")
        self.assertEqual(snapshot["dependencies"]["manifests"], ["requirements.txt"])

    def test_health_markdown_renders(self):
        snapshot = repo_health(StubClient(), "owner", "repo", now=NOW)
        markdown = health_markdown(snapshot)
        self.assertIn("## Repository health owner/repo", markdown)
        self.assertIn("Score", markdown)


if __name__ == "__main__":
    unittest.main()
