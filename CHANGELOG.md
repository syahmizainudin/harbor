# Changelog

Each release has a `## <version>` section. The release pipeline publishes that section as the GitHub release notes, and refuses to release a version without one.

## 0.18.0

Pins dl-queue 0.9.0 (was 0.8.0). cbz-webp 0.5.3, cbz-shelf 0.8.0, rpgm-shelf 0.8.0 and video-shelf 0.9.0 stay. Install the pinned packages before you restart: harbor 0.18.0 doesn't start with dl-queue 0.8.0.

- **Space to keep free** (`HARBOR_MIN_FREE`, such as `5G`; also on the Settings tab; off by default): downloads wait while their drive has less than that, say "Waiting for space", and start by themselves when there is room. One whose size doesn't fit goes back to waiting before anything is written, and keeps what it already had. `HARBOR_MIN_FREE_ALSO` names other drives that need the room too: under WSL, the Windows drive the Linux disk is stored on. People with `settings.manage` see a short drive under Needs you on Home; one with less free than the limit is red in Admin → Status.
- A download that fails because the disk is full says so in plain words.

## 0.17.0

Pins dl-queue 0.8.0 (was 0.7.2). cbz-webp 0.5.3, cbz-shelf 0.8.0, rpgm-shelf 0.8.0 and video-shelf 0.9.0 stay. Install the pinned packages before you restart: harbor 0.17.0 doesn't start with dl-queue 0.7.2.

- **Downloads carry on after a restart**, even when harbor was killed or the computer was switched off. harbor notes a safe point every 64 MB (every minute on a slow download) and asks the server only for the rest. A file that changed on the server, or a server that can't continue a download, starts over as before, and the row says so. Partial files now stay in the folder, as `.part`, while their download is in the queue. With `HARBOR_RESTORE=false` nothing is kept. Tested with a killed harbor, not yet with a real power cut, a network drive or the real Real-Debrid service.
- A download that isn't restored because its API key is missing no longer leaves its `.part` behind.

## 0.16.0

Pins stay as they were: cbz-webp 0.5.3, dl-queue 0.7.2, cbz-shelf 0.8.0, rpgm-shelf 0.8.0 and video-shelf 0.9.0.

- **Search** (Ctrl+K, `/`, or **Search** in the sidebar): one box over the Library, Video and Games tabs and harbor's own pages. It shows only what you may already see, signed out too. On a phone it is on Home and under **More**. `g` and then a letter jumps to a tab: `h` Home, `l` Library, `v` Video, `p` Games, `d` Downloads, `c` Convert, `a` Admin.
- **Install harbor as an app** on Android, or from Chrome on a computer: its own icon and window, without the address bar. It still needs harbor running and reachable: nothing works offline. Not yet tried on a real phone.
- **Admin → Status** (`settings.manage`): what `harbor doctor` checks, free space on each drive harbor uses, when the newest backup was made, and the versions running, with a note when `.env` or an installed version changed since harbor started. It is read when you open it, and changes nothing.
- **A new logo:** a rounded h whose arch shelters a yellow dot, flat and in the design's own colours, clear at the size of a browser tab. It is also on the sign-in page, the installed app and the Chrome extension (0.3.7: reload it from `chrome://extensions`).
- With `HARBOR_HOST=::1`, start-up no longer says harbor is reachable from other devices: it listens on this computer only.

## 0.15.0

Pins cbz-shelf 0.8.0 and rpgm-shelf 0.8.0 (both were 0.7.2), and video-shelf 0.9.0 (was 0.8.1). cbz-webp 0.5.3 and dl-queue 0.7.2 stay.

- **Library, Video and Games have the same header** (the last step of `docs/plan-redesign.md`): the title and how much there is, **Folders** on the right, then search, sort, **★ Favourites** and the page's own filters, in the same place and size.
- **Library** is as wide as the other tabs, so a wide window shows about one cover fewer in each row. Its library tabs are under the filters, and show only with two or more libraries.
- **Video** has its search and filters above Continue watching, which steps aside while you search.

## 0.14.0

Pins cbz-webp 0.5.3 (was 0.5.2), dl-queue 0.7.2 (was 0.7.1), cbz-shelf 0.7.2 and rpgm-shelf 0.7.2 (both were 0.7.1), and video-shelf 0.8.1 (was 0.8.0). Only their pages' colours changed.

