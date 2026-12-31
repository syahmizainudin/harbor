# Plan: a Status section in Admin, and a disk space guard

Status: planned 2026-12-31, from the planned-features list ("Status in Admin" and "Disk space guard", both marked Plan it). Phase 1 (the Status section) is built and released in harbor 0.16.0. The guard (phases 2 and 3) is built: dl-queue's part is in dl-queue 0.9.0, harbor's in harbor 0.18.0.

## What was asked

- "Status in Admin": the checks of `harbor doctor` on the page, with free space per folder, the last backup and the versions in use.
- "Disk space guard": downloads and conversions wait, with a note, while the drive they write to has less than a set number of GB free. (Conversions were left out later, see the answers.)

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

Downloads wait while a drive is short of space. Off until a limit is set.

| Setting | What it is | Where |
|---|---|---|
| `HARBOR_MIN_FREE` | The space to keep free, such as `5G`. Empty or 0 is off, the default | `.env`, and the Settings tab as a "now" setting |
| `HARBOR_MIN_FREE_ALSO` | Folders on other drives that must have that space too, such as `/mnt/c` | `.env` only, like every path. One that isn't there, or doesn't answer within two seconds, is a start-up note |

**Why the second one.** A disk can be a file on another disk. Under WSL the Linux disk reports its own size, often far more than is left on the Windows drive its file is on, so a guard that believes the first number never holds anything. Harbor doesn't look for that drive itself: only WSL needs it, and it would mean asking Windows. The named drives are listed in Status too. Deleting files inside Linux usually doesn't give space back to the Windows drive, so the README says to free space on that drive itself.

### What a download does (dl-queue)

`DownloadQueue(min_free=, space_also=)`, and a way to change `min_free` while it runs.

- **A queued download** stays queued while a drive it needs has less than the limit, the way quiet hours hold downloads, and starts by itself when space returns. Its row says "waiting for space". With the size it still needs, once that is known. When the short drive is one from `HARBOR_MIN_FREE_ALSO`, it says only "another drive is short".
- **One whose size doesn't fit.** The size is known only once the server has answered. If what is left to fetch (the total minus what is on the disk already) would take the drive under the limit, nothing is written and the download goes back to waiting with the space it needs, without using up a retry. Smaller downloads behind it may start.
- **The size is checked once**, before a file name is picked, a safe point is given up or a byte is written. After that the download is running and finishes, also after a retry. So a waiting download has either no file and no name, or the `.part`, safe point and name it came with.
- **It isn't asked again and again.** The drive's answer is stored, one function decides for a queued download and for one just answered, and a download that was put back waits a few seconds before the server is asked again. What has been written since a drive answered is taken off its answer, or a running download would seem to make room.
- **It keeps its partial file.** A download carried on from a safe point (`docs/plan-resume.md`) that has to wait keeps its `.part` and its safe point. Failing it instead would delete both.
- **No size from the server:** the limit alone decides.
- **Running downloads are counted.** What the others still have to write to that drive is taken off its free space first, or several big ones would each see the same room. For a drive from `HARBOR_MIN_FREE_ALSO`, all running downloads count.
- **A drive that fills anyway** (another program, no size): the download fails with "the disk is full" in plain words, and its `.part` is removed, as today.
- **Asking for free space never holds the queue's lock.** `disk_usage` on a drive that doesn't answer can hang. Each folder is asked in a thread of its own that a stop doesn't wait for, every few seconds and only while something is queued. No answer, an old one, or an error, means the download starts as it does today: the guard never blocks a queue because it can't tell.

### What the page shows (harbor)

- The held download's row, a note on Downloads, and the activity strip.
- `/api/state` gets `download_low_space`: the limit, how many of the downloads you can see are held, and, only with `settings.manage`, the short drives. A drive downloads go to is named only with `jobs.see_all`: the state doesn't say whose they are. Guests don't get the key. It holds only answers the queue already has: a poll never asks a drive.
- **Needs you on Home** gets a row for people with `settings.manage` only, naming the drive.
- In Status, a drive under the limit is red. One with more free, but not enough for a waiting download's size, isn't, and its row on Home says so.

### Left alone

- **Conversions.** One that deletes its original usually frees space, so holding it could keep a drive full. One that runs out of room fails, its `.part` is removed and the original stays.
- **Unpacking into Games** isn't checked: a game's unpacked size isn't counted when its zip is downloaded.
- Videos watched while they arrive, and video conversions, have their own caps.
- Nothing is cancelled or deleted to make room. Harbor never frees space by itself.

## Phases

1. **Status, in harbor only:** `space.py`, `AdminAPI` `status`, `Status.svelte` with its rows worked out in `statusrows.js` and tested in `web/test/`. Tests in `tests/test_status.py` (no `settings.manage`: 403; guest: 401). **Built.**
2. **The guard in dl-queue**, with its tests, then a release. **Built, in dl-queue 0.9.0.**
3. **The guard in harbor:** the two settings, the state key, the notes on the page, Home, Status, the pin. **Built.**

## Answers (2026-12-31)

1. **Which drive?** The one written to, plus the drives named in `HARBOR_MIN_FREE_ALSO`.
2. **Conversions?** Not held. cbz-webp doesn't change.
3. **The default limit?** Off.
4. **Home?** Only people with `settings.manage` see a low drive under Needs you.

Two assumptions from phase 1 stay as they were built, and were not asked again: Status is for `settings.manage`, and the checks run only when the section opens.
