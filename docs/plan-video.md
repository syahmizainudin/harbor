# Plan: a video series library and player

Status: planned 2026-12-24, from the planned-features Inbox. **Phase 0 done 2026-12-24** (findings below, the user's Windows Chrome included). **Phase 1 built 2026-12-24** in `video-shelf`, **released 2026-12-28 as video-shelf 0.1.0** (public on GitHub). **Phase 2 built 2026-12-28** in harbor, **released the same day in harbor 0.4.0**. **Phase 3 built 2026-12-28** in both repos (released the same day in video-shelf 0.2.0 and harbor 0.4.0): converted copies are MP4 files, not HLS. **Phase 5's styled subtitles built and released 2026-12-28** in video-shelf 0.3.0 and harbor 0.5.0; its lookup is in video-shelf 0.4.0 and harbor 0.6.0. **Picture (PGS) subtitles** are in video-shelf 0.5.0 and harbor 0.7.0. **Phase 4 (converting the picture) released 2026-12-30** in video-shelf 0.6.0 and harbor 0.11.0, with **Convert season** in video-shelf 0.7.0 and harbor 0.12.0; checked in Chrome on Linux with generated clips, not on a phone or TV. **Videos watched while they arrive** are in video-shelf 0.8.0 and harbor 0.13.0 (`docs/plan-p2p-debrid.md`). **Decided 2026-12-24**: the user answered Q1–Q8 (see "Decisions" at the end). Q1–Q4 went with the recommendation. Q5 (metadata) and Q6 (guests) went with the alternative, and the sections below are written for those answers.

## What was asked

> Add a library or catalog for video series streaming. Make it as a new module. All commits should be using my personal github account. Use the best tech stack and language needed and do not just default to python.

**What it is** (Q1, decided): a library of the user's own video files on disk (TV series, anime, other series), organised by series, season and episode, and played in the browser from harbor with progress kept per harbor user. This follows the cbz-shelf (comics) and rpgm-shelf (games) pattern. It is not a catalog of what is on outside streaming services.

## Where it lives

A new public tool, working name **`video-shelf`** (named like `cbz-shelf` and `rpgm-shelf`). It holds the scanner, the database, the per-user progress, the player page, the byte serving and the ffmpeg work. Harbor adds it as a built-in module `video` with a **Video** tab, plus permissions, audit lines, backup and doctor, and indexes finished downloads that land in a video folder. Harbor's rule still holds: behaviour belongs in the tool, and harbor holds the glue (Q3, decided).

**Git identity:** before the first commit in the new repo, run `git config --local user.email 118580962+syahmizainudin@users.noreply.github.com`. Check `git config --local user.email` before every commit, in harbor too. The repo goes under `github.com/syahmizainudin/` like the other tools.

## The stack, part by part (Q2, decided)

The item asks for the best stack, not Python by default. So each part is argued on its own:

| Part | Recommended | Why |
|---|---|---|
| Decoding, probing, remuxing, transcoding, subtitle extraction | **ffmpeg / ffprobe** (C, a system program) | Nothing else comes close. Every media server (Jellyfin, Plex, Emby) runs ffmpeg underneath. Whatever language the tool uses, its media work is starting ffmpeg and reading the result. |
| Playing in the browser | **`<video>`**, for files the browser plays as they are and for converted copies | `<video>` with Range requests is all both need. (Planned first with hls.js for streams made while you watch; dropped in phase 3.) |
| The page | **Svelte 5 + Vite**, built file committed | The same as harbor's page (`docs/plan-frontend.md`), so one toolchain. Node only builds it; nothing from npm runs at run time. |
| Database | **SQLite** | The same as every other tool here. Backup and doctor already handle it. |
| Server, scanner and harbor glue | **Python**, inside harbor's process, on harbor's own port | Explained below. |

**Why the server part stays Python.** This is not a default. A Go (or Rust) server was weighed against it:

- **Harbor's server already streams files.** cbz-webp's shared server has `FileBody`: files are sent in 256 KiB chunks and a `Range: bytes=` request gets a 206, one thread per request. That is what a `<video>` element needs to play and seek. HLS segments are small files, served by `get segment?…` (query parameters work around the "no `/` in an action" rule).
- **Harbor's port gives security and remote use for free.** Video is not untrusted code, so the Games reason for a second origin doesn't apply. On harbor's port, sign-in is the normal cookie, permissions are `can()`, and `check_reach` (HTTPS, allowed hosts, accounts) already covers phones and other devices. Other devices are most of the point of streaming.
- **A Go server would cost the following:**
  - A second process and port. Harbor would have to start it, stop it and check it in `doctor`.
  - Token auth, because it must never read harbor's cookie.
  - CORS for hls.js.
  - The Games limit: 127.0.0.1 only, so no remote play until it has its own `check_reach` rules and `tailscale serve` address.
  - A build and release story for a binary. pm2 runs a checkout, and this machine has no Go or Rust toolchain.
- **What Go would gain:** cheaper concurrency when many people watch long streams at once, and tidier supervision of many ffmpeg processes. For a household that is a few streams, and the bytes come from the disk either way.
- **When to revisit:** if phase 4 (full transcoding) or more than a handful of viewers at once show the Python server can't keep up, move only the streaming part to a Go sidecar then, with measurements in hand.

*Not recommended:* a Go server on its own port for pages, API and streams. Also not recommended: running Jellyfin beside harbor and linking to it. It is the mature answer to "stream my series", but it has its own accounts, page and permissions, harbor couldn't frame or guard it, and two sign-ins defeat the point of a module. Worth saying plainly: if the goal is only to watch series, installing Jellyfin is far less work than this plan.

## The hard part: what a browser can play

A browser plays only some containers and codecs. On Chrome for Windows (the user's browser, through WSL):

| File | What happens | Server work |
|---|---|---|
| MP4/WebM with H.264, VP9 or AV1 video and AAC, Opus or MP3 audio | Plays as it is | **Direct play:** send the file with Range. No ffmpeg. |
| MKV with those codecs | Chrome 149 plays it as it is (phase 0). Safari and Firefox untested, and may not | **Direct play** in Chrome. **Remux** (HLS with `-c copy`, 150× real time) for browsers that can't open it. |
| Video Chrome plays, with AC3, E-AC3, DTS or TrueHD audio | Video plays, no sound | **Audio transcode:** copy the video and turn the audio into AAC. Cheap. |
| HEVC (H.265) | Depends on the computer: Chrome plays HEVC only with hardware decoding. The user's Windows Chrome 159 played HEVC 10-bit in phase 0, and Chrome on Linux failed silently | The page asks the browser (`MediaSource.isTypeSupported`) and tells the server what it can play. If the browser can't play it: full transcode, or refuse. |
| 10-bit H.264 | Chrome on Linux (149) and on the user's Windows (159) both played it in phase 0 | Direct play where the browser says it can. |
| Anything needing a **full video transcode** | | Expensive. This machine has 4 cores and no GPU visible to WSL, so a 1080p transcode is about real time at best with `libx264 veryfast`, and only one at a time. |

So the ladder is **direct play, then remux, then audio transcode, then full transcode**. Each step is a phase. Full transcoding comes last and is decided after phase 0's measurements (Q4). The user's files include HEVC MKVs and PGS subtitles (Q7). Phase 0 found that the user's Windows Chrome decodes HEVC 10-bit on the GPU, so on that computer phase 4 is only for PGS. Devices without HEVC decoding (Linux Chrome, some phones and TVs) still need it for HEVC.

**Subtitles:**

- `.srt`/`.vtt` next to the file become WebVTT in Python, which is a few lines.
- `.ass`/`.ssa` (common for anime) become WebVTT in phase 1, which loses their styling. The user's files use ASS (Q7), so styled ASS is its own phase (phase 5), with JASSUB (libass built for WebAssembly, several licences including LGPL-2.1, see phase 5; bundled, no CDN). Fonts attached to the MKV are pulled out with ffmpeg and served beside the subtitles.
- Subtitles embedded as text are pulled out with ffmpeg.
- Image subtitles (PGS, VobSub), which the user's files have (Q7), can only be burned into the picture. That is a full transcode, so they come with phase 4. Until then, the player lists the track as "needs conversion".

## Series, seasons and episodes, from local files

- **Library folders** like cbz-shelf's roots. A series is a folder under a root. Seasons are `Season 1`/`S01`/`Specials` subfolders, or none.
- **Episode numbers from names.** Patterns to recognise:
  - `S01E02`, `s1e2`, `1x02`
  - `S01E01-E02`, for a file holding two episodes
  - Anime absolute numbering: `[Group] Show - 02 [1080p].mkv`
  - Dates, for daily shows: `2024-05-01`
  - A file nothing matches is listed under "Other" in its series, never dropped.
- **Kodi `.nfo` files** (`tvshow.nfo`, `<episode>.nfo`) are read when present, for title, plot, year and episode titles. They are local, standard, and what tools like Sonarr write.
- **Pictures:**
  - Posters: `poster.jpg`, `folder.jpg` or `cover.jpg` in the series folder.
  - Episode thumbnails: `<episode>-thumb.jpg`, or else a frame ffmpeg takes from 10% in.
  - Generated pictures go in the tool's data folder, never the series folder.
- **Never changes the user's video files**: folders are only read, as in cbz-shelf.
- Local details always come first. An online lookup only fills what the files don't say (next section).

## Looking series up online (Q5, decided: opt-in)

Off by default. When it is on, the **server** asks an outside service about a series. The page still makes no outside requests: pictures are downloaded by the server and served from the tool's data folder.

- **Providers:**
  - **AniList** for anime. Its API is public GraphQL and needs no key.
  - **TMDB** for everything else. It needs a key.
  - TVDB is not offered: it needs a paid key.
- **Settings:**
  - `HARBOR_VIDEO_LOOKUP`: `off` (the default), `anilist`, `tmdb` or `both`.
  - `HARBOR_VIDEO_TMDB_KEY`, secret, handled like `HARBOR_API_KEY`:
    - only in `.env` or the environment, never on the Settings tab or in `EDITABLE`;
    - hidden from `repr`;
    - never in `/api/state`, a message or the audit log;
    - `doctor` says only whether it is set.
- **What is sent:** only a series' title and year, cleaned from the folder name. Never a file path, a user or a harbor address.
  - TMDB is reached over HTTPS with the key as a bearer header.
  - Requests are slowed to stay under the service's limits.
  - A failed lookup leaves the local details alone and is noted on the series.
- **Matching:**
  - The best match is taken only when it is clearly ahead of the others. Otherwise the series is marked "needs a match".
  - A user with `video.manage` can search and pick a match, or clear it. Picking is audited (`video match set`, the series and the provider's id).
  - A Kodi `.nfo` with a TMDB or AniList id wins over any search.
- **What is kept:** title, original title, year, plot, genres, poster, backdrop, and episode titles and plots. They are stored in the tool's database as a layer under the local one (as cbz-shelf's metadata layers do), so a refresh never overwrites what came from `.nfo`.
  - Pictures are saved in the tool's data folder, never the series folder.
  - A series is looked up when first found, then refreshed at most every 30 days, or when a manager clicks "Refresh".
- **Attribution:** TMDB's terms ask for it, so the series page shows "Details from TMDB / AniList" when they are used.

## Per user

- Progress per (user, episode): position, length, watched (past 90%), last watched. The player reports it every 10 seconds and when paused or closed, through the tool's API as the signed-in user (`user_of`, as cbz-shelf does). Watched episodes and progress bars show on episode rows.
- Continue watching: the latest unfinished episode per series, else the next unwatched one.
- Next episode: offered at the end of an episode, with an auto-play countdown.
- Mark a season or series watched or unwatched.
- Favourites per user, like Games.
- Guests (Q6, decided: guests too): a guest can browse and watch. Their progress, favourites and "mark watched" get a 200 answer but are not saved, as `GuestSafeLibraryAPI` does for the library, because there is no shared guest record.

## Harbor glue

- **Module `video`**, built in, off by default (`HARBOR_VIDEO=false`), so nobody needs ffmpeg until they turn it on. Settings, all through `config.VARS`:
  - `HARBOR_VIDEO_DB`
  - `HARBOR_VIDEO_SCAN` (rescan at start-up)
  - `HARBOR_VIDEO_FFMPEG` (path; default `ffmpeg` on `PATH`)
  - `HARBOR_VIDEO_STREAMS` (the most ffmpeg jobs at once, default 1)
  - `HARBOR_VIDEO_GUEST_STREAMS` (the most ffmpeg jobs guests may start, default 1)
  - `HARBOR_VIDEO_CACHE` (folder and size cap for HLS segments; cleared at start-up)
  - `HARBOR_VIDEO_LOOKUP` and `HARBOR_VIDEO_TMDB_KEY` (see "Looking series up online")
- **The tab frames `/video`**, as Library frames `/library`. The page, `/api/video/` and the streams are all on harbor's origin, so they need no tokens and no CORS.
- **Permissions and grants:**
  - `video.watch`: browse, play, own progress.
  - `video.manage`: folders, scans, matches, metadata refresh.
  - `video.watch` goes to the roles named Member and Reader the first time Video loads (`Module.grants`; built this way instead of a migration).
- **Guests** (Q6):
  - `perms.GUEST_PERMS` gains `video.watch`.
  - `guest_may` lets through `GET /video` and the read and stream actions of `/api/video/`, listed by name, and `POST progress` (answered 200 with `saved: false`, so pausing never sends a guest to sign in). Favourites, watched marks and manage actions answer 401.
  - **Per video folder**, a "Guests can see this" switch, as `library_access` has for libraries. A new folder is open to guests, as libraries are. `AdminAPI` keeps it under `roles.manage`, and it is audited.
  - Guests share `HARBOR_VIDEO_STREAMS` with everyone. A second setting, `HARBOR_VIDEO_GUEST_STREAMS` (default 1, 0 for direct play only), caps the ffmpeg jobs guests may start, so a signed-out visitor can't take the CPU.
  - A guest's `/api/state` gets `video_can` with only `video.watch`.
  - Tests go in `tests/test_accounts.py` (the guest set widens, as AGENTS.md requires), and a remote visitor reaches it only through `check_reach`'s HTTPS setup.
- **Audit:** `video folder added`, `video folder removed`, `video guests changed` (a folder's guest switch) and `video match set`. Progress and favourites are not audited.
- **State keys:** `video_can` (the page shows the tab only when it is there, as with `games_can`). Pinned in `test_page_and_merged_state`.
- **Downloads.** Video subscribes to `file.kept` (priority in `modules/__init__.py`): a download that lands inside a video folder is indexed at once, as Library does for books. No `after` key is needed, because the download's folder already says where it goes.
- **Backup and doctor:**
  - `harbor backup` and `harbor doctor` cover `video.db`.
  - `doctor` checks that ffmpeg and ffprobe run and prints their versions. With Video on and no ffprobe, it is an error: phase 0 showed the server must read codecs before playing (HEVC and AC3 fail silently), so Video refuses to start without it.
- **Shutdown:** ffmpeg jobs are killed before the module's database closes. Segments are temporary, and none are kept across restarts.
- **Settings tab:** `HARBOR_VIDEO_STREAMS` and `HARBOR_VIDEO_GUEST_STREAMS` as "now" settings. The cache cap and `HARBOR_VIDEO_LOOKUP` are "restart" settings. The TMDB key is never on it.

## Phases

### Phase 0: prototype (done 2026-12-24)

**How it was run:**

- **Clips.** Generated with ffmpeg 6.1.1 (Ubuntu): a moving test pattern with a burnt-in clock and a sine tone, so there is no real or copyrighted video and the clips can be the new repo's fixtures. 20 s at 720p:
  - H.264/AAC in MP4 and in MKV
  - H.264/AC3 MKV
  - H.264 10-bit MKV
  - HEVC 10-bit MKV
  - VP9/Opus WebM
  - An MKV with an embedded SRT track, an ASS track and an attached font

  Plus 60 s at 1080p for the CPU measurements. The builder script becomes `tests/fixtures/make_clips.sh` in `video-shelf`.
- **Server.** A `VideoAPI` on cbz-webp's shared `serve`, as harbor would mount it: `file` (a `FileBody`), `hls`/`seg` (ffmpeg writing fMP4 HLS, with the playlist's segment names rewritten to `seg?…`) and `vtt`.
- **Browser.** Playwright driving the **branded Google Chrome 149** installed at `/usr/bin/google-chrome` (headless, Linux), with hls.js 1.7.5 (Apache-2.0, 610 KB minified) inline. Playwright's own Chromium can't decode H.264 or AAC, so branded Chrome is the browser for the tool's e2e tests.

**What it found:**

| File | Chrome 149 (Linux), direct play | What the server must do |
|---|---|---|
| MP4 H.264/AAC | Plays, seeks (≈0.6 s) | Nothing |
| **MKV H.264/AAC** | **Plays and seeks directly**: Chrome now opens Matroska (`canPlayType` "maybe") | Nothing in Chrome. Remux only for browsers that can't (Safari and Firefox untested) |
| **MKV H.264 10-bit** | **Plays** (software decode) | Nothing. The user's Windows Chrome plays it too |
| MKV H.264/**AC3** | **Plays with no sound and no error**: 0 audio bytes decoded (`webkitAudioDecodedByteCount`), against 19–34 KB for the AAC clips in the same 2 s | Probe the audio codec with ffprobe and convert the audio. The page can't tell. `canPlayType` says no to AC3 and E-AC3 |
| MKV **HEVC 10-bit** | **Fails silently**: metadata loads and the clock runs, but the picture is 0×0 and no frames are decoded | Decide before playing, from ffprobe's codec and profile and the browser's `MediaSource.isTypeSupported` (it said no here). Never decide by trying to play |
| VP9/Opus WebM | Plays, seeks | Nothing |

- **Byte ranges through `FileBody` work.** One `Range: bytes=` per request gets a 206, and Chrome made 4 GETs of the file to play and seek (the prototype didn't log the Range headers). The shared server answers **HEAD** with 501. Chrome doesn't need it, but some players and casting do, so if it's ever needed it is a change in cbz-webp. Every request is a new connection (HTTP/1.0), which is fine for a household.
- **HLS with hls.js:**
  - **Remux** of H.264/AAC: first segment ready in 0.4 s, first frame in 0.8 s.
  - **Audio conversion** of AC3 to AAC: first segment 1.6 s, first frame 2.9 s.
  - **Full conversion** of HEVC 10-bit to H.264 at 720p: first segment 5 s, first frame 5.6 s.
  - Remuxing AC3 without converting it fails in hls.js (`bufferAddCodecError`), as expected.
- **Seeking in a growing (`EVENT`) playlist stops at the playlist hls.js last fetched.** A seek to 14 s landed on 4–12 s, even where the remux had finished in under a second: hls.js hadn't reloaded the playlist yet. Phase 3 should write the **whole playlist at once** (segment times from the keyframes, or fixed lengths) and start ffmpeg at the segment asked for. Jellyfin does it this way, and full conversion needs it in any case. For remux and audio conversion it's simpler still to let the job finish, since a 24-minute episode takes seconds to about a minute.
- **Subtitles.** External and embedded SRT and ASS all became WebVTT through ffmpeg and loaded as `<track>`s (5 of 5 cues each). ASS kept only italics and bold, which confirms phase 5 (JASSUB) for styled anime subtitles.
- **CPU on this machine** (4 cores, 1080p, 60 s of generated test pattern at 7–10 Mbps; how real episodes compare isn't measured, so check with a real file before phase 4):

  | Job | Speed | Cores needed to keep up at 1× |
  |---|---|---|
  | Remux, copy everything | 150× real time | 0.01 |
  | Copy video, AC3 5.1 → AAC stereo | 23× | 0.05 |
  | HEVC 10-bit → H.264 1080p, `veryfast` | 1.1× | 2.1 |
  | HEVC 10-bit → H.264 720p, `veryfast` | 2.5× | 1.2 |
  | HEVC 10-bit → H.264 1080p, `ultrafast` | 2.7× | 1.1 |
  | Web copy, H.264 1080p `medium` | 1.0× | 3.4 |

**What changes in the plan:**

1. **Phase 1 direct play covers most of the user's files in Chrome:** MP4, and MKV with H.264 (8- and 10-bit) and AAC.
2. **Phase 1 must check before playing.** ffprobe gives the codecs and the page reports what it can play (`isTypeSupported` with a codec string built from ffprobe's profile and level). The server then picks direct play or "can't play yet". This is not left to trying, because HEVC and AC3 fail silently.
3. **Phase 3 is mostly audio conversion** (AC3, E-AC3, DTS, TrueHD), which is cheap. Remuxing is for other browsers. It writes the whole playlist up front.
4. **Full conversion, for Q4 (still the user's call):**
   - Live at 1080p `veryfast` (1.1×) leaves almost no margin.
   - Live at 1080p `ultrafast` (2.7×) and at 720p `veryfast` (2.5×) have room for one viewer, with nothing measured for a second.
   - A web copy made ahead of time at `medium` runs at 1.0×, so a 24-minute episode takes about 24 minutes, using the whole machine.
   - Next step: measure one real HEVC episode before choosing.

**The user's Chrome on Windows** (Chrome 159, Windows 10/11 x64; run by the user through the prototype's `/check` page on 2026-12-24):

| Clip | Picture | Audio bytes in 2 s | `canPlayType` / MediaSource |
|---|---|---|---|
| MP4 H.264/AAC | 1280×720, 26 frames | 18 940 | probably / true |
| MKV H.264/AAC | 1280×720, 49 frames | 33 754 | Matroska "maybe" / false |
| MKV H.264/AC3 | 1280×720, 50 frames | **0** | AC3: no / false |
| MKV H.264 10-bit | 1280×720, 49 frames | 19 027 | probably / true |
| **MKV HEVC 10-bit** | **1280×720, 50 frames** | 19 411 | **probably / true** (hardware decoding) |
| WebM VP9/Opus | 1280×720, 49 frames | 19 900 | probably / true |

**So on the user's own computer, every one of their video formats plays directly. Only AC3 audio needs converting.**

- **Phase 4 matters much less.** It is needed for PGS subtitles (burned in), and for other devices that can't decode HEVC: Linux Chrome here, and phones and TVs untested.
- **Q4 stays open, but it no longer blocks anything.** Phase 4 can wait until a device that needs it turns up.
- **Phase 3's audio conversion is now the most useful step after phase 1**, because AC3 tracks are silent even on the user's own computer.
- **The playability check from point 2 is what makes this work across devices.** The same HEVC file plays directly on the user's Windows Chrome and is "can't play yet" on Linux Chrome. That decision comes from each browser's `isTypeSupported`, never from a fixed list.

### Phase 1: the tool, direct play (`video-shelf` 0.1.0; built 2026-12-24, released 2026-12-28)

- `Library`:
  - Roots, series, seasons and episodes.
  - Scan, plus `scan_file` for one new file.
  - ffprobe for length, codecs, profiles and tracks. Required: without it, nothing can be judged playable.
  - Playability: the page sends what it can play (`isTypeSupported` answers for the codec strings ffprobe's results give), and the server answers direct play or "can't play yet" with the reason.
- Posters and thumbnails. External subtitles turned into WebVTT.
- `VideoAPI(user_of=, can=, visible=)`:
  - Lists, series and episode pages.
  - `stream?id=` (a `FileBody`) and `subs?id=&track=`.
  - Progress and favourites.
- The page:
  - A grid of series, then a series page with seasons and episodes.
  - The player: `<video>`, subtitle menu, resume prompt, next episode.
  - Continue watching. Mobile layout.
- The `video-shelf` command runs it alone (one user, 127.0.0.1), like `rpgm-shelf`.
- Files the browser can't play show "can't play in the browser yet" with the reason (container or codec).

**Built 2026-12-24** in a new local repo, `/app/tools/video-shelf`. It has three commits under the personal noreply address. Pushed 2026-12-24 to the public repo https://github.com/syahmizainudin/video-shelf, where CI passes (lint, Python 3.10–3.14 with ffmpeg, the built page, the wheel smoke test). Not tagged.

- **What it contains:**
  - `Library`: scan, `scan_file`, `.nfo`, posters, thumbnails, subtitles, progress, favourites and Continue watching.
  - `names.py`, `probe.py` (codec strings), `nfo.py`.
  - `VideoAPI(user_of=, can=, visible=)`.
  - The `video-shelf` command (default port 8772).
  - The Svelte page.
  - CI: ffmpeg installed for the real-ffmpeg tests, the built `app.js` checked against its source, and a wheel smoke test.
- **Checks:**
  - 58 Python tests and 8 `node --test` cases for `playable.js`.
  - `tests/e2e/check.cjs` in branded Chrome over the generated clips. Every file the page lets play is played after a seek, and its sound is compared with the verdict:
    - Sound and picture: H.264 8- and 10-bit with AAC, FLAC or Opus in MKV and MP4, and VP9/Opus WebM.
    - Picture only, as predicted: AC3, E-AC3 and DTS.
    - Refused, as predicted: HEVC 10-bit.
  - `ui.cjs` in branded Chrome: subtitles, pictures, progress into Continue watching, the next-episode countdown (and leaving during it), both themes, phone width.
  - Thumbnails and subtitles run at most two ffmpegs at once, and each file is made once. A season page of new episodes asks for a dozen at the same time.
- **Where the build differs from the outline above:**
  - **The page decides what plays**, not the server. The server sends each episode's container and codec strings (from ffprobe), and `web/src/playable.js` asks the browser. The answer depends only on the browser, so the server doesn't need to know what each browser supports.
  - **AC3 (sound the browser can't play):** the player offers **Play without sound** with the reason, instead of refusing. Picture the browser can't decode is refused with the reason. Both are written in video-shelf's AGENTS.md.
  - **Embedded text subtitles** (SRT and ASS inside an MKV) are in phase 1, not phase 3. ffmpeg pulls them out once, they are kept in the data folder, and the prototype showed it was simple. Most of the user's anime files carry them.
  - **Guests:** a `None` user gets 200 with `saved: false` from the tool itself, so harbor needs no wrapper like `GuestSafeLibraryAPI`.
  - **Lists are not in `/api/state`**, because harbor polls it every second. The state has `video_can`, plus `video_roots` and `video_scan` for managers. Series and episodes come from `GET /api/video/series`, `show` and `episode`.
  - **Scans from the page run in a thread**, and their progress is shown in the Folders dialog.
- **Still open for phase 1:**
  - Try it on a few real files: their names, how long pulling the subtitles out of a 1 GB+ MKV takes, and an HEVC episode on the user's own computer (the page's verdicts have only run in Linux Chrome).
  - Then tag 0.1.0, when the user asks. The user has no video files on this computer yet, so the real-file trial waits.

### Phase 2: harbor's Video tab (harbor 0.4.0; built and released 2026-12-28)

- The module, settings, permissions and migration, audit, `file.kept` indexing, backup, doctor and state keys.
- Tests:
  - `test_video_tab.py`.
  - Permission cases in `test_permissions.py`, guest cases in `test_accounts.py`.
  - The event priority pinned in `test_modules.py`.
- README, `.env.example`, `AGENTS.md` and `docs/design.md` (its "five pages" become six).

**Built 2026-12-28** on harbor's `claude/harbor-planned-features-c0f7cd` branch. The video-shelf changes it needed are part of video-shelf 0.1.0.

- **What it contains:**
  - `harbor/modules/video.py`: the module, `AuditedVideoAPI`, `VideoGuestsAdmin` and the `file.kept` handler.
  - Migration 13 (`video_hidden`), the guest rules in `perms.py`, the tab (`harbor/ui/video.html`), the Admin page's Video guests section, and `doctor`'s ffprobe/ffmpeg check.
  - Docs: README, `.env.example`, `AGENTS.md` ("The Video tab"), `docs/design.md`, `docs/modules.md`, CHANGELOG.
- **Checks:**
  - 251 Python tests, including `test_video_tab.py` and `GuestSetTests`.
  - A throwaway harbor in Chrome, with accounts and Video on, over the generated clips:
    - The admin adds a folder, the tab shows, and an episode plays, seeks and goes fullscreen through the frame; progress lands in Continue watching.
    - A guest watches with no favourite or watched buttons and is told their place isn't kept.
    - Unticking the folder in Admin → Video guests hides it from the guest only.
- **Where the build differs from the outline above:**
  - **Grants by role name** (`Module.grants`, Member and Reader), not a migration over roles with `library.read`.
  - **Guests may `POST progress`**: video-shelf answers it, unsaved. The tool tells the page with `video_can.guest`, and the page hides favourites and watched marks.
  - **Settings now:** only `HARBOR_VIDEO`, `_DB`, `_SCAN`, `_FFMPEG`, plus a new `_FFPROBE`. `_STREAMS`, `_GUEST_STREAMS`, `_CACHE`, `_LOOKUP` and `_TMDB_KEY` come with the phases that use them.
  - **No folder list in the polled state.** video-shelf's `state()` runs no queries; managers get folders from `GET roots`. `Library.root_ids()` gives harbor's guest rule the folder ids without counts.
  - **Video guests needs `video.watch` as well as `roles.manage`** (no-escalation), and shows server paths only with `video.manage`.
  - **`file.kept` indexing runs in its own thread**, so ffprobe or a running scan never holds up a download worker.
  - **video-shelf changes made for this phase:** sign-in on a 401 inside the frame; `close()` stops a running scan; a single-file scan doesn't reset the scan progress.

### Phase 3: remux and audio transcode (`video-shelf` 0.2.0; built and released 2026-12-28)

**Built** in video-shelf 0.2.0, and in harbor 0.4.0.

- **One finished MP4 instead of HLS** (the user chose this on 2026-12-28). The outline below already let the job finish before playing, and then HLS adds only hls.js (610 KB), playlists and segments. An MP4 plays with Range like any other file.
- **Measured here** on a generated 24-minute 1080p episode (H.264/AC3 5.1, 1.1 GB): 1 min 45 s to convert the sound (14×), 22 s to repackage. Real files aren't measured yet.
- **So the first episode waits and the next one doesn't:** it is converted while you watch, and gives way when somebody waits for another.
- **Where it is:** `videoshelf/convert.py` (`Converter`: jobs, limits, cache), `POST convert` and `GET converted`, `playable()`'s `convert` answer, and the player's waiting screen with **Play without sound now**.
- **Settings:** `HARBOR_VIDEO_STREAMS`, `HARBOR_VIDEO_GUEST_STREAMS` and `HARBOR_VIDEO_CACHE` (whole GB, 20), all "now" on the Settings tab. The cache folder isn't a setting. Copies are kept across restarts, because making one again costs minutes.
- **A job stops after 150 seconds** without a request, not 60: browsers slow a hidden tab's timers to one a minute.
- **Checked in Linux Chrome 149** with generated clips: AC3, E-AC3 and DTS play with sound after converting, an MPEG-TS file plays after repackaging, a copy removed while watching is made again and carries on, and a signed-out visitor gets the same in harbor's tab.
- **Still open:**
  - HEVC with AC3 on the user's Windows Chrome. The copy is tagged `hvc1`, but this machine can't play HEVC.
  - Choosing another sound track: only the first one plays or is converted.

**The outline it was built from:**

- HLS by ffmpeg into the cache: `-c:v copy`, with `-c:a copy` or `aac` depending on what the browser said it plays. Mostly for audio Chrome can't decode (AC3, E-AC3, DTS, TrueHD), and for browsers that can't open MKV.
- The whole playlist is written up front (phase 0: a growing playlist limits seeking). For remux and audio conversion (23–150× real time), the simplest form is to let the job finish first and serve a complete `VOD` playlist. Phase 4's live conversion, if chosen, starts ffmpeg at the segment asked for.
- Segments are served by `get`. hls.js is bundled into the page.
- At most `HARBOR_VIDEO_STREAMS` ffmpeg jobs at once. A job stops when nobody has asked for a segment for 60 seconds.
- Embedded text subtitles are pulled out.

### Phase 4: full transcode (decided after phase 0, Q4; built, video-shelf 0.6.0)

- Needed for PGS subtitles, and for HEVC on devices without hardware decoding. The user's Windows Chrome plays HEVC 10-bit and 10-bit H.264 directly (phase 0), so this phase can wait until a device needs it.
- If it goes ahead: **make a web copy ahead of time**. A background job, one at a time, writes an H.264/AAC MP4 into the tool's data folder (never next to the original), with PGS burned in when asked, and that copy then direct-plays.
- Not chosen: transcoding live while you watch on this CPU, which stutters and blocks other streams.
- Revisit the Go sidecar here, if measurements call for it.
- **Built:** a copy starts when somebody signed in clicks **Convert it**, and goes on when they leave. H.264 High, 8-bit, `veryfast`, CRF 22 with a bit rate cap, up to `HARBOR_VIDEO_PICTURE` (720), at low priority; HDR is tone mapped. PGS isn't burned in: phase 3's subtitles are drawn over the copy. No Go sidecar.
- **Measured** on 4 cores without a usable graphics card, with a generated, grainy 1080p HEVC 10-bit clip, per 24 minutes: 480p 5 min and 171 MB, 720p 6 min and 428 MB, 1080p 11 min and 1.4 GB. Phase 0's test pattern was slower (720p about 10 min), and a real episode hasn't been measured. A generated 4K HEVC clip to 720p ran at 0.8 to 1.2 times real time, and with HDR at 0.3 to 0.8 (the computer was busy, so only roughly): hours for a film.
- **Convert season** (video-shelf 0.7.0): queues every episode of a season this device can't decode, one after another, unwatched. The queue is in memory, so a restart empties it; finished copies stay.
- **Not built:** a copy that gives way to another starts over.
- **Not checked:** a real phone or TV, and real HDR footage.

**PGS no longer needs this phase** (released 2026-12-29 in video-shelf 0.5.0 and harbor 0.7.0). The page draws the pictures over the video, as it does styled subtitles, so nothing is burned in and tracks can be switched while watching. What's left of phase 4 is HEVC on devices that can't decode it.

- ffmpeg copies the track out once (`subs?picture=1`); at most 1 GB of them is kept.
- video-shelf has its own small reader. The `libpgs` package was tried first and left out: subtitles that fade in never showed, and neither did the first one when playback started inside it.
- Checked in Linux Chrome with generated clips: place, size, times, seeking while paused, fades, cropping, full screen, a converted copy, and a video cut wider than its subtitles.
- Also compared with ffmpeg's own drawing on one subtitle file made by other software: the same to within 2 of 255 per colour.
- **On a real Blu-ray file** they look right to the user (2026-12-29; browser and first-time wait not noted).
- **Still open:** how long a big file takes the first time, other browsers. VobSub (DVD) still can't be shown.

### Phase 5: online lookup and styled subtitles

- The opt-in lookup (AniList, TMDB), matching, and the manager's match picker.
- Styled ASS through JASSUB, with the MKV's attached fonts.

**Styled subtitles built 2026-12-28**, in video-shelf 0.3.0, and in harbor 0.5.0 (guest rule, pin and docs).

- **Licences, not just MIT as planned:** JASSUB's WebAssembly includes FriBidi (LGPL-2.1-or-later) and others. The user chose on 2026-12-28 to ship it with the notices and source links (`videoshelf/ass/THIRD_PARTY.txt`). Its `rvfc-polyfill` dependency is GPL-3.0 and is left out, and so is its Google Fonts lookup.
- **Size:** about 2.3 MB in the package, loaded only when a styled track is chosen; `app.js` grew from 78 to 94 KB.
- **Fonts** are taken out of the MKV once, by number, checked and stored by content hash.
- **Full screen** needs the player's own button while a styled track is on: the browser's shows the video element without the drawing.
- **Checked in Linux Chrome 149** with generated clips, by looking for the subtitle's own pixels: attached font, missing font, an `.ass` file next to the video, seeking while paused, full screen, the plain-text fallback, and in harbor's tab for an admin and a signed-out visitor.
- Also checked over a converted copy (AC3 sound) and over the file played without sound.
- **On a real episode** they look right to the user (2026-12-28; browser not noted).
- **Still open:** Firefox and Safari, and Windows Chrome if that wasn't the browser used.

**The lookup built 2026-12-28**, released in video-shelf 0.4.0 (2026-12-28) and harbor 0.6.0 (2026-12-29). Tests use a stand-in server written from the services' documentation (`tests/standin.py` there). AniList was then tried by hand with 17 requests for well-known titles; TMDB was tried by the user.

- **Where it differs from "Looking series up online" above:**
  - **A series is never renamed.** The online title shows only as the original title and to managers.
  - **No backdrop:** the page has no place for one.
  - **AniList gives no episode titles or plots:** it has none with numbers, and one entry per season.
  - **Nothing is kept longer than 180 days** without a refresh: TMDB's terms allow six months. A manager's pick is remembered.
  - **TMDB's logo and notice** are on the page wherever its details show; the plan's one line wasn't enough for its terms.
  - The token must be TMDB's API Read Access Token; the shorter API key is refused with a message.
- **`both`:** files that look like anime (`[Group]` names, Japanese as the first sound track) are searched for on AniList first, the rest on TMDB first. If nothing there is close, the other one is asked too, so some titles go to both. A near miss stops and waits for a manager.
- **TMDB** was tried by the user with their own token (its terms restrict use with AI), 2026-12-28: it works.
- **AniList stays** (the user, 2026-12-28), knowing its rule against "competing, non-complementary" list or tracker services: video-shelf plays your own files, and its watched marks are for those.
- **What the try with AniList showed:** the answers, the picture host (`s4.anilist.co`) and the text clean-up were as built. Two matching mistakes, fixed: a remake's name has its year in it (`Fruits Basket (2019)`), which made the 2001 series look like the only match; and an alternative name can belong to another series (`Demon Slayer` on Onigiri), so it's now only a suggestion.

### Later

- Watching together.
- Remote play needs nothing new: it comes with harbor's `check_reach` HTTPS setup, because everything is on harbor's port.

## Decisions (2026-12-24)

The user answered each question by picking an option.

1. **Q1, what it is for:** your own video files on disk, streamed in the browser. Not a catalog of outside services.
2. **Q2, stack:**
   - Python for the server and glue, on harbor's port.
   - ffmpeg for all media work.
   - Svelte with a bundled hls.js for the page. (Changed by the user on 2026-12-28: converted files are finished MP4 copies, so no hls.js.)
   - SQLite.
   - Not chosen: a Go server, or Jellyfin.
3. **Q3, module:** a new public tool `video-shelf`, with a built-in harbor module `video`.
4. **Q4, full transcoding:** phases 1–3 first, and phase 4 decided after phase 0 measures this machine. If it goes ahead, web copies are made ahead of time.
5. **Q5, metadata:** local first, plus an **opt-in online lookup** (AniList, and TMDB with a key), off by default. Written up in "Looking series up online".
6. **Q6, who watches:**
   - `video.watch` for roles with `library.read`.
   - **Guests can browse and watch too.** Their progress is not saved, each folder has a guest switch, and a separate cap limits the ffmpeg jobs they may start.
7. **Q7, the user's files:** a mix of MKV H.264, MKV HEVC and 10-bit, and MP4 H.264/AAC, with ASS and PGS subtitles. So phase 4 and styled ASS matter. Naming style not yet known: the scanner handles `S01E02` and anime absolute numbering both.
8. **Q8, ffmpeg:** may be installed on this machine for the prototype.
