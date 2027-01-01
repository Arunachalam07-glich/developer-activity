# Developer Maintenance Hub

Lightweight, Python-first maintenance hub for tracking GitHub activity,
monitoring repository health, and rendering a dark terminal-style dashboard —
all on free GitHub infrastructure (Actions + Pages). Single runtime dependency:
`requests`.

## Layout

| Path | Purpose |
|---|---|
| `main.py` | CLI entry point (activity report, health, dashboard, commit/push) |
| `github.py` | GitHub REST client: pagination (Link header), retries, dedup |
| `health.py` | Repo health: CI failures, stale PRs/issues, Dependabot alerts |
| `analytics.py` | Contribution heatmap + streaks (author-date, UTC, merge-aware) |
| `dashboard.py` | Writes `dashboard/data.json` for the static dashboard |
| `dashboard/` | Static HTML/CSS/JS dashboard (GitHub Pages) |
| `cron_check.py` | Cron validation + scheduling hints |
| `tests/` | Offline unit tests (stdlib `unittest`, mocks, no network) |
| `.github/workflows/` | Daily automation + optional contribution-graph workflow |

## Usage

```bash
pip install requests
python main.py --sync-github          # append yesterday's public events to activity.md
python main.py --health               # write maintenance.md (repo health snapshot)
python main.py --dashboard            # regenerate dashboard/data.json
python main.py --sync-github --health --dashboard --commit-push   # CI mode
python -m unittest discover -s tests -t .   # run tests
```

Environment variables: `GITHUB_TOKEN` (optional, raises rate limits),
`REPORT_USER` (username to track, default `Arunachalam07-glich`),
`GITHUB_REPO` (repo to monitor, default `developer-activity`),
`REPORT_OWNER` (repo owner, defaults to the username).

## Design guarantees

- **Commit-only-meaningful**: reports are written only when content differs;
  empty runs exit with "No new report to save" and produce no commit.
- **No force-push**: pushes retry up to 3 times with `git pull --rebase`
  between attempts, then fail loudly.
- **Least privilege**: workflows grant only `contents: write`.
- **Pagination + dedup**: all list endpoints follow `Link: rel="next"` and
  deduplicate by `id`/`sha`/`number`.
- **Accurate heatmap**: contributions use the commit *author* date in UTC and
  exclude merge commits, mirroring GitHub's counting rules.

## Dashboard (GitHub Pages)

Enable Pages in repo settings → Source: *Deploy from a branch*, branch `main`,
folder `/dashboard`. The dashboard reads `data.json` committed next to it, so
no secrets or CORS workarounds are needed.

## Scheduling

See [docs/scheduling.md](docs/scheduling.md) for the cron diagnosis, the fixes
applied, and free external-scheduling fallbacks.

## Optional: contribution graph automation

`.github/workflows/contribution-graph.yml` is **disabled by default** and uses
the third-party action `bcanseco/github-contribution-graph-action@v2.0.2`.
It is manual-dispatch only, pinned to an exact version, never force-pushes,
never backdates (`MAX_DAYS=1`), and marks its commits with an explicit
`chore(actions):` message. Enable it only after explicit approval.