- **The page has a new layout** (`docs/plan-redesign.md`, steps 1 to 6 of 7). The sidebar's tabs are in groups: Home, Library, Video and Games first, then Downloads and Convert, then Admin. **Add links** above them opens the Downloads tab ready to paste, and each of harbor's own tabs starts with its name and what it does.
- **On a phone**, a bar at the bottom replaces the one along the top, which hid most tabs off-screen. It has the first four tabs you can use, and **More** holds the rest and your account. Signed out, **Sign in** is in the bar. Tried in Chrome on Linux at phone sizes, not on a phone.
- **Downloads** (the Download tab, renamed) has one box for links and magnets. A sentence under it says what will happen to them, and **Change** opens the folder, preset, key, lane and Then. With Real-Debrid, magnets go to your account there; tick **Fetch links with Real-Debrid** for file-host links. Links that couldn't be added stay in the box. The Chrome extension says the tab's new name; reload it from `chrome://extensions`.
- **The queues** on Downloads and Convert, and their History, show every job the same way: a signal flag with the state in words, the stages (Real-Debrid, Download, Convert), the progress and one button. What failed or waits for you comes first, with filters for Needs you, Running, Waiting and Finished. Click a name for the full path, address and settings. What Real-Debrid is fetching is in the same list. **Clear finished** and **Cancel all** are under **More**.
- A download whose conversion failed now says so, and its **Retry** converts it again without downloading it.
- **A strip along the bottom of every tab** shows what is running, what waits and how many jobs need you, and opens a list of them with their buttons. It's hidden while a book is open and when nothing is going on.
- **Home starts with Needs you:** failed jobs, and magnets waiting for you to choose files. Click a job's name to open it in its queue.
- **New colours** in every page: harbor, Library, Video, Games, the sign-in page and the Chrome extension (0.3.6). The sidebar and the phone's bar are navy with a yellow **Add links**, and the dark theme is in the same blues. Text has a contrast of at least 4.5:1 in both, hint text inside fields included. Third-party tabs keep their own colours.
- Fixed: the Name field in the sign-in dialog had no style.
- **Admin** has its sections in a list at the side, or a menu on a phone. Settings has tick boxes in place of true/false menus and one **Save changes** for everything you changed. A value harbor doesn't accept stays in its field with the reason, and the rest is saved.
- Fixed: on a phone, the tick boxes under Roles, Library access and Video guests didn't say which role they were for, and roles couldn't be renamed or removed.
- Fixed: a long path in the audit log made the Admin page wider than a small window.
- Fixed: the Convert form and the queues were wider than a very narrow phone's screen.

## 0.13.0

Pins cbz-webp 0.5.2 (was 0.5.1), dl-queue 0.7.1 (was 0.7.0), video-shelf 0.8.0 (was 0.7.0), and cbz-shelf 0.7.1 and rpgm-shelf 0.7.1 (both were 0.7.0; only their cbz-webp pin changed).

- **Watch a video while Real-Debrid sends it** (off by default, `HARBOR_VIDEO_REMOTE`, a number of GB; also on the Settings tab): **Watch** on the Download tab plays a file in the Video tab as it arrives, jumping ahead included. Files are kept in a cache of that size, not in your folders, and a restart empties it. Subtitles inside the file, and converting, wait until all of it is here. Only the account that started a video can see it. Tried in Chrome on Linux against a stand-in, not yet with a real Real-Debrid account.

## 0.12.0

Pins cbz-webp 0.5.1, dl-queue 0.7.0, cbz-shelf 0.7.0, rpgm-shelf 0.7.0 (all unchanged) and video-shelf 0.7.0 (was 0.6.0).

- **Video: Convert season** on the series page converts every episode this device can't play, one after another, and goes on when you leave. Signed-out visitors don't get it. Tried in Chrome on Linux with short clips only, not on a phone or TV. Needs video-shelf 0.7.0.
- Fixed: a signed-out visitor opening a video could push out a picture conversion that was only being made ahead of time.

## 0.11.0

Pins cbz-webp 0.5.1, dl-queue 0.7.0, cbz-shelf 0.7.0, rpgm-shelf 0.7.0 (was 0.6.0) and video-shelf 0.6.0 (was 0.5.0).

- **Play games from other devices** (`HARBOR_GAMES_URL`): give the games port its own HTTPS address, such as `tailscale serve --https=8443`, and Play works from your phone or another computer. Harbor refuses to start if that is its own address. Needs rpgm-shelf 0.7.0. Not yet tried on a real tailnet.
- **Video: the picture can be converted** for a device that can't play it, such as HEVC on many phones and TVs. **Convert it** in the player makes an H.264 copy, up to `HARBOR_VIDEO_PICTURE` tall (720; also on the Settings tab). It takes minutes for a 1080p episode and can take hours for a film in 4K, one at a time and at low priority, and carries on when you leave the page. Signed-out visitors can play a finished copy but not start one. Tried in Chrome on Linux only, not on a phone or TV. Needs video-shelf 0.6.0.

## 0.10.0

Pins cbz-webp 0.5.1, dl-queue 0.7.0, cbz-shelf 0.7.0, rpgm-shelf 0.6.0 and video-shelf 0.5.0 (all unchanged).

- **Sign in through Tailscale** (off by default, `HARBOR_TAILSCALE_SIGNIN=true`): with `tailscale serve`, people on your tailnet are signed in by their Tailscale login, once an admin links it to an account under **Admin → Users**. Passwords still work. Harbor refuses to start with it unless it listens on this computer only. Not yet tried on a real tailnet.

## 0.9.0

