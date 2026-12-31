import argparse
import datetime
import os
import pathlib
import subprocess

import requests

ROOT = pathlib.Path(__file__).resolve().parent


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
    def __init__(self, username, repo_name):
        self.username = username
        self.repo_name = repo_name
        self.base_url = "https://api.github.com"
        self.repo_url = f"{self.base_url}/repos/{username}/{repo_name}"
        self.event_url = f"{self.base_url}/users/{username}/events/public"

    def get_repo_info(self):
        response = requests.get(self.repo_url, timeout=10)
        response.raise_for_status()
        return response.json()

    def get_user_activity(self):
        headers = {"Accept": "application/vnd.github+json"}
        if os.environ.get("GITHUB_TOKEN"):
            headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
        response = requests.get(self.event_url, headers=headers, timeout=10)
        response.raise_for_status()
        return response.json()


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


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--commit-push", action="store_true",
                        help="Commit and push the generated activity report")
    parser.add_argument("--activity", default="Daily tracker run")
    parser.add_argument("--duration", type=int, default=1)
    parser.add_argument("--sync-github", action="store_true",
                        help="Report yesterday's recent public GitHub events (UTC)")
    parser.add_argument("--username", default=os.environ.get("REPORT_USER", "Arunachalam07-glich"))
    args = parser.parse_args()
    if args.commit_push:
        git("rev-parse", "--show-toplevel")
        staged = subprocess.run(["git", "diff", "--cached", "--quiet", "--", "activity.md"], cwd=ROOT)
        if staged.returncode != 0:
            parser.error("activity.md already has staged changes; resolve them first.")
        dirty = subprocess.run(["git", "diff", "--quiet", "--", "activity.md"], cwd=ROOT)
        if dirty.returncode != 0:
            parser.error("activity.md has unstaged changes; resolve them first.")
    if args.sync_github:
        day = datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=1)
        try:
            events = GitClient(args.username, "").get_user_activity()
        except requests.RequestException as error:
            parser.exit(1, f"GitHub API request failed: {error}\n")
        changed = save_github_report(events_on_date(events, day), day)
    else:
        changed = ActivityReport(args.activity, args.duration).save_to_file()
    if not changed:
        print("No new report to save.")
        return
    if args.commit_push:
        git("add", "--", "activity.md")
        git("commit", "--only", "-m", "Update daily activity report", "--", "activity.md")
        git("push")
    else:
        print("Activity report saved.")


if __name__ == "__main__":
    main()
