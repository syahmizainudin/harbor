# Plan: a Status section in Admin, and a disk space guard

Status: planned 2026-12-31, from the planned-features list ("Status in Admin" and "Disk space guard", both marked Plan it). Phase 1 (the Status section) is built. The guard is not, and questions 3 and 4 are open.

## What was asked

- "Status in Admin": the checks of `harbor doctor` on the page, with free space per folder, the last backup and the versions in use.
- "Disk space guard": downloads and conversions wait, with a note, while the drive they write to has less than a set number of GB free.

They are one plan because both need the same thing first: the free space of every drive harbor writes to.

## What happens today

- **Nothing in harbor looks at free space**, except video-shelf's converter, which keeps its own cache under `HARBOR_VIDEO_CACHE`. A download into a full drive fails with the system's error text ("No space left on device"), its `.part` is removed, and the next download in the queue fails the same way.
- **`harbor doctor` is a command only.** To learn that ffmpeg is missing, a library folder is gone or `.env` is readable by others, you open a terminal. `maint.doctor(settings)` already returns `(level, message)` pairs, so the page can show them without parsing text.
- **Backups leave no trace on the page.** Nothing says when the last one ran.

## Part 1: free space

One small function in harbor, `space.py`: for a list of folders, the drive each is on (`os.stat().st_dev`), and that drive's total and free bytes (`shutil.disk_usage`). Folders on one drive are grouped, so a drive is listed once with the folders that use it.

The folders: the default download folder, each library, video and games folder, watch folders, the data folder (`~/.local/share/harbor/`), the library's covers, the video cache and the default backup folder. A folder of yours that doesn't exist is listed as missing, not skipped; harbor's own are listed once they exist.

## Part 2: the Status section

A new section in Admin, **Status**, for `settings.manage` (it shows server paths and settings, as the Settings section does).

| Block | What it shows | From |
|---|---|---|
| Checks | Each doctor line with its level: ok, warning, problem | `maint.doctor`, minus the port check, which only makes sense while harbor is stopped |
| Drives | One row per drive: free, total, a bar, and the folders on it. Red under the guard's limit, once there is one (part 3) | Part 1 |
| Backups | When the newest backup in the default folder was made, and how many are kept | The folder's `YYYYmmdd-HHMMSS` names |
| Versions | Harbor and each tool: running version, with a note when it isn't the pinned one, or when another is installed since the start | `maint._pins` and each tool's `__version__` |

- **Asked for when the section opens** and on a **Check again** button: `GET /api/admin/status`. It is never part of `/api/state`, because doctor opens every database and that is too much for a one-second poll.
- **Read-only.** Doctor opens databases with `mode=ro` and changes nothing; the section has no button that changes anything.
- **Folder paths** of Library, Video and Games go only to people who manage that library, because their own pages show them to nobody else. Others see the drive and how many folders.
- **No secrets.** Doctor's text already never holds a key (`AGENTS.md`); a test reads the answer for the `.env` key and the TMDB token.
- Doctor reads the settings harbor is running with (`LiveSettings.in_use`), not a fresh read of `.env`, so the page shows the running state. For the same reason it uses the pins and third-party modules harbor started with: loading a module again would reset its settings. A note says so when `.env` changed after start.

## Part 3: the guard

One setting, `HARBOR_MIN_FREE` (such as `5G`; empty or 0 is off), also on the Settings tab as a "now" setting.

| Where | What it does when the drive is short | Lands in |
|---|---|---|
| A queued download | Stays queued, with "waiting for space on /mnt/d" on its row, the way quiet hours hold downloads. It starts when space returns | dl-queue: `DownloadQueue(min_free=)`, checked in `_next_runnable` with the lanes and hours |
| A running download | Carries on. If the drive fills, it fails with "the disk is full" in plain words instead of the system's error text. The downloads behind it then wait instead of failing one after another | dl-queue: `_failure` names `ENOSPC` |
| A queued conversion | Stays queued with the same note. A conversion needs up to the archive's own size beside it | cbz-webp: `JobQueue(min_free=)` |
| The page | A note on Downloads and Convert, a line in the activity strip, and a row under **Needs you** on Home | `/api/state` keys `download_low_space`, `convert_low_space`: how many jobs are held and the limit. No folder: a held job's row already names its own folder to its owner, and the drives are in Status. Guests get neither key. `test_page_and_merged_state` pins both |

- **A held job is not a failed job.** Nothing is cancelled and nothing is deleted to make room. Harbor never frees space by itself.
- **A file's size is known only once its download has started**, so a queued download is held by the limit alone. A download that then learns its file is larger than the space left above the limit stops at once with "not enough space: needs 12 GB, 8 GB free", before it writes anything, instead of filling the drive. **Retry** starts it again.
- The check is one `disk_usage` call per folder, cached for a few seconds, so a queue of 500 downloads costs one call.
- Videos watched while they arrive, and video conversions, keep their own caps and are left alone.

## Phases

1. **Status, in harbor only:** `space.py`, `AdminAPI` `status`, `Status.svelte` with its rows worked out in `statusrows.js` and tested in `web/test/`. Tests in `tests/test_status.py` (no `settings.manage`: 403; guest: 401). **Built.**
2. **The guard in dl-queue**, released, then harbor: the setting, the state key, the notes on the page, the pin.
3. **The guard in cbz-webp**, released, then harbor. `BaseQueue` is shared by copy, so if the hold goes there, both tools change together (`SharedCodeInStepTests`).

Phase 1 is useful by itself and touches no tool. Phases 2 and 3 can swap.

## Questions

1. **Who sees Status?** Assumed for phase 1, not yet confirmed: `settings.manage`. Alternative: a new `status.read` permission, so someone can see it without being able to change settings.
2. **Scheduled doctor?** Assumed for phase 1, not yet confirmed: no, only when the section opens. Alternative: run it once a day and put problems under Needs you.
3. **The default limit.** Recommended: off, as every new behaviour here starts. Alternative: on at 2 GB, since a full drive hurts more than a held download.
4. **Home.** Recommended: a low drive shows under Needs you for people with `settings.manage` only. Alternative: everyone whose job is held sees why (the row's note already tells them).