Pins dl-queue 0.7.0 (new), and cbz-webp 0.5.1, cbz-shelf 0.7.0, rpgm-shelf 0.6.0 and video-shelf 0.5.0 (unchanged).

- **Fetch through Real-Debrid** (off by default, `HARBOR_DEBRID=true`): on the Download tab, paste magnet or file-host links. Your own Real-Debrid account fetches them, you choose which files of a magnet you want, and they download like anything else: folder, lane, speed limit, "Then", history. Needs accounts and the new permission `debrid.use`, which only Admin has at first. Your key is kept encrypted with your other site keys; harbor never shows it or the real file addresses. Nothing is removed from your Real-Debrid account. Uses dl-queue 0.7.0.

## 0.8.1

Pins cbz-shelf 0.7.0 and rpgm-shelf 0.6.0 (new), and cbz-webp 0.5.1, dl-queue 0.6.2 and video-shelf 0.5.0 (unchanged).

- **Home opens the book or the game itself:** a book under Continue opens in the reader on the page you left, and a game opens its details with Play. Closing the book shows its series. Uses cbz-shelf 0.7.0 and rpgm-shelf 0.6.0.

## 0.8.0

Pins cbz-webp 0.5.1, dl-queue 0.6.2, cbz-shelf 0.6.0, rpgm-shelf 0.5.0 and video-shelf 0.5.0 (all unchanged).

- **A Home tab**, first in the sidebar: what you were reading, watching and playing, what's running now, what was added lately, and your recently finished jobs with failures first. A part with nothing to show isn't there. Signed-out visitors see only what was added, from what they may already open.
- **A new visit opens on Home.** Reloading keeps the tab you're on. Before, harbor reopened the last tab used.
- A third-party module can't be named `home`.

## 0.7.0

Pins video-shelf 0.5.0. cbz-webp 0.5.1, dl-queue 0.6.2, cbz-shelf 0.6.0 and rpgm-shelf 0.5.0 are unchanged.

- **Video: picture subtitles (PGS, from Blu-rays) can be shown**, for signed-out visitors too. The browser draws them over the video, so nothing is converted. The first time a track is chosen, ffmpeg reads the whole file to copy it out, which takes a while for a big file.

## 0.6.0

Pins video-shelf 0.4.0. cbz-webp 0.5.1, dl-queue 0.6.2, cbz-shelf 0.6.0 and rpgm-shelf 0.5.0 are unchanged.

- **Video: series details looked up online**, off by default. `HARBOR_VIDEO_LOOKUP` (`anilist`, `tmdb` or `both`; also on the Settings tab, from the next start) fills in plots, genres, years, posters and, from TMDB, episode titles, below what your own files say. Harbor sends the series' titles to them and nothing else. TMDB needs your own API Read Access Token in `HARBOR_VIDEO_TMDB_KEY`, which stays in `.env`.
- Someone with `video.manage` picks the match when it isn't clear, or turns the lookup off for a series. Both are in the audit log (`video match set`, `video match cleared`).
- `harbor doctor` says whether the lookup is on and whether the token is set, never the token.

## 0.5.0

Pins video-shelf 0.3.0. cbz-webp 0.5.1, dl-queue 0.6.2, cbz-shelf 0.6.0 and rpgm-shelf 0.5.0 are unchanged.

- **Video: ASS subtitles keep their styles** (fonts attached to the video, colours, positions, effects), for signed-out visitors too. While a styled track is on, the player has its own **Full screen** button, because the browser's would leave the subtitles behind.

## 0.4.0

Pins video-shelf 0.2.0 (new). cbz-webp 0.5.1, dl-queue 0.6.2, cbz-shelf 0.6.0 and rpgm-shelf 0.5.0 are unchanged.

