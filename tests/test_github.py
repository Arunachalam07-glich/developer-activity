"""Offline tests for github.py using fake responses (no network)."""
import unittest

from github import GitHubClient, dedupe, next_link


class FakeResponse:
    def __init__(self, json_data, link=None, status=200, remaining="1000"):
        self._json = json_data
        self.headers = {"Link": link or "", "X-RateLimit-Remaining": remaining}
        self.status_code = status

    def json(self):
        return self._json

    def raise_for_status(self):
        if 400 <= self.status_code < 600:
            raise AssertionError("unexpected status %s" % self.status_code)


class FakeSession:
    """Returns queued responses and records request URLs."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.urls = []
        self.headers = {}

    def get(self, url, params=None, timeout=None):
        self.urls.append(url)
        return self.responses.pop(0)


class TestClient(unittest.TestCase):
    def test_next_link_parsing(self):
        resp = FakeResponse(None, link='<https://api.github.com/resource?page=2>; rel="next"')
        self.assertEqual(next_link(resp), "https://api.github.com/resource?page=2")
        self.assertIsNone(next_link(FakeResponse(None)))

    def test_dedupe(self):
        items = [{"id": 1}, {"id": 2}, {"id": 1}, {"id": 3}]
        self.assertEqual([i["id"] for i in dedupe(items, lambda i: i["id"])], [1, 2, 3])

    def test_paginate_follows_link_header(self):
        session = FakeSession([
            FakeResponse([{"id": 1}, {"id": 2}],
                         link='<https://api.github.com/page2>; rel="next"'),
            FakeResponse([{"id": 3}]),
        ])
        events = GitHubClient(session=session).paginate("https://api.github.com/events")
        self.assertEqual([e["id"] for e in events], [1, 2, 3])
        self.assertEqual(session.urls[-1], "https://api.github.com/page2")

    def test_paginate_dict_key(self):
        session = FakeSession([FakeResponse({"workflow_runs": [{"id": 1}, {"id": 2}]})])
        runs = GitHubClient(session=session).paginate("https://api.github.com/runs",
                                                      key="workflow_runs")
        self.assertEqual([r["id"] for r in runs], [1, 2])

    def test_get_user_activity_deduplicates(self):
        session = FakeSession([FakeResponse([
            {"id": 1, "type": "PushEvent"}, {"id": 1, "type": "PushEvent"},
            {"id": 2, "type": "WatchEvent"},
        ])])
        events = GitHubClient(session=session).get_user_activity("u")
        self.assertEqual([e["id"] for e in events], [1, 2])

    def test_get_commits_deduplicates_by_sha(self):
        session = FakeSession([FakeResponse([
            {"sha": "a"}, {"sha": "b"}, {"sha": "a"},
        ])])
        commits = GitHubClient(session=session).get_commits("o", "r")
        self.assertEqual([c["sha"] for c in commits], ["a", "b"])


if __name__ == "__main__":
    unittest.main()
