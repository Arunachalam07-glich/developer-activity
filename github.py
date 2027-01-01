"""Small GitHub REST client: pagination (Link header), rate-limit handling, dedup."""
import os
import re
import time

import requests

API = "https://api.github.com"
_LINK_NEXT = re.compile(r'<([^>]+)>;\s*rel="next"')


class GitHubError(RuntimeError):
    """Raised when the GitHub API cannot be reached after retries."""


def dedupe(items, key):
    """Keep the first occurrence of each item, preserving order."""
    seen, result = set(), []
    for item in items:
        try:
            marker = key(item)
        except (KeyError, TypeError):
            continue
        if marker in seen:
            continue
        seen.add(marker)
        result.append(item)
    return result


def next_link(response):
    """Return the rel="next" URL from a Link header, or None."""
    header = response.headers.get("Link", "")
    match = _LINK_NEXT.search(header)
    return match.group(1) if match else None


class GitHubClient:
    def __init__(self, token=None, base_url=API, session=None, timeout=15):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = session or requests.Session()
        token = token or os.environ.get("GITHUB_TOKEN")
        headers = {"Accept": "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28",
                   "User-Agent": "developer-activity-tracker"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self.session.headers.update(headers)

    def get(self, url, params=None, retries=3):
        """GET with bounded retries on 5xx/secondary rate-limit responses."""
        if not url.startswith("http"):
            url = f"{self.base_url}/{url.lstrip('/')}"
        for attempt in range(retries):
            response = self.session.get(url, params=params, timeout=self.timeout)
            rate_limited = response.status_code in (403, 429) and \
                response.headers.get("X-RateLimit-Remaining") == "0"
            if rate_limited or response.status_code >= 500:
                if attempt < retries - 1:
                    wait = min(2 ** attempt, 10)
                    time.sleep(float(response.headers.get("Retry-After", wait)))
                    continue
                raise GitHubError(f"GitHub API error {response.status_code} for {url}")
            response.raise_for_status()
            return response
        raise GitHubError(f"GitHub API retries exhausted for {url}")

    def paginate(self, url, params=None, max_pages=10, key=None):
        """Follow Link rel=next up to max_pages and concatenate the lists."""
        params = dict(params or {})
        params.setdefault("per_page", 100)
        results, next_url, current = [], url, params
        for _ in range(max_pages):
            response = self.get(next_url, current)
            data = response.json()
            if isinstance(data, dict):
                data = data.get(key or "items", [])
            if data:
                results.extend(data)
            following = next_link(response)
            if not following:
                break
            next_url, current = following, None
        return results

    def get_user_activity(self, username):
        """Paginated public events, deduplicated by event id."""
        events = self.paginate(f"{self.base_url}/users/{username}/events/public",
                               {"per_page": 100}, max_pages=3)
        return dedupe(events, lambda e: e.get("id"))

    def get_repo(self, owner, repo):
        return self.get(f"{self.base_url}/repos/{owner}/{repo}").json()

    def get_commits(self, owner, repo, author=None, since=None, max_pages=10):
        """Commits since an ISO timestamp, paginated and deduplicated by sha."""
        params = {"per_page": 100}
        if author:
            params["author"] = author
        if since:
            params["since"] = since
        commits = self.paginate(f"{self.base_url}/repos/{owner}/{repo}/commits",
                                params, max_pages=max_pages)
        return dedupe(commits, lambda c: c.get("sha"))

    def get_workflow_runs(self, owner, repo, max_pages=3):
        runs = self.paginate(f"{self.base_url}/repos/{owner}/{repo}/actions/runs",
                             {"per_page": 100}, max_pages=max_pages, key="workflow_runs")
        return dedupe(runs, lambda r: r.get("id"))

    def get_open_pulls(self, owner, repo, max_pages=3):
        pulls = self.paginate(f"{self.base_url}/repos/{owner}/{repo}/pulls",
                              {"state": "open", "per_page": 100}, max_pages=max_pages)
        return dedupe(pulls, lambda p: p.get("number"))

    def get_open_issues(self, owner, repo, max_pages=3):
        issues = self.paginate(f"{self.base_url}/repos/{owner}/{repo}/issues",
                               {"state": "open", "per_page": 100}, max_pages=max_pages)
        # The issues endpoint also returns pull requests; drop them.
        issues = [i for i in issues if "pull_request" not in i]
        return dedupe(issues, lambda i: i.get("number"))

    def get_dependabot_alerts(self, owner, repo, max_pages=3):
        """Open Dependabot alerts; returns [] when unavailable (needs auth/scope)."""
        try:
            alerts = self.paginate(
                f"{self.base_url}/repos/{owner}/{repo}/dependabot/alerts",
                {"state": "open", "per_page": 100}, max_pages=max_pages, key="alerts")
        except (requests.RequestException, GitHubError):
            return []
        return dedupe(alerts, lambda a: a.get("number"))

    def get_contribution_calendar(self, username):
        """Fetch exact contribution calendar from GitHub GraphQL API."""
        url = "https://api.github.com/graphql"
        query = """
        query($username: String!) {
          user(login: $username) {
            contributionsCollection {
              contributionCalendar {
                totalContributions
                weeks {
                  contributionDays {
                    date
                    contributionCount
                    color
                    weekday
                  }
                }
              }
            }
          }
        }
        """
        payload = {"query": query, "variables": {"username": username}}
        try:
            response = self.session.post(url, json=payload, timeout=self.timeout)
            if response.status_code == 200:
                data = response.json()
                cal = data.get("data", {}).get("user", {}).get("contributionsCollection", {}).get("contributionCalendar")
                if cal:
                    return cal
        except (requests.RequestException, GitHubError, ValueError):
            pass
        return None

    def get_manifests(self, owner, repo):
        """Dependency manifest files at repo root (best-effort)."""
        try:
            entries = self.get(f"{self.base_url}/repos/{owner}/{repo}/contents/").json()
        except (requests.RequestException, GitHubError):
            return []
        names = ("requirements", "pyproject.toml", "setup.py", "package.json",
                 "package-lock.json", "Pipfile", "go.mod", "Cargo.toml")
        return [e["name"] for e in entries
                if e.get("type") == "file" and e.get("name", "").startswith(names)]
