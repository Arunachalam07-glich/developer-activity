"""Repository health monitoring: CI failures, stale PRs, stale issues, dependencies."""
import datetime

STALE_DAYS = 14
FAILED = ("failure", "timed_out", "startup_failure")
NOW = lambda: datetime.datetime.now(datetime.timezone.utc)


def _parse_ts(value):
    try:
        return datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError):
        return None


def _age_days(value, now):
    timestamp = _parse_ts(value)
    if timestamp is None:
        return None
    return max(0, (now - timestamp).days)


def failing_workflows(runs):
    """Latest run per workflow that ended in failure."""
    latest = {}
    for run in runs:
        workflow = run.get("workflow_id") or run.get("name") or "unknown"
        key = (run.get("run_number") or 0, run.get("created_at") or "")
        if workflow not in latest or key > latest[workflow][0]:
            latest[workflow] = (key, run)
    return [run for _, run in latest.values() if run.get("conclusion") in FAILED]


def stale_pulls(pulls, now=None, stale_days=STALE_DAYS):
    now = now or NOW()
    return [{"number": p.get("number"), "title": p.get("title"),
             "age_days": _age_days(p.get("updated_at"), now)}
            for p in pulls if (_age_days(p.get("updated_at"), now) or 0) >= stale_days]


def stale_issues(issues, now=None, stale_days=STALE_DAYS):
    now = now or NOW()
    return [{"number": i.get("number"), "title": i.get("title"),
             "age_days": _age_days(i.get("updated_at"), now)}
            for i in issues if (_age_days(i.get("updated_at"), now) or 0) >= stale_days]


def score(failing, stale_prs, stale_issues, alerts):
    penalty = 20 * len(failing) + 5 * len(stale_prs) + 2 * len(stale_issues) + 10 * len(alerts)
    return max(0, 100 - penalty)


def repo_health(client, owner, repo, now=None, stale_days=STALE_DAYS):
    """Build a JSON-serialisable health snapshot for one repository."""
    now = now or NOW()
    runs = client.get_workflow_runs(owner, repo)
    pulls = client.get_open_pulls(owner, repo)
    issues = client.get_open_issues(owner, repo)
    alerts = client.get_dependabot_alerts(owner, repo)
    failing = failing_workflows(runs)
    stale = stale_pulls(pulls, now, stale_days)
    old_issues = stale_issues(issues, now, stale_days)
    return {
        "repository": f"{owner}/{repo}",
        "generated_at": now.isoformat(timespec="seconds"),
        "score": score(failing, stale, old_issues, alerts),
        "ci": {
            "total_runs": len(runs),
            "failing": [{"workflow": r.get("name") or r.get("workflow_id"),
                         "run_number": r.get("run_number"),
                         "url": r.get("html_url")} for r in failing],
        },
        "stale_pull_requests": stale,
        "stale_issues": old_issues,
        "open_pull_requests": len(pulls),
        "open_issues": len(issues),
        "dependencies": {
            "alerts": [{"package": (a.get("dependency") or {}).get("package", {}).get("name"),
                        "severity": (a.get("security_advisory") or {}).get("severity")}
                       for a in alerts],
            "manifests": client.get_manifests(owner, repo),
        },
    }


def health_markdown(snapshot):
    lines = [f"## Repository health {snapshot['repository']}", "",
             f"- Score: **{snapshot['score']}/100**",
             f"- Open PRs: {snapshot['open_pull_requests']} "
             f"(stale: {len(snapshot['stale_pull_requests'])})",
             f"- Open issues: {snapshot['open_issues']} "
             f"(stale: {len(snapshot['stale_issues'])})",
             f"- Failing workflows: {len(snapshot['ci']['failing'])}"]
    for run in snapshot["ci"]["failing"]:
        lines.append(f"  - {run['workflow']} #{run['run_number']} {run['url'] or ''}".rstrip())
    for item in snapshot["stale_pull_requests"]:
        lines.append(f"- Stale PR #{item['number']}: {item['title']} ({item['age_days']}d)")
    for item in snapshot["stale_issues"]:
        lines.append(f"- Stale issue #{item['number']}: {item['title']} ({item['age_days']}d)")
    for alert in snapshot["dependencies"]["alerts"]:
        lines.append(f"- Dependency alert: {alert['package']} ({alert['severity']})")
    return "\n".join(lines) + "\n"
