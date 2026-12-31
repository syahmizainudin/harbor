# Plan: downloads that carry on after a restart

Status: planned 2026-12-31, from the planned-features list ("Resume after a restart", marked Plan it). The questions were answered the same day (at the end), and the design changed with them: it carries on after a kill too, from a safe point. Both phases are built (dl-queue 0.8.0).

## What was asked

- "A download carries on from its `.part` file after harbor restarts. Today it starts over."

## What happened before

- **Inside one run, downloads already continue.** dl-queue keeps the `.part` between attempts and asks for the rest with `Range` and `If-Range`, using the file's `ETag` or `Last-Modified` as proof that it hasn't changed. A server that doesn't agree sends the whole file, and the download starts over by itself.
- **A restart throws that away**, in three places:
  1. The `.part` path and the proof live in a local variable of `DownloadQueue._run`, not on the job, so nothing can save them.
  2. Shutdown marks running jobs cancelled, and a cancel removes the `.part` (`_discard`).
  3. `QueueStore` saves only the file name, and at restore removes a leftover `.part` "so it isn't mistaken for another file" (`harbor/state.py`).
- So `pm2 restart harbor` in the middle of a 20 GB download costs all of it. `AGENTS.md` states this as a rule today: "resuming across restarts is not supported".

## The design

Carrying on is the same request dl-queue already makes between attempts. What is new is keeping what that request needs, and knowing how much of the `.part` can be trusted.

**The safe point.** While a download runs, dl-queue flushes the `.part` to disk (`fsync`) every 64 MB, or every minute on a slow one, and only then notes the size on the job. Everything below that size is really on the disk, however harbor stopped. A restored download cuts its `.part` back to the safe point and asks for the rest, so a stop costs at most the last stretch.

This replaces the first idea, a mark written after a clean stop. Many stops aren't clean: shutting the computer down can end harbor without warning, and a stalled server can hold a stop for 60 seconds (the socket timeout), while pm2 waits only 15. One missing mark would have made every download start over.

**In dl-queue:**

- The job carries `resume`: the file name it reserved, the proof (`validator`) and the safe size. None of them is secret, but the page doesn't need them, so they stay out of `to_dict()`, and the web API never takes them from a request.
- **Keeping is opt-in:** `DownloadQueue(keep_parts=False)` by default, so standalone dl-queue behaves exactly as today, never flushes, and Ctrl+C leaves nothing behind. With it on, a shutdown (`_stopping`) keeps the `.part`; a cancel or a final failure removes it.
- `add(..., resume=)` starts a job that holds the same name from the moment it is queued, and at its first attempt cuts the `.part` to the safe size and sends `Range` with `If-Range`. Everything after that is today's code: 206 continues, 200 and 416 start over.
- **A queued job can now have a `.part`**, which never happened before. Cancelling one, and `cancel_all`, end the job without running it, so both must remove its `.part` and release its name. So must a failure before the first request (no key, no address from `url_for`).
- **Starting over clears the safe size first**, and tells `on_change`, before the first byte is overwritten.

**In harbor:**

- Harbor turns `keep_parts` on only when `HARBOR_RESTORE` is on. Otherwise nothing would ever pick the files up again.
- `QueueStore` saves `resume` with every unfinished download, queued ones too: one that is still waiting at the next restart (paused, quiet hours) must not lose its place.
- `QueueStore` flushes its own file before it replaces the old one. A safe size that was cleared is saved at once, not with the next batch: an old record must never describe a file that is being overwritten. Any other old record is harmless, because its safe size is only smaller.
- **Harbor removes what it won't use.** At restore, the `.part` of every saved download that isn't carried on (a failed check below, a missing key) is removed, as the leftover `.part` was. (For a missing key it was left behind until now.) A download whose folder isn't there (a drive not connected) keeps its record and is tried again at the next start. With `HARBOR_RESTORE` turned off, the next start removes what the last run kept. With Download off, its saved jobs are parked and their `.part` files stay.
- The row says "carrying on from 62%" once the server agreed, or "starting over: the file changed on the server" when it didn't.

**A `.part` is carried on only when all of these hold.** Otherwise the download starts over, as today:

| Check | Why |
|---|---|
| The download has a proof (`ETag`, not a weak one, or `Last-Modified`) | Without one the server can't tell us the file changed |
| The `.part` exists, and is at least as large as the safe size | A smaller or missing file is not the one we wrote |
| No finished file took its name meanwhile | dl-queue never replaces an existing file |
| The download is restored with its key (the `.env` key or a saved site key) | A download skipped for a missing key has its `.part` removed |

**What stays as it is:**

- **Secrets.** A Real-Debrid download asks for a fresh address at each attempt (`url_for`); that address is still never saved. Only Real-Debrid's own link is, as today.
- **Conversions start over.** They are fast next to a download, and a half-written `.cbz` is never kept.
- Lanes, quiet hours and the speed limit apply to a restored download like any other: it carries on when its turn comes.
- The shutdown order: save, disable the store, stop the queues. Nothing new has to finish within pm2's 15 seconds.

## Phases

1. **dl-queue:** `resume` on the job, `keep_parts`, the safe point, `add(resume=)`, and tests against its `FileServer`: a stop, a changed file, a server without ranges, a `.part` longer and shorter than the safe size, damaged bytes after the safe point, cancelling a queued job that has a `.part`, a failure before the first request, and `keep_parts` off leaving nothing. Released as a minor version.
2. **harbor:** `QueueStore` (the same `format`: an old file still restores, starting over, and an older harbor can read a new one), removing what isn't carried on, the row's words, the pin. `AGENTS.md`'s "Saved jobs" rules and the README's "Unfinished jobs survive a restart" change with it. Tests in `tests/test_state.py` (two restarts in a row with the download still queued among them), and in `tests/test_limits_watch.py` a real `harbor ui` stopped mid-download, once with SIGTERM and once with SIGKILL.

**What flushing costs**, measured once each: on a Linux disk, 512 MB flushed every 64 MB took 0.97 s instead of 0.29 s, with no pause above 0.24 s. On a Windows drive under WSL (`/mnt/c`), 192 MB took 1.69 s instead of 1.46 s, with no pause above 0.14 s. A network share is not measured.

## What it can't do

- A drive that isn't connected but leaves its empty folder behind looks like a folder without the `.part`: the download starts over there, and the old `.part` stays on the drive.
- A server that doesn't support ranges (some file hosts, generated downloads) still starts over. The row says so.
- A file that changed on the server starts over. That is the point of the proof.
- The safe point is as good as the disk's own flush. A drive or a network share that says "written" too early can still lose data in a power cut.

## Answers (2026-12-31)

1. **After a crash or a kill too?** Yes, from the safe point.
2. **An extra check of the result?** No. The size must match, and an archive headed for Convert is tested there, as today. Damage inside a file of the right size would not be noticed.
3. **How long is a `.part` kept?** As long as its download is in the queue. Cancelling it removes the file. A download left paused keeps its disk space.
