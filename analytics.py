"""Developer analytics and contribution heatmap built from commit history.

GitHub counts a commit toward contributions when the commit's *author* date
falls on that UTC day and the commit is not a merge. We mirror that rule so the
heatmap does not over-count committer dates (rebases) or merge commits.
"""
import datetime

MERGE_MIN_PARENTS = 2


def _ts(value):
    try:
        return datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError):
        return None


def commit_day(commit):
    """UTC date (datetime.date) that GitHub would attribute the commit to."""
    try:
        if len(commit.get("parents") or []) >= MERGE_MIN_PARENTS:
            return None
        created = _ts(commit["commit"]["author"]["date"])
    except (KeyError, TypeError, AttributeError):
        return None
    return created.astimezone(datetime.timezone.utc).date() if created else None


def contributions_by_day(commits):
    """Map date -> commit count, excluding merges and malformed entries."""
    counts = {}
    for commit in commits or []:
        day = commit_day(commit)
        if day is not None:
            counts[day] = counts.get(day, 0) + 1
    return counts


def heatmap(commits, weeks=53, today=None):
    """Daily buckets ending on `today` (UTC), aligned to GitHub's Sunday start."""
    today = today or datetime.datetime.now(datetime.timezone.utc).date()
    counts = contributions_by_day(commits)
    # Align the grid to the Sunday on/before `today`, minus (weeks-1) full weeks.
    start = today - datetime.timedelta(days=((today.weekday() + 1) % 7) + 7 * (weeks - 1))
    days = []
    for offset in range((today - start).days + 1):
        day = start + datetime.timedelta(days=offset)
        count = counts.get(day, 0)
        days.append({"date": day.isoformat(), "count": count,
                     "level": level(count), "weekday": (day.weekday() + 1) % 7})
    return days


def level(count, thresholds=(1, 3, 5, 8)):
    """GitHub-style 0..4 intensity bucket."""
    for index, threshold in enumerate(thresholds, start=1):
        if count < threshold:
            return index - 1
    return 4


def streaks(counts, today):
    """Current and longest consecutive-day contribution streaks."""
    def run_backwards(day):
        length = 0
        cursor = day
        while counts.get(cursor, 0) > 0:
            length += 1
            cursor -= datetime.timedelta(days=1)
        return length

    current = run_backwards(today) if counts.get(today, 0) else run_backwards(today - datetime.timedelta(days=1))
    longest = best = 0
    previous = None
    for day in sorted(counts):
        if counts[day] <= 0:
            continue
        best = (best + 1) if previous and (day - previous).days == 1 else 1
        longest = max(longest, best)
        previous = day
    return {"current": current, "longest": longest}


def build_analytics(commits, today=None):
    today = today or datetime.datetime.now(datetime.timezone.utc).date()
    counts = contributions_by_day(commits)
    total = sum(counts.values())
    active_days = len([d for d, c in counts.items() if c > 0])
    busiest = max(counts.items(), key=lambda kv: (kv[1], kv[0]), default=(None, 0))
    recent = [counts.get(today - datetime.timedelta(days=i), 0) for i in range(6, -1, -1)]
    return {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "total_contributions": total,
        "active_days": active_days,
        "average_per_active_day": round(total / active_days, 2) if active_days else 0,
        "busiest_day": {"date": busiest[0].isoformat() if busiest[0] else None, "count": busiest[1]},
        "last_7_days": recent,
        "streaks": streaks(counts, today),
        "heatmap": heatmap(commits, today=today),
    }


def calendar_to_analytics(calendar, today=None):
    """Build analytics and heatmap from GitHub GraphQL contributionCalendar."""
    today = today or datetime.datetime.now(datetime.timezone.utc).date()
    total = calendar.get("totalContributions", 0)
    counts = {}
    heatmap_days = []

    for week in calendar.get("weeks", []):
        for day in week.get("contributionDays", []):
            try:
                d = datetime.date.fromisoformat(day["date"])
                c = day.get("contributionCount", 0)
                if c > 0:
                    counts[d] = c
                weekday = (d.weekday() + 1) % 7
                heatmap_days.append({
                    "date": d.isoformat(),
                    "count": c,
                    "level": level(c),
                    "weekday": weekday
                })
            except (ValueError, TypeError, KeyError):
                continue

    active_days = len([d for d, c in counts.items() if c > 0])
    busiest = max(counts.items(), key=lambda kv: (kv[1], kv[0]), default=(None, 0))
    recent = [counts.get(today - datetime.timedelta(days=i), 0) for i in range(6, -1, -1)]

    return {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "total_contributions": total,
        "active_days": active_days,
        "average_per_active_day": round(total / active_days, 2) if active_days else 0,
        "busiest_day": {"date": busiest[0].isoformat() if busiest[0] else None, "count": busiest[1]},
        "last_7_days": recent,
        "streaks": streaks(counts, today),
        "heatmap": heatmap_days,
    }
