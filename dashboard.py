"""Generate a static dashboard payload (JSON) consumed by dashboard/index.html."""
import json
import pathlib

from github import GitHubClient

DASHBOARD_DIR = pathlib.Path(__file__).resolve().parent / "dashboard"
DATA_PATH = DASHBOARD_DIR / "data.json"


def build_payload(owner, repo_name, username, client=None):
    client = client or GitHubClient()
    activity_file = pathlib.Path(__file__).resolve().parent / "activity.md"

    recent_events = []
    try:
        events = client.get_user_activity(username)
        recent_events = events[:20]
    except Exception:
        recent_events = []

    commits = []
    heatmap = []
    analytics = {}
    try:
        owner_part = owner or username
        calendar = None
        if hasattr(client, "get_contribution_calendar"):
            try:
                calendar = client.get_contribution_calendar(username)
            except Exception:
                calendar = None
        if calendar:
            from analytics import calendar_to_analytics
            analytics = calendar_to_analytics(calendar)
            heatmap = analytics.get("heatmap", [])
        else:
            commits = client.get_commits(owner_part, repo_name)
            from analytics import build_analytics
            analytics = build_analytics(commits)
            heatmap = analytics.get("heatmap", [])
    except Exception:
        commits = []
        heatmap = []

    health = {}
    try:
        from health import repo_health
        health = repo_health(client, owner_part, repo_name)
    except Exception:
        health = {}

    payload = {
        "owner": owner_part,
        "repo": repo_name,
        "username": username,
        "generated_at": analytics.get("generated_at") or health.get("generated_at"),
        "analytics": analytics,
        "heatmap": heatmap,
        "health": health,
        "recent_events": [
            {"time": e.get("created_at"), "type": e.get("type", "Unknown"),
             "repo": (e.get("repo") or {}).get("name", "Unknown")}
            for e in recent_events
        ],
        "activity_file": activity_file.read_text(encoding="utf-8")[-8000:] if activity_file.exists() else "",
    }
    DASHBOARD_DIR.mkdir(exist_ok=True)
    DATA_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    import os
    build_payload(
        owner=os.environ.get("GITHUB_OWNER", "Arunachalam07-glich"),
        repo_name=os.environ.get("GITHUB_REPO", "developer-activity"),
        username=os.environ.get("REPORT_USER", "Arunachalam07-glich"))