- **The Video tab** (`HARBOR_VIDEO=true`, off by default): your own series played in the browser with [video-shelf](https://github.com/syahmizainudin/video-shelf), with progress, watched marks and favourites per account. It needs ffmpeg; with Video on, harbor won't start without ffprobe, and `harbor doctor` checks both. A download that lands in a video folder is added at once.
- **Permissions:** `video.watch` (Member and Reader get it the first time Video is turned on) and `video.manage` (folders and scans). Adding and removing a folder is in the audit log.
- **Sound the browser can't play** (AC3, E-AC3, DTS) **is converted**, and so are files it can't open: ffmpeg makes an MP4 copy with the picture untouched, the next episode while you watch. Copies are cached up to `HARBOR_VIDEO_CACHE` GB (20). `HARBOR_VIDEO_STREAMS` (1) limits conversions at once and `HARBOR_VIDEO_GUEST_STREAMS` (1) those for signed-out visitors; all three are on the Settings tab.
- **Signed-out visitors can watch** too, without their place being kept. **Admin → Video guests** hides a folder from them (audited as `video guests changed`).
- Settings: `HARBOR_VIDEO_DB`, `HARBOR_VIDEO_SCAN` (also on the Settings tab), `HARBOR_VIDEO_FFMPEG`, `HARBOR_VIDEO_FFPROBE`. `harbor backup` copies `video.db`.
- **Fixed:** since 0.3.4 the sidebar and the open tab stopped about a third short of the bottom of the window, leaving an empty strip (the dialogs' mount point took a row of the page's layout).

## 0.3.4

Pins cbz-webp 0.5.1, dl-queue 0.6.2, cbz-shelf 0.6.0 and rpgm-shelf 0.5.0 (all unchanged).

- **The Admin tab is Svelte** (`web/src/Admin.svelte`): users, roles, library access, audit log, lanes, settings and series, looking and working as before. A change the server refuses (such as taking away the only admin) now puts the box or choice back at once.
- **The rest of the page is Svelte too**: the sidebar's account button, History, the folder picker, the Account and sign-in dialogs, tab switching and polling. All of the page's code is now built from `web/`; `harbor/ui/` keeps only the static HTML and CSS.
- **Fixed:** the Settings tab showed the Watch folders heading twice; each group's rows now come together.

## 0.3.3

Pins cbz-webp 0.5.1, dl-queue 0.6.2, cbz-shelf 0.6.0 and rpgm-shelf 0.5.0 (all unchanged).

- **The page gets a Node build step** (`web/`, Svelte 5 and Vite; plan in `docs/plan-frontend.md`). `npm run build` writes `harbor/ui/app.js`, which is committed and inlined into the page before the hand-written script, so running or installing harbor still never needs Node. Tabs move to it one at a time. CI checks that the committed file matches the source.
- **The Convert tab is the first Svelte part** (`web/src/Convert.svelte`): the form, the totals and the queue. It looks and works as before; the queue table now updates only the rows that changed. The Download tab's "Then: Convert" still uses its quality, effort and delete settings.
- **The Download tab is Svelte too** (`web/src/Download.svelte`): the form, presets, lanes and the queue, looking and working as before. Its "Then: Convert" note now follows the Convert tab's settings as you change them.
- **Fixed:** on the Download tab, the "Then" choice no longer runs over its note on a wide window, and on a phone the games folder gets its own line instead of being squeezed to nothing.

## 0.3.2

Pins cbz-webp 0.5.1, dl-queue 0.6.2, cbz-shelf 0.6.0 and rpgm-shelf 0.5.0 (all unchanged).

- **Local game saves** can be turned on or off on the Admin page's Settings tab (Games group, `settings.manage`). It applies at the next restart, so no game that's open keeps saving in the old format.

## 0.3.1

Pins cbz-webp 0.5.1, dl-queue 0.6.2, cbz-shelf 0.6.0 (unchanged) and rpgm-shelf 0.5.0 (local saves).

- **Local game saves** (`HARBOR_GAMES_LOCAL_SAVES=true`, rpgm-shelf 0.5.0): the Games tab keeps saves in each game's own `save/` folder, in the engine's format, so browser and desktop play share them. Every account shares one set per game. Off by default; saves in `games.db` are kept.
- Sign-in is now a chain of providers (`HarborSignIn(providers=)`), with today's sign-in as the `local` provider. Nothing changes for users; it prepares Tailscale sign-in ([plan](docs/plan-signin.md)).

## 0.3.0

Pins cbz-webp 0.5.1, dl-queue 0.6.2, cbz-shelf 0.6.0 and rpgm-shelf 0.4.0 (all unchanged).

- **Harbor is now a core with modules**: Convert, Download, Library and Games ([plan](docs/plan-modules.md)). Nothing changes when all four are on. Inside, the hand-offs between them (a download converted, unpacked into Games or added to the library) are events, and each module declares its settings, permissions, Admin page parts and start-up and shutdown steps.
- **Each module can be turned off**: `HARBOR_CONVERT`, `HARBOR_DOWNLOAD` and `HARBOR_LIBRARY`, like `HARBOR_GAMES`. Its tab is hidden, and its saved jobs, database and role permissions are kept for when it's back on. Harbor won't start with every module off.
- The Chrome extension (0.3.4) asks for conversion only while Convert is on, and says so when downloads are off.
- **Modules from other packages**, named in `HARBOR_MODULES_EXTRA` (and only those), with a version check and rules on what they may use: a tab framing their own page, APIs and pages under their name, their own permissions and `HARBOR_<NAME>_*` settings. Harbor prints each one at start-up and `harbor doctor` lists it. They run with full access; see [docs/modules.md](docs/modules.md).
- Accounts database migration 12 (`module_seen`): a new module's default role permissions are given once, the first time it loads.

## 0.2.13

Pins rpgm-shelf 0.4.0 (cbz-webp 0.5.1, dl-queue 0.6.2 and cbz-shelf 0.6.0 unchanged).

- **Games: unpack a game zip** into one of the game folders, from the Games tab's Folders dialog ([rpgm-shelf](https://github.com/syahmizainudin/rpgm-shelf) 0.4.0, `games.manage`). The game goes into a new folder named after the zip, never over anything already there, and the zip is kept.
- Unpacks are recorded in the audit log (`games unpacked`, with the new folder and the zip).
- **Download → Games:** the Download tab's convert box is now a **Then** choice: *Convert*, *Add to Games* (with `games.manage`: the downloaded game `.zip` is unpacked into the chosen games folder, never converted, and kept) or *Keep the file*. Presets save it, and the Chrome extension (0.3.3) sends it with a preset. A download that isn't a game says so on its row and keeps the file.

## 0.2.12

Pins rpgm-shelf 0.3.0 (cbz-webp 0.5.1, dl-queue 0.6.2 and cbz-shelf 0.6.0 unchanged).

- **Games: favourites, last played, time played and tags** ([rpgm-shelf](https://github.com/syahmizainudin/rpgm-shelf) 0.3.0). Favourites and play time are kept per account; tags are shared and set by users with `games.manage`.
- Tag changes are recorded in the audit log (`games tags changed`, with the game's title and its new tags).

## 0.2.11

Pins cbz-webp 0.5.1, dl-queue 0.6.2, cbz-shelf 0.6.0 and rpgm-shelf 0.2.0.

- **RPG Maker MZ games play** in the Games tab ([rpgm-shelf](https://github.com/syahmizainudin/rpgm-shelf) 0.2.0), with saves kept per account like MV's.

## 0.2.10

Pins cbz-webp 0.5.1, dl-queue 0.6.2, cbz-shelf 0.6.0 and rpgm-shelf 0.1.1 (unchanged).

- **The page is split by tab** (no change in the browser): `harbor/ui.html` is now `harbor/ui/shell.html` plus one file per tab (Convert, Download, Library, Games, Admin), joined into the same single page by `harbor/page.py` when harbor starts. The first step toward a front-end build and harbor as a core with modules.
- **Tests** no longer read the real `games.db` or need games port 8768 free.

## 0.2.9

Pins cbz-webp 0.5.1, dl-queue 0.6.2, cbz-shelf 0.6.0 and rpgm-shelf 0.1.1 (new).

- **Games tab** ([rpgm-shelf](https://github.com/syahmizainudin/rpgm-shelf) 0.1.1): RPG Maker MV games in the browser, saves kept per account. Games run on their own port on 127.0.0.1 (`HARBOR_GAMES_PORT`, default 8768), never on harbor's. New permissions `games.play` (given to Member by migration 11) and `games.manage`; game folder changes are in the audit log. Settings `HARBOR_GAMES`, `HARBOR_GAMES_PORT`, `HARBOR_GAMES_DB`, `HARBOR_GAMES_SCAN`. `harbor doctor` and `harbor backup` cover `games.db`.
- **Sign-in:** when a request carries several `harbor_session` cookies (another page on the same host can set one), harbor tries each, so a planted cookie can't hide your session.

## 0.2.8

Pins cbz-webp 0.5.1, dl-queue 0.6.2 and cbz-shelf 0.6.0, and adds cryptography.

- **Saved site keys:** **Your account → Sites** saves your API keys and tokens per site (host or `*.` subdomains, optional path; Bearer, header or query parameter). **API key sent as: Saved site key (automatic)** on the Download tab, in presets and the Chrome extension picks the matching key for each download, https only, else the `.env` key. Keys are encrypted at rest (the new `cryptography` dependency; the encryption key is `secret.key` next to the accounts database), never shown again, used only for your own downloads, and picked at each try, so these downloads survive a restart. Migration 10. Audit lines for saving and removing a key. `harbor backup --with-secrets` copies `secret.key`; `harbor doctor` checks its mode.
- **Chrome extension 0.3.2:** sends with the automatic key mode. Reload it from `chrome://extensions`.

## 0.2.7

Pins cbz-webp 0.5.1, dl-queue 0.6.1 and cbz-shelf 0.6.0 (unchanged).

- **Settings on the Admin page:** a **Settings** tab (new `settings.manage` permission; Admin has it) changes about twenty server settings without editing `.env`: Convert and Download defaults, retries, speed limit, hours, taking turns between sites, sign-in, history and audit days apply at once; conversions and downloads at once, image threads, watch folders and the start-up scan are saved and used after a restart, and the page says so. A setting given in `.env`, the environment or a flag is locked and shows where it's set. Start-up, security, path and secret settings stay in `.env` only, and `HARBOR_WATCH_DELETE_ORIGINAL` is shown but not changeable. Every change is in the audit log; values live in the accounts database (migration 9), and harbor prints which ones it used at start-up.

## 0.2.6

Pins cbz-webp 0.5.1, dl-queue 0.6.1 and cbz-shelf 0.6.0.

- **Download lanes for some roles:** on the Admin page, **Who can use it** keeps a lane to the roles you tick (Admin always can). Others don't see it in the Lane menu, and adding to it is refused. Migration 8; a removed role leaves the lists. The audit line names who can use it.
- **Pause one lane:** a **Pause** / **Resume** button on each lane's chip on the Download tab and its row on the Admin page (`download.lanes`). Its queued downloads wait; running ones finish.
- **Taking turns between sites:** `HARBOR_DOWNLOAD_FAIR=true` starts the next download from the site with the fewest running in its lane (dl-queue `fair`). Off by default. The Download tab shows "taking turns between sites" when it's on, and `/api/state` gains `download_fair`.

## 0.2.5

Pins cbz-webp 0.5.1, dl-queue 0.6.0 and cbz-shelf 0.6.0 (unchanged).

- **Sign in in a dialog:** the **Sign in** button opens a sign-in dialog over the page instead of a separate, empty page. `/login` (the server's redirect, and the Library tab when a session ends) forwards to it and still returns you to where you came from. When your session ends while the page is open, the dialog opens with a note instead of the page jumping away.
- **Signing out** takes you to the home page as a guest instead of the sign-in page.
- **Account dialog sub-tabs:** Password, Defaults, Sessions and Tokens, like the Admin tab. The last one you opened is remembered.

## 0.2.4

Pins cbz-webp 0.5.1, dl-queue 0.6.0 and cbz-shelf 0.6.0.

- **Download lanes:** named lanes, each with its own downloads at once, speed limit and hours (dl-queue 0.6.0 `Lane`). Managed live on the Admin page's new **Download lanes** tab with the new `download.lanes` permission, stored in the accounts database (migration 7) and recorded in the audit log. The Download tab gets a **Lane** menu and per-lane chips, rows show their lane, presets can remember a lane, and saved jobs keep it across restarts. Without accounts there are no lanes. `/api/state` gains `download_lanes`.
- **Chrome extension 0.3.1:** sends a preset's lane. Reload the extension from `chrome://extensions`.
- The planned-features list moved to a Claude Doc; `docs/planned-features.md` links to it.

## 0.2.3

Pins cbz-webp 0.5.1, dl-queue 0.5.1 and cbz-shelf 0.6.0.

- **Download presets:** on the Download tab, **Save as preset…** keeps the folder, API key mode and name, and convert settings (convert, quality, effort, delete) under a name; the **Preset** menu fills them in. Picking one doesn't change your defaults. Never stores the API key. Per account (up to 20), saved with `POST /api/account/prefs` (`download_presets`) and shown in `/api/state` as `harbor.download_presets`; without accounts, the browser keeps them.
- **Chrome extension 0.3.0:** a **Preset** menu in the popup; the chosen preset's folder and convert settings are used for sends from the popup and the right-click menu. Reload the extension from `chrome://extensions`.
- **Compilation folders** in the Library tab (cbz-shelf 0.6.0): a folder of unrelated books no longer has to be one series. On its series page, **Folder is a compilation** (library managers) groups its books by the series name in each file name; **Folder is one series** undoes it. The change is recorded in the audit log ("library folder grouping changed").

## 0.2.2

Pins cbz-webp 0.5.1, dl-queue 0.5.1 and cbz-shelf 0.5.3 (unchanged).

- **Admin tab sub-tabs:** Users, Roles and permissions, Library access, Audit log and Series each get their own sub-tab instead of one long page. Only the sections you may use are offered, the last one you opened is remembered, and the audit log and series list load when their sub-tab opens.

## 0.2.1

Pins cbz-webp 0.5.1, dl-queue 0.5.1 and cbz-shelf 0.5.3 (unchanged).

- **The Chrome extension works when harbor serves HTTPS itself:** `HARBOR_LOCAL_PORT` adds a plain-HTTP listener on 127.0.0.1 only, with the same pages and checks, for the extension and this computer's browser. `harbor doctor` warns when harbor serves HTTPS without one.

## 0.2.0

Pins cbz-webp 0.5.1, dl-queue 0.5.1 and cbz-shelf 0.5.3.

Accounts and library databases are upgraded when harbor starts (accounts migrations 3–6, library migration 6), and nothing is dropped. Run `harbor backup` before you upgrade.

### Libraries

- **Libraries as tabs** (cbz-shelf 0.5.0): in the Library tab, **Folders → Libraries…** splits the library into named libraries, each holding one or more folders, shown as tabs next to **All**. Existing folders stay in one library called "Library".
- **Library access:** a new section in the Admin tab says which roles, and whether signed-out visitors, can see each library. Admin always sees all. Hidden books are left out of every list, search, count and Continue reading, and answer 404 by id, through cbz-shelf's `LibraryAPI(visible=)`. Non-admins who manage roles can change only libraries they can see, and only for roles within their own permissions. Accounts migration 3 adds the `library_access` table; with no rules every library is open, as before.

### History, sessions and maintenance

- **History:** every finished conversion and download is kept in `history.db` (`HARBOR_HISTORY_DB`, `HARBOR_HISTORY_DAYS`, default 90 days), and a **History** panel under each queue shows yours, or everyone's with `jobs.see_all`. The Convert tab shows the space saved in total and in the last 30 days.
- **Where you're signed in:** Your account lists the browsers signed in to your account (with when they signed in and were last used), and signs any of them out. Accounts migration 4 records each session's browser.
- **Audit log** in the Admin tab (`users.manage`): sign-ins and failed sign-ins, password changes, users, roles, library access, tokens, and library folders and libraries. Never passwords or tokens. `HARBOR_AUDIT_DAYS` (default 365).
- **`harbor backup`** copies the databases and saved jobs to a timestamped folder, safely while harbor runs, keeping the newest 7. **`harbor doctor`** checks settings, file permissions, dependency versions, databases, library folders and the port, without changing anything.
- **Already in the library:** adding downloads whose file name matches a book you can see in the library says so. The downloads are still queued.

### Reading from other devices

- **Reading from other devices:** `HARBOR_HOST`, `HARBOR_ALLOWED_HOSTS`, `HARBOR_TLS_CERT`/`HARBOR_TLS_KEY` (harbor serves HTTPS) or `HARBOR_TRUST_PROXY` (a reverse proxy on this computer does). Harbor refuses to start reachable from other devices without HTTPS, the Secure cookie, accounts and the allowed host names, and says what's missing; `harbor doctor` checks the same and when the certificate expires. The README covers WSL networking and certificates.
- The audit log records the address each event came from (accounts migration 5).

### Reader apps

- **Reader apps (OPDS):** the library is an OPDS catalog at `/api/library/opds` (cbz-shelf 0.5.2) for Panels, Chunky, KOReader and others: browse, search, stream pages, download books. They sign in with your account name and a **reader-app token** from Your account (accounts migration 6 adds token kinds), which can only read the libraries you may see. Your password never works there.
- Series folder paths are shown only to people with `library.manage` (cbz-shelf 0.5.2).

### Downloads and watch folders

- **Download speed limit and quiet hours** (dl-queue 0.5.1): `HARBOR_DOWNLOAD_RATE` (such as `5M`) for all downloads together, and `HARBOR_DOWNLOAD_HOURS` (such as `01:00-07:00`) for when new downloads may start. The Download tab shows both.
- **URL ranges** (dl-queue 0.5.1): `{1..20}` or `{01..20}` in a URL adds one download per number.
- **Watch folders** (cbz-webp 0.5.1): `HARBOR_WATCH_DIRS` converts archives that appear in those folders with the Convert defaults. Originals are kept unless `HARBOR_WATCH_DELETE_ORIGINAL=true`. `HARBOR_WATCH_POLL` sets how often they're checked.

## 0.1.2

Pins cbz-webp 0.4.2, dl-queue 0.4.2 and cbz-shelf 0.4.3 (unchanged).

- Signed-out visitors no longer see the Convert and Download tabs for a moment while the page loads: the tabs and the pane appear once the server has said what the visitor may use.

## 0.1.1

Pins cbz-webp 0.4.2, dl-queue 0.4.2 and cbz-shelf 0.4.3.

- **Library permissions can't be switched off by old dependencies:** `harbor ui` no longer falls back to a library without permission checks (or to no sign-in) when cbz-shelf or cbz-webp are older than the pins. It stops at start-up and says to reinstall the dependencies.
- The last admin who can sign in is protected by one check, made under the accounts lock. Disabling an admin who is already disabled is no longer refused.
- Adding a job no longer holds up the workers, the saved state and the download hand-off while it scans folders.
- Unfinished jobs are saved in batches, within about half a second of a change, instead of on every change. A job added from the page is saved with its owner (it was saved without one until the next change).
- The page polls once a second on the Convert and Download tabs, every 5 seconds on Library and Admin or when the browser tab is hidden, and refreshes at once when you come back. Stats and tables are redrawn only when they change.
- Signing in and checking a session or token take fewer database queries, and adding a user or setting a password no longer blocks sign-ins while the password is hashed.
- Pins cbz-webp 0.4.2, dl-queue 0.4.2 and cbz-shelf 0.4.3: a download never overwrites a file that appears at its name while it runs, resumes work when the server doesn't send the total size, the check before an original is replaced runs on the image threads, library scans write in batches and stop reading a text EPUB once its type is known, new library indexes, and the Library tab stops polling while it can't be seen.

- **The library is open without signing in:** a signed-out visitor gets the Library tab and can browse and read. Converting, downloading, favourites, editing and the other tabs still need an account (a star sends you to sign in). Signed out, reading progress and reader settings aren't saved, and `/api/state` shows no jobs and no settings. A request with an extension token that doesn't work still gets 401.
- **Your own defaults:** Convert and Download settings (quality, effort, delete original, download folder, auth mode and name, convert downloads) are saved per account as you change them, and `/api/state` gives each user theirs, so the Chrome extension uses them too. **Account → Go back to harbor's defaults** clears them. The API key stays server-wide.
- Text reader settings are saved per account (cbz-shelf 0.4.1).
- Pins cbz-shelf 0.4.1.
- **Roles and permissions:** Admin (everything, locked), Member and Reader built in, and more from the Admin tab. Nine permissions, from converting to managing roles. Without `jobs.see_all` you see and manage only your own jobs. Downloads hand their owner on to the conversion, and saved jobs keep it across restarts. `harbor user add --role`, `harbor user role`, `harbor user roles`.
- **Admin tab:** users (add, role, reset password, disable, remove), the roles × permissions matrix, and series editing. Nobody can hand out permissions they don't have.
- Reader settings are per user (cbz-shelf 0.4.0). The folder browser needs a permission (cbz-webp and dl-queue 0.4.1).
- Pins cbz-webp 0.4.1, dl-queue 0.4.1 and cbz-shelf 0.4.0.
- **Accounts:** everyone signs in. Make accounts with `harbor user add NAME [--admin]`, and manage them with `passwd`, `list`, `disable`, `enable` and `remove`. Passwords are scrypt hashes. Sessions are an `HttpOnly; SameSite=Strict` cookie that lasts `HARBOR_SESSION_DAYS`. Repeated wrong passwords lock a name for 15 minutes. Settings: `HARBOR_ACCOUNTS`, `HARBOR_ACCOUNTS_DB`, `HARBOR_SESSION_DAYS`, `HARBOR_SECURE_COOKIE`.
- **Your account** at the bottom of the sidebar: change your password, make and revoke Chrome extension tokens, sign out.
- Library progress, Continue reading and favourites are per user. Progress from before accounts goes to the first admin.
- Pins cbz-webp 0.4.0, dl-queue 0.4.0 (sign-in support in the console server) and cbz-shelf 0.3.2.
- **Chrome extension 0.2.0:** paste a token from your account into the popup's Settings. It says **Not signed in** without one.
- **Library tab:** [cbz-shelf](https://github.com/syahmizainudin/cbz-shelf) in harbor. Add folders and every `.cbz` inside is grouped into series and indexed for search. Edit metadata (authors, tags, and more) and read in the browser: single page, two pages, or vertical scroll, left to right or right to left. Progress is saved. Settings: `HARBOR_LIBRARY_DB`, `HARBOR_LIBRARY_SCAN`.
- A conversion that finishes inside a library folder is added to the library right away, so a download saved into a library folder shows up as a book.
- The folder pickers (harbor's, and the Library's Folders window from cbz-shelf v0.1.1) keep one size instead of resizing as you browse. Scrollbars follow the dark theme.
- **Sidebar:** the tabs move to a sidebar (**« Collapse** shrinks it to icons), and the open tab fills the window. While a book is open, the sidebar steps aside and the reader gets the whole window.
- **EPUB books** in the Library (cbz-shelf 0.2.0): picture EPUBs in the comic reader, text EPUBs in a text reader with contents, text size, line width and Light, Sepia or Dark colours. `.epub` downloads are never converted.
- Text EPUBs (cbz-shelf 0.2.1): tap the sides of the page, ‹ ›, ← → or swipe to turn a screen, and each chapter ends with a **Next** button.
- **Favourites and Continue reading** (cbz-shelf 0.3.0): star series and books, a Favourites row and filter, and × / Clear all on Continue reading (your page is kept).
- A download kept as it is (an `.epub`, or with conversion off) that lands in a library folder joins the library right away.

- **Chrome extension** (`extension/`): right-click links or pages to send them, and a popup that shows harbor's status, sends the current tab, and lists the page's links to pick from. A badge counts active jobs. Harbor accepts exactly the extension's fixed origin (`HARBOR_EXTENSION_ORIGINS` to change).
- **Unfinished jobs survive a restart**: saved to `HARBOR_STATE_FILE` on every change and added back at start-up (`HARBOR_RESTORE`). The key is never saved.
- **Encoder effort** on the Convert tab and for downloads (`HARBOR_METHOD`). **Download retries and resume** (`HARBOR_RETRIES`). Both come from the updated tools.
- `ecosystem.config.cjs` to keep harbor running with pm2.
- Requires cbz-webp v0.2.0 and dl-queue v0.2.0.

- A logo, shown in the page header and as the browser tab icon (`assets/logo.svg`).
- Settings from a `.env` file: `--env-file`, `$HARBOR_ENV_FILE`, `./.env` or `~/.config/harbor/.env`. Covers the port, worker counts, Convert defaults, Download defaults and an API key. Flags override environment variables, which override the file. See `.env.example`.
- An API key in `.env` (`HARBOR_API_KEY`) stays on the server. The page only knows one exists and uses it when its key field is left empty.

## 0.1.0

First release.

- `harbor ui` serves one local page with two tabs: **Convert** (cbz-webp v0.1.0) and **Download** (dl-queue v0.1.0).
- Downloaded `.zip` and `.cbz` files go straight into the convert queue (optional, on by default), using the Convert tab's quality and delete settings. Each download links to its convert job.
- Tests check that the code cbz-webp and dl-queue share by copy hasn't drifted apart.
