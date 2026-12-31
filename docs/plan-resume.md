# Plan: downloads that carry on after a restart

Status: planned 2026-12-31, from the planned-features list ("Resume after a restart", marked Plan it). Nothing is built. The questions at the end are open.

## What was asked

- "A download carries on from its `.part` file after harbor restarts. Today it starts over."

## What happens today

- **Inside one run, downloads already continue.** dl-queue keeps the `.part` between attempts and asks for the rest with `Range` and `If-Range`, using the file's `ETag` or `Last-Modified` as proof that it hasn't changed. A server that doesn't agree sends the whole file, and the download starts over by itself.
- **A restart throws that away**, in three places:
  1. The `.part` path and the proof live in a local variable of `DownloadQueue._run`, not on the job, so nothing can save them.
  2. Shutdown marks running jobs cancelled, and a cancel removes the `.part` (`_discard`).
  3. `QueueStore` saves only the file name, and at restore removes a leftover `.part` "so it isn't mistaken for another file" (`harbor/state.py`).
- So `pm2 restart harbor` in the middle of a 20 GB download costs all of it. `AGENTS.md` states this as a rule today: "resuming across restarts is not supported".

## The design

Carrying on is the same request dl-queue already makes between attempts. What is new is keeping what that request needs across the restart, and being strict about when the old bytes can be trusted.

**In dl-queue:**

- The job carries its resume details as plain fields, shown in `to_dict()`: the file name it reserved and the proof (`validator`). Neither is secret.
- **Keeping is opt-in:** `DownloadQueue(keep_parts=False)` by default, so standalone dl-queue behaves exactly as today and Ctrl+C leaves nothing behind. With it on, a shutdown keeps the `.part` and flushes it to disk (`fsync`) before the worker stops; a cancel by the user still removes it. The shared `BaseQueue.shutdown()` already sets `_stopping` before it cancels running jobs, so `DownloadQueue` can tell the two apart and cbz-webp's copy doesn't change.
- `add(..., resume={"filename", "validator", "size"})` starts a job that reserves the same name and, at its first attempt, sends `Range` from the `.part`'s size with `If-Range`. Everything after that is today's code: 206 continues, 200 starts over, 416 starts over.

**In harbor:**

- Harbor turns `keep_parts` on only when `HARBOR_RESTORE` is on. Otherwise nothing would ever pick the files up again.
- `QueueStore` saves the three fields with each running download, in the save that already runs before shutdown, and passes them back at restore.
- **Harbor removes what it won't use.** At restore, the `.part` of every saved download that isn't carried on (a failed check below, a missing key, a folder that is gone) is removed, as the leftover `.part` is today. So a `.part` exists only while its download is in the queue.
- **The clean-stop mark is its own small file**, next to the saved-jobs file. The download module writes it after `queue.shutdown()` has returned, when every `.part` is flushed. Start-up reads it and deletes it before anything else, so a later crash can't reuse it. The saved-jobs file is still never written after shutdown disables the store: that rule in `AGENTS.md` stays.
- The row says "carrying on from 62 %" once the server agreed, or "starting over: the file changed on the server" when it didn't.

**A `.part` is trusted only when all of these hold.** Otherwise the download starts over, as today:

| Check | Why |
|---|---|
| The last stop was clean: the mark is there | After a crash or a power cut the end of a `.part` can hold bytes that were never written properly, and no later check would notice |
| The download has a proof (`ETag`, not a weak one, or `Last-Modified`) | Without one the server can't tell us the file changed |
| The `.part` exists, and is at least as large as the size saved with the job | A smaller or missing file is not the one we wrote |
| No finished file took its name meanwhile | dl-queue never replaces an existing file |
| The download is restored with its key (the `.env` key or a saved site key) | A download skipped for a missing key has its `.part` removed, as today |

**What stays as it is:**

- **Secrets.** A Real-Debrid download asks for a fresh address at each attempt (`url_for`); that address is still never saved. Only Real-Debrid's own link is, as today.
- **Conversions start over.** They are fast next to a download, and a half-written `.cbz` is never kept.
- Lanes, quiet hours and the speed limit apply to a restored download like any other: it carries on when its turn comes.
- pm2 gives harbor 15 seconds to stop (`kill_timeout` in `ecosystem.config.cjs`). Flushing the open `.part` files fits well inside that; a test stops a real `harbor ui` mid-download and checks.

## Phases

1. **dl-queue:** the fields on the job, `keep_parts`, `add(resume=)`, and tests against its `FileServer` (a clean stop, a changed file, a server without ranges, a `.part` that shrank, and `keep_parts` off leaving nothing). Standalone dl-queue doesn't save jobs and keeps the default, so nothing changes for it. Released as a minor version.
2. **harbor:** `QueueStore` (a new `format` number; an old file restores as today), the clean-stop mark, removing what isn't carried on, the row's words, the pin. `AGENTS.md`'s "Saved jobs" rules and the README's "Unfinished jobs survive a restart" change with it. Tests in `tests/test_state.py`, and one in `tests/test_limits_watch.py` with a real subprocess.

## What it can't do

- A server that doesn't support ranges (some file hosts, generated downloads) still starts over. The row says so.
- A file that changed on the server starts over. That is the point of the proof.
- After a crash, a power cut or `kill -9`, everything starts over (question 1).

## Questions

1. **After a crash too?** Recommended: no, only after a clean stop. Alternative: after a crash, cut the last few MB off the `.part` and carry on. That saves more, but a damaged file would not be noticed until you open it.
2. **A check of the result.** Recommended: none beyond today's (the size must match, and an archive headed for Convert is tested there). Alternative: keep a running SHA-256 across the restart, which means reading the whole `.part` again at start-up.
3. **How long is a `.part` kept?** Recommended: as long as its download is in the saved-jobs file. A download you cancel after the restart removes it, as now. Alternative: drop `.part` files older than a few days.
