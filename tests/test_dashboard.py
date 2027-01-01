"""Offline tests for dashboard.py payload generation."""
import json
import pathlib
import tempfile
import unittest
from unittest import mock

import dashboard


class StubClient:
    """GitHubClient stub that returns fixture data without network access."""

    def get_user_activity(self, username):
        return [{"id": 1, "created_at": "2026-12-30T10:00:00Z",
                 "type": "PushEvent", "repo": {"name": "owner/repo"}}]

    def get_commits(self, owner, repo, author=None, since=None, max_pages=10):
        return [{"sha": "abc", "parents": [],
                 "commit": {"author": {"date": "2026-12-30T10:00:00Z"}}}]

    def get_workflow_runs(self, owner, repo):
        return []

    def get_open_pulls(self, owner, repo):
        return []

    def get_open_issues(self, owner, repo):
        return []

    def get_dependabot_alerts(self, owner, repo):
        return []

    def get_manifests(self, owner, repo):
        return []


class TestDashboard(unittest.TestCase):
    def test_build_payload_writes_data_json(self):
        with tempfile.TemporaryDirectory() as directory:
            target = pathlib.Path(directory) / "data.json"
            with mock.patch.object(dashboard, "DASHBOARD_DIR", pathlib.Path(directory)), \
                 mock.patch.object(dashboard, "DATA_PATH", target):
                payload = dashboard.build_payload("owner", "repo", "user",
                                                  client=StubClient())
            self.assertEqual(payload["owner"], "owner")
            self.assertEqual(payload["recent_events"][0]["repo"], "owner/repo")
            data = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(data["username"], "user")
            self.assertIsInstance(data["heatmap"], list)
            self.assertEqual(data["analytics"]["total_contributions"], 1)

    def test_dashboard_static_files_exist(self):
        for name in ("index.html", "style.css", "app.js"):
            self.assertTrue((dashboard.DASHBOARD_DIR / name).exists(), name)


if __name__ == "__main__":
    unittest.main()
