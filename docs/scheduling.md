# Scheduling diagnosis and fixes

## Symptom

Cron `17 1 * * *` (= 01:17 UTC = 06:47 IST) never fires, while manual runs
(`workflow_dispatch`) succeed.

## Diagnosis

1. **The cron itself is valid.** `python cron_check.py` → `True []`.
   GitHub Actions cron is always UTC; 01:17 UTC is 06:47 IST as intended.
2. Most likely causes, in order of probability:
   - **Default branch mismatch.** `on.schedule` only triggers when the
     workflow file exists on the *default* branch. If the repo default branch
     is not `main` (or the file was merged later), the schedule never
     registers. Verify in Settings → Branches.
   - **60-day inactivity disable.** GitHub automatically disables scheduled
     workflows on repositories with no commits/activity for 60 days. The
     Actions tab shows a banner if this happened. Any push re-enables it.
   - **Delivery delays/skips.** Scheduled runs are queued and can be delayed
     by several minutes or skipped entirely during GitHub incidents or
     high-load windows (exact-hour crons are the worst affected).
   - **Schedule silently changed.** Check the Actions tab → workflow →
     "Schedule" trigger history rather than assuming.

## Fixes applied

- `workflow_dispatch` kept (manual + external triggering possible).
- `timeout-minutes: 15` so a wedged run cannot burn the queue slot.
- Concurrency group `daily-github-activity` with `cancel-in-progress: false`
  prevents overlapping runs; recovery is via retry, not cancellation.
- `main.py --commit-push` now pushes with up to 3 attempts, rebasing between
  them (`push_with_retry`), so a non-fast-forward push (the most common
  failure once the schedule *does* fire) self-heals. Never force-pushes.
- If nothing meaningful changed, the run exits 0 without committing, so daily
  runs cannot create empty commits that would fight with branch protection.

## Free external scheduling fallback

If GitHub's scheduler remains unreliable for this repo:

1. Create a fine-grained PAT with **only** `Actions: write` on this one repo.
2. Register a free cron service (e.g. cron-job.org free tier) to call:

   ```
   POST https://api.github.com/repos/Arunachalam07-glich/developer-activity/actions/workflows/daily-activity.yml/dispatches
   Authorization: Bearer <PAT>
   Content-Type: application/json
   {"ref": "main"}
   ```

3. Schedule it at 01:17 UTC. The workflow still enforces its own concurrency
   group, so a double-trigger is harmless.

Security notes: the PAT is stored in the external service, so scope it to one
repo and one permission, and rotate it periodically. Do not use a classic PAT
with full `repo` scope.

## Verification

```bash
python cron_check.py                       # → True []  (expression valid, no warnings)
python -m unittest tests.test_scheduling   # cron + retry/recovery tests
```
