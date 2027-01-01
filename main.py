import argparse
import datetime
import os
import pathlib
import subprocess
import time

import requests

from github import GitHubClient, GitHubError

ROOT = pathlib.Path(__file__).resolve().parent
MAINTENANCE_FILE = ROOT / "maintenance.md"


class DateAndTime:
    def __init__(self):
        self.current = datetime.datetime.now()

    def get_date_and_time(self):
        return self.current.strftime("%Y-%m-%d %H:%M:%S")


class ActivityReport(DateAndTime):
    def __init__(self, activity_name, duration):
        super().__init__()
        self.activity_name = activity_name
        self.duration = duration
        self.file_path = ROOT / "activity.md"

    def has_report_today(self):
        if not self.file_path.exists():
            return False
        prefix = self.current.strftime("-%Y-%m-%d")
        return any(line.startswith(prefix) for line in
                   self.file_path.read_text(encoding="utf-8").splitlines())

    def save_to_file(self):
        if self.has_report_today():
            return False
        with self.file_path.open("a", encoding="utf-8") as activity_file:
            activity_file.write(
                f"-{self.get_date_and_time()} | {self.activity_name} | {self.duration}\n"
            )
        return True


class GitClient:
    """Backwards-compatible wrapper around github.GitHubClient."""

    def __init__(self, username, repo_name):
        self.username = username
        self.repo_name = repo_name
        self.client = GitHubClient()

    def get_repo_info(self):
        return self.client.get_repo(self.username, self.repo_name)

    def get_user_activity(self):
        return self.client.get_user_activity(self.username)


def events_on_date(events, day):
    """Select public events by their UTC date."""
    selected = []
    for event in events:
        try:
            timestamp = datetime.datetime.fromisoformat(
                event["created_at"].replace("Z", "+00:00")
            )
            if timestamp.tzinfo is None:
                continue
            if timestamp.astimezone(datetime.timezone.utc).date() == day:
                selected.append(event)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return selected


def save_github_report(events, day, path=ROOT / "activity.md"):
    if not events:
        return False
    marker = f"## GitHub activity {day.isoformat()}"
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    if marker in existing.splitlines():
        return False
    lines = [marker, ""]
    for event in events:
        kind = event.get("type", "Unknown")
        repo = (event.get("repo") or {}).get("name", "Unknown")
        lines.append(f"- {event['created_at']} | {kind} | {repo}")
    with path.open("a", encoding="utf-8") as report:
        report.write(("\n" if existing and not existing.endswith("\n\n") else "")
                     + "\n".join(lines) + "\n")
    return True


def save_if_changed(path, content):
    """Write only when content differs, so empty runs produce no commit."""
    path = pathlib.Path(path)
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return False
    path.write_text(content, encoding="utf-8")
    return True


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, check=True)


def push_with_retry(attempts=3, sleep=time.sleep):
    """Push, rebasing on rejection. Never force-pushes."""
    for attempt in range(attempts):
        pushed = subprocess.run(["git", "push"], cwd=ROOT)
        if pushed.returncode == 0:
            return True
        if attempt == attempts - 1:
            return False
        subprocess.run(["git", "pull", "--rebase"], cwd=ROOT)
        sleep(2 ** attempt)
    return False


def commit_paths(paths, message, push=True):
    """Stage paths, commit only if something actually changed, then push."""
    existing = [p for p in paths if pathlib.Path(p).exists()]
    if not existing:
        return False
    subprocess.run(["git", "add", "--", *existing], cwd=ROOT, check=True)
    staged = subprocess.run(["git", "diff", "--cached", "--quiet", "--", *existing], cwd=ROOT)
    if staged.returncode == 0:
        print("No meaningful changes to commit.")
        return False
    git("commit", "--only", "-m", message, "--", *existing)
    if push and not push_with_retry():
        raise SystemExit("git push failed after retries")
    return True


def sync_github_report(username, day=None):
    day = day or datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=1)
    try:
        events = GitClient(username, "").get_user_activity()
    except (requests.RequestException, GitHubError) as error:
        raise SystemExit(f"GitHub API request failed: {error}")
    return save_github_report(events_on_date(events, day), day)


def generate_health(owner, repo_name):
    from health import health_markdown, repo_health
    try:
        snapshot = repo_health(GitHubClient(), owner, repo_name)
    except (requests.RequestException, GitHubError) as error:
        raise SystemExit(f"GitHub API request failed: {error}")
    content = "\n".join([
        "# Maintenance report", "",
        f"Generated: {snapshot['generated_at']}", "",
        health_markdown(snapshot).rstrip(), "",
    ])
    return save_if_changed(MAINTENANCE_FILE, content), snapshot


def generate_dashboard(owner, repo_name, username):
    import dashboard
    try:
        dashboard.build_payload(owner, repo_name, username)
    except (requests.RequestException, GitHubError) as error:
        raise SystemExit(f"GitHub API request failed: {error}")
    return dashboard.DATA_PATH


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--commit-push", action="store_true",
                        help="Commit and push the generated reports")
    parser.add_argument("--activity", default="Daily tracker run")
    parser.add_argument("--duration", type=int, default=1)
    parser.add_argument("--sync-github", action="store_true",
                        help="Report yesterday's recent public GitHub events (UTC)")
    parser.add_argument("--health", action="store_true",
                        help="Write maintenance.md repository health snapshot")
    parser.add_argument("--dashboard", action="store_true",
                        help="Regenerate dashboard/data.json")
    parser.add_argument("--username", default=os.environ.get("REPORT_USER", "Arunachalam07-glich"))
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPO", "developer-activity"))
    args = parser.parse_args()
    owner = os.environ.get("REPORT_OWNER", args.username)
    paths = []
    if args.commit_push:
        git("rev-parse", "--show-toplevel")
        staged = subprocess.run(["git", "diff", "--cached", "--quiet", "--", "activity.md"], cwd=ROOT)
        if staged.returncode != 0:
            parser.error("activity.md already has staged changes; resolve them first.")
        dirty = subprocess.run(["git", "diff", "--quiet", "--", "activity.md"], cwd=ROOT)
        if dirty.returncode != 0:
            parser.error("activity.md has unstaged changes; resolve them first.")
    if args.sync_github:
        changed = sync_github_report(args.username)
        paths.append(str(ROOT / "activity.md"))
    elif not (args.health or args.dashboard):
        changed = ActivityReport(args.activity, args.duration).save_to_file()
        paths.append(str(ROOT / "activity.md"))
    else:
        changed = False
    if args.health:
        changed_health, _ = generate_health(owner, args.repo)
        changed = changed or changed_health
        paths.append(str(MAINTENANCE_FILE))
    if args.dashboard:
        data_path = generate_dashboard(owner, args.repo, args.username)
        changed = True
        paths.append(str(data_path))
    if not changed:
        print("No new report to save.")
        return
    if args.commit_push:
        if not commit_paths(paths, "Update maintenance reports"):
            return
    else:
        print("Activity report saved.")


if __name__ == "__main__":
    main()
