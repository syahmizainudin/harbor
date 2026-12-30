# AGENTS.md

Instructions for coding agents working in this repository. Read `README.md` for what harbor does for its users.

## What this repo is

Harbor serves two public tools on one two-tab local page and connects them: a finished download can be queued for conversion.

| Repo | What it is |
|---|---|
| `harbor` (this one, private) | The combined page, the download → convert hand-off, and the `harbor` command |
| `cbz-webp` (public) | The converter: `JobQueue`, `ConvertAPI`, and the generic server `serve` that harbor uses |
| `cbz-shelf` (public) | The library and reader: `Library`, `LibraryAPI` and its page, served at `/library` in harbor's Library tab |
| `rpgm-shelf` (public) | RPG Maker MV and MZ games: `Library` (folders, games, saves per user), `GameServer` (games on their own port, play tokens), `GamesAPI` and its page, served at `/games` in harbor's Games tab |
| `video-shelf` (public) | Your own video series: `Library` (folders, series, episodes, progress per user), `VideoAPI` and its page, served at `/video` in harbor's Video tab |
| `dl-queue` (public) | The downloader: `DownloadQueue` with the `on_saved` and `check_after` hooks, `Auth`, `DownloadAPI` |

Both are dependencies in `pyproject.toml`, pinned by git tag.

| Path | What it is |
|---|---|
| `harbor/app.py` | `check_after` (validates a download's convert options), `make_on_saved` (the hand-off), `build` (starts both queues) and `serve_harbor` (mounts `ConvertAPI` at `/api/`, `EnvKeyDownloadAPI` at `/api/download/` and `HarborAPI`, page defaults only, at `/api/harbor/`) |
| `harbor/module.py` | `Module` (what a feature declares: on/off setting, databases, page part and pages, APIs, start and stop steps), `Core`, `builtin()`, `open_all`/`start_all`/`stop_all` (the shutdown positions). Plan: `docs/plan-modules.md` |
| `harbor/events.py` | `Events`: notify, claim and collect, with fixed priorities. Modules connect only through events |
| `harbor/modules/` | One file per module (`convert`, `download`, `debrid`, `library`, `games`, `video`): its `MODULE` and its event handlers; priorities in `modules/__init__.py`, pinned in `tests/test_modules.py` |
| `harbor/config.py` | Settings: `.env` parsing, file lookup, precedence (flag > environment > file > default), validation |
| `harbor/history.py` | `History` (finished jobs, `history.db`, written by its own thread) and `HistoryAPI` at `/api/history/` |
| `harbor/maint.py` | `harbor backup` and `harbor doctor` |
| `harbor/state.py` | `QueueStore`: saves unfinished jobs shortly after they change (changes batched, at most one save per `SAVE_DELAY`), restores them at start-up through the queues' `add` |
| `harbor/accounts.py` | `Accounts` (users, sessions, extension tokens), `HarborSignIn` (the server's `auth`), `AccountAPI` at `/api/account/` |
| `harbor/debrid.py` | The Real-Debrid client (`RealDebrid`, `DebridError`, `DebridBusy`) for `modules/debrid.py` |
| `harbor/tailscale.py` | `TailscaleSignIn`, the sign-in provider that believes `tailscale serve`'s login header (`HARBOR_TAILSCALE_SIGNIN`) |
| `harbor/login.html` | Served at `/login` (the shared server's redirect target, and where the Library frame goes on a 401). It forwards to `/?signin=1&next=…`, where the page signs in through its `#signInDlg` dialog; its own form is only the fallback if `/api/account/status` fails |
| `harbor/perms.py` | `GuardedQueueAPI` (permissions on the queue APIs), `JobOwners` (who queued each job), `can` |
| `harbor/admin.py` | `AdminAPI` at `/api/admin/`: users and roles, with the no-escalation rule |
| `harbor/livesettings.py` | The Settings tab: which settings the page may change (`EDITABLE`, `READ_ONLY`), `apply_saved` at start-up, `LiveSettings` (rows, `set`, applying "now" settings to the running queues) |
| `docs/plan-users.md` | The plan for accounts, permissions and per-user settings, phase by phase |
| `docs/planned-features.md` | Points to the planned-features list, a Claude Doc (https://claude.ai/artifact/GK7bah81qG4Ae8yDAzXV6x) edited without commits; read it through the Claude Docs tools. Detailed plans stay in `docs/plan-*.md` |
| `docs/design.md` | How harbor looks (colours, layout, the shared pieces, words) and how a request flows; follow it for new features |
| `docs/plan-site-credentials.md` | The design for saved sign-in details per site (agreed, not built) |
| `docs/plan-games.md` | The plan for the RPG Maker MV/MZ library and player (`rpgm-shelf`, a separate public tool; phases 1, 2 and MZ built), phase by phase |
| `docs/plan-video.md` | The plan for a video series library and player (`video-shelf`, a public tool, plus the built-in `video` module), phase by phase; phases 0 to 3 and 5 built |
| `docs/plan-home.md` | The plan for a Home tab: continue, new, running and finished jobs (both phases built) |
| `docs/plan-p2p-debrid.md` | The plan for fetching, then maybe streaming, through a debrid service, and p2p after that (Real-Debrid; phase 1, fetching, built) |
| `docs/plan-modules.md` | The plan for turning harbor into a core with modules (Convert, Download, Library, Games, third-party ones), events between modules, phase by phase; all three phases built |
| `docs/plan-signin.md` | The plan for sign-in providers: today's sign-in as the `local` provider, then Tailscale identity headers (both built; not yet tried on a real tailnet) |
| `docs/plan-frontend.md` | The plan for the Node build of the page (Svelte 5, Vite, the built `harbor/ui/app.js` committed), step by step |
| `docs/modules.md` | The module interface (version `module.INTERFACE`) for third-party modules: what they declare, use and may not do. Change it with the code, and bump `INTERFACE` for a breaking change |
| `harbor/extension.py` | The Chrome extension's fixed ID and origin |
| `extension/` | The Chrome extension (Manifest V3): `background.js` (menus, badge), `popup.*`, `harbor.js` (talks to harbor), icons rendered from the logo |
| `ecosystem.config.cjs` | pm2 config that keeps harbor running |
| `harbor/ui/` | The page's static HTML, in parts: `shell.html` (head, every shared style, the sidebar with the logo, `<main>`, and mount points for the sidebar's account button and the dialogs) and one file per tab (`home`, `convert`, `download`, `library`, `games`, `video`, `admin`.html) with its `@style`, `@tab` (the sidebar button), `@pane` (a mount point or a frame) and `@dialog` sections; plus `app.js`, everything that runs, built from `web/` (never edit it by hand). Served as one page, CSS and JS inline (including the logo and favicon), no external requests |
| `web/` | The page's code (Svelte 5, built with Vite; `package.json` pins exact versions, `package-lock.json` committed): `npm run build` writes `harbor/ui/app.js`. Build-only, harbor never runs Node. `src/main.js` mounts the components and starts the page; `core.js` (`api`, `say`, `store`, `fmt`), `shell.svelte.js` (account, permissions, modules on: `can`), `tabs.js` (tab switching, access, third-party tabs, sidebar, `openAt` for an address inside a framed tab), `poll.js` (`/api/state` every second or five, `render`), `prefs.js` (your defaults), `dialogs.js`; one component per tab (`Home`, `Convert`, `Download`, `Admin`) with its `*.svelte.js` state, and `History`, `Picker`, `Account`, `SignIn`, `SideAccount`. Plan: `docs/plan-frontend.md` |
| `harbor/page.py` | `build()` joins `ui/` into that one page (each part's sections at the shell's `@parts:` lines, in `PARTS` order, and `app.js` in the page's only `<script>` at `@parts:app`, after every pane and mount point) when `harbor.app` is imported. `tests/test_page.py` |
| `assets/logo.svg` | The logo. The page inlines it twice (header and favicon data URI); `LogoTests` checks they match |
| `.env.example` | Every setting, commented. Real `.env` files are git-ignored |
| `harbor/cli.py` | `harbor ui`, and `harbor user add/passwd/list/disable/enable/remove` |
| `bin/harbor` | Runs the CLI from a checkout |
| `tests/` | `test_harbor.py` (hand-off, console, CLI, shared-code check), `test_config.py` (settings, `.env` key, logo), `test_page.py` (the page joined from `harbor/ui/`), `test_state.py` (saved jobs), `test_extension.py` (manifest, ID, allowed origin), `test_library_tab.py` (library mounted, conversions landing in it), `test_video_tab.py` (Video mounted, guests, hidden folders, ffprobe required), `test_history.py`, `test_maint.py` (backup, doctor), `helpers.py` (archive builders and `FileServer`, copied from the two tools' tests) |
| `ci/release_notes.py`, `.github/workflows/` | Release gate, CI and release pipelines, as in the other two repos |

## Where a change belongs

- **Queue, file, download or server logic belongs in cbz-webp or dl-queue, not here.** Harbor holds only what connects the two. If a fix needs code in either tool:
  1. Make it there, with its tests.
  2. Release it there (tag `v<version>`).
  3. Bump the tag in this repo's `pyproject.toml`.
- **The page is harbor's own.** It is the union of the two tools' pages: the Convert tab (`web/src/Convert.svelte`, plus its History section in `harbor/ui/convert.html`) is `cbzwebp/ui.html`'s body and the Download tab (`web/src/Download.svelte`, plus its History section in `harbor/ui/download.html`) is `dlqueue/ui.html`'s, plus the tabs and the "Then" choice (Convert / Add to Games / Keep the file). When either tool's page changes, carry the change over here by hand.
- **Where page code goes.** The static HTML (a tab's sidebar button and pane, shared CSS) is in `harbor/ui/`; everything that runs is in `web/src/` and nowhere else: no inline handlers or `<script>` in `harbor/ui/` (`tests/test_page.py` checks). What only one tab uses goes in its component; what several use goes in a module (`core.js`, `shell.svelte.js`, `prefs.js`, `tabs.js`, `poll.js`) or a shared component (`History`, `Picker`, the dialogs). A new built-in tab is a file in `harbor/ui/` with its button and a mount point, its name in `page.PARTS`, and its component mounted in `main.js`.
- **The Home tab** (`Home.svelte`, `homerows.js`; `docs/plan-home.md`) has no API of its own: it asks the tabs' APIs, whose checks decide what each user sees. Keep it that way, so no permission is checked in a second place. What it asks for loads when it opens, not on every poll. Books open with cbz-shelf's `#book/<id>` and games with rpgm-shelf's `#game/<id>`, which shows the game's details; only the games page starts a game. Row logic goes in `homerows.js` with a case in `web/test/`.
- **Writing the page** (`web/`, `docs/plan-frontend.md`). Modules import what they use; nothing is global. `poll.js` hands each poll to the tabs' state objects (`convert.st`, `download.st`, `admin.st`) and sets `shell`'s account, permissions and modules; `tabs.js`'s `applyAccess` turns those into what each tab may show. Code that reads or writes a tab's values from outside goes through its state object, never through its inputs, which Svelte would overwrite. Inputs show the state one way: when the server refuses a change, put the checkbox or select back by hand, because Svelte writes an input only when its state changes. A dialog component sets its `open()` in `dialogs.js` when it mounts; `main.js` mounts everything and calls `flushSync()` before anything runs, so `bind:this` is set. Svelte 5 drops whitespace at the start and end of a tag or block, so write a leading space as `{" "}`. The Download tab's "Then: Convert" note is derived from both tabs' state. After any change in `web/`, run `npm run build` there and commit `harbor/ui/app.js` with the source: the user's harbor runs from this checkout without Node, and CI's `web` job fails when the committed file isn't what the source builds. New npm packages are build-only devDependencies with exact versions; nothing they add may fetch anything at run time.
- **The page's JS reads these `/api/state` keys:** `jobs`, `paused`, `workers`, `image_threads`, `defaults` (from `ConvertAPI`), `downloads`, `downloads_paused`, `download_workers`, `download_rate`, `download_fair`, `download_hours`, `download_waiting`, `download_lanes` (from `DownloadAPI`), `history_saved` (`HistoryAPI`), `harbor.modules` (the modules that are on; not for guests, the Chrome extension reads it), and in the Library frame `library`, `library_list`, `library_can`, `library_prefs` (cbz-shelf), and in the Games frame `games`, `games_roots`, `games_can` (rpgm-shelf; only with `HARBOR_GAMES`, and the page shows the Games tab only when `games_can` is there), and `debrid` (`{site, key, items}`; only with `HARBOR_DEBRID` and `debrid.use`), and `video_can`, `video_scan`, `video_lookup` (video-shelf; only with `HARBOR_VIDEO`, and the page shows the Video tab only when `video_can` is there). `test_page_and_merged_state` pins them. A download sends what happens after it as `after: {convert, quality, delete_original, method}`, or `games: {root}` added for Add to Games, which `check_after` validates (a known games folder; it forces `convert` and `delete_original` off); `linked_id` on a download is its convert job's id.

## The rules of the two tools still apply

Downloads and conversions write and delete the user's files, and the API key is secret. Read the "deletes user files" rules in cbz-webp's AGENTS.md and the download safety rules in dl-queue's. In harbor specifically:

- The hand-off runs only after the download is complete and in place. A hand-off that fails (bad archive, duplicate) leaves the downloaded file where it is.
- On shutdown, stop the download queue before the convert queue, so no download hands work to a converter that is stopping.
- Never add the API key to `after`, a message or anything else that reaches `/api/state`.
- The `.env` key (`HARBOR_API_KEY`) stays on the server. `Settings.page_defaults()` exposes only `has_key`, and `Settings` hides `api_key` from `repr`. `EnvKeyDownloadAPI` adds it only when the page sends a mode other than `none` with an empty key. Tests check that the key never shows up in `/api/state`.
- **Settings on the Admin page** (`livesettings.py`, migration 9 `settings`, permission `settings.manage`): only names in `EDITABLE` can be changed there, checked with the same `config.VARS` validator and stored as `.env` text. A setting in `Settings.explicit` (given in `.env`, the environment or a flag) is locked. `cli.cmd_ui` opens the accounts database before building the queues and calls `apply_saved`, so "restart" settings take effect at start. "now" settings change the running objects in `LiveSettings._apply`. Never add a start-up, security, path or secret setting (port, host, TLS, trust proxy, accounts, databases, extension origins, `api_key`) to `EDITABLE`, and keep `watch_delete_original` read-only. Each change is audited (`setting changed`, old → new); values there are never secret.
- Every setting goes through `config.VARS` with a validator. A bad value or a misspelled `HARBOR_` name stops startup with the file and setting named, rather than being silently ignored.
- Never commit a `.env` or a real key. Never read the user's real `.env` in tests; `LoadSettingsTests` changes into a temp folder and redirects `Path.home()`.

## Modules (`module.py`, `modules/`, `events.py`)

- **A feature is a module.** It declares its on/off setting (`HARBOR_<NAME>`), settings, databases, permissions, page part, APIs, Admin page part, Settings tab rows, and its start and stop steps. The core opens them in `module.builtin()` order and stops everything at fixed positions (`module.STOP_*`, each module's `stops`); `tests/test_modules.py` pins that order. Plan: `docs/plan-modules.md`.
- **Modules connect only through events** (`notify`, `claim`, `collect`), never by reaching into each other's objects. Priorities live in `modules/__init__.py` and are pinned in `tests/test_modules.py`; a claim handler that raises counts as having claimed, so the next one never gets a half-handled file.
- **A module that is off loses nothing.** Its saved jobs are parked by `QueueStore` and written back on every save; its database stays (backed up, noted by `doctor`); roles keep its permissions (`AdminAPI` keeps the hidden ones on a role edit). Never delete a module's data because it is off.
- **What an off module would do is refused or hidden, not silently dropped:** an `after` naming it is a 400 (`module.off_after_keys`); its `after_refusal` still runs when the `after` names it, so a missing permission is a 403 first. The page tells modules apart by their state keys (`jobs`, `downloads`, `library_can`, `games_can`, `video_can`), which guests get too.
- `build`, `serve_harbor`, `check_after`, `make_on_saved` and the library hooks keep their signatures for tests and callers; `cmd_ui` uses `open_all` and `serve_modules`.
- **Third-party modules** (`HARBOR_MODULES_EXTRA`, `module.load_extra`) are imported only when named there, never found by scanning or entry points. `_extra_problems` and `check_served` keep them to their own name (permissions, settings, paths, after keys) and out of harbor's page and Admin page; never loosen those rules without the user asking, and add a case to `tests/test_extra_modules.py` for any change. They run with full access: every place that names them (start-up, `doctor`, README, `.env.example`, `docs/modules.md`) says so.

## The Games tab (rpgm-shelf)

- **A game is untrusted JavaScript, so it never runs on harbor's port.** `cli.cmd_ui` starts rpgm-shelf's `GameServer` on `HARBOR_GAMES_PORT` (127.0.0.1 only, never `HARBOR_HOST`) and stops it in `close_all`. Harbor serves only the games library page (`/games`) and `GamesAPI` (`/api/games/`); game files and saves are only on the games server. Never mount game files on harbor's server, and follow rpgm-shelf's AGENTS.md rules (no cookies read there, nothing logged, tokens only).
- **Play tokens** are minted by `GamesAPI` `play` for the request's harbor user (`games_user`: the user id, None for a guest, 0 without accounts); saves belong to that user id. Permissions: `games.play` (see games, play, own saves), `games.manage` (folders, scans); guests get neither and `/api/games/` isn't in `guest_may`. Migration 11 gives `games.play` to roles that have both `library.read` and `download` (Member), not Reader.
- **Audit:** `AuditedGamesAPI` records `games folder added` / `games folder removed`, `games tags changed` (the game's title, the new tags) and `games unpacked` (the new folder, the zip). Favourites and play time are per user and not audited.
- **Download → Games** (`after.games`): `GuardedQueueAPI` refuses it without `games.manage`, checked before the convert checks. `make_on_saved` handles it **before** the archive-suffix check, so a game `.zip` never reaches the converter: it calls rpgm-shelf's `Library.unpack` on the download worker's thread and puts the result on the row (`saved; added to Games as …` / `saved; not added to Games: …`). The zip is always kept. `build(games_of=)` gives the games library (opened after `build`, so it's a getter over `cli`'s `games` list); `cli`'s `on_unpacked` audits `games unpacked` with the download's owner. Presets save it as `games` (a folder id), and the extension's `afterFor` sends the same `after` as the page's `downloadAfter()` (`web/src/download.svelte.js`). `QueueStore` restores it like the rest of `after`; when the folder is gone, the download is restored without it and a note says the file will only be saved.
- **Cookies.** Browsers send a host's cookies to every port, and a game can *set* a cookie for the host. `session_ids` reads every `harbor_session` value and `HarborSignIn.user` tries each, so a planted one can't hide the real session (`PlantedCookieTests`). The games page opens games under the other loopback name (`localhost` / `127.0.0.1`), so on this computer the two don't even share cookies; with one shared host name (Tailscale, later) they do, and these two rules are what protect harbor.
- **Remote use:** not yet. The games server listens on 127.0.0.1 only, and the page says so when opened from another device. Serving it remotely needs its own address and `check_reach` rules (plan: `docs/plan-games.md`).
- **Local saves** (`HARBOR_GAMES_LOCAL_SAVES`, off by default; also on the Settings tab as a "restart" setting, never "now": a game open in the old mode would send saves in the old format): passed to rpgm-shelf (0.5.0+) as `Library(local_saves=)`. Saves are then the game's own `save/` files, shared by every user, and `games_user` no longer separates them; follow rpgm-shelf's "Local saves" rules.
- `harbor doctor` and `harbor backup` include `games.db` (`HARBOR_GAMES_DB`). Tests: `tests/test_games_tab.py` (`HttpBase.GAMES`).

## The Video tab (video-shelf)

- **Off by default** (`HARBOR_VIDEO`), so nobody needs ffmpeg until they turn it on. With it on, `modules/video.py` `_open` refuses to start without ffprobe (`StartError`): HEVC and AC3 fail silently in browsers that can't decode them, so the page must know each file's codecs before playing. A missing ffmpeg is a start-up note (no thumbnails, subtitles or converted files). `harbor doctor` runs both with `-version`. Tests never need either: `HttpBase.VIDEO` gives video-shelf a fake probe.
- **Everything is on harbor's origin**: the page at `/video` (framed by the tab, `allow="fullscreen; autoplay"`), `VideoAPI` at `/api/video/`, and the streams (`stream?id=`, cbz-webp's `FileBody` with Range). No tokens, no second port. Files are found by episode id, never by a path from the request (video-shelf's rule).
- **Permissions:** `video.watch` (browse, play, own progress, watched, favourites) and `video.manage` (folders, scans). `Module.grants` gives `video.watch` to the roles named Member and Reader the first time Video loads (`module_seen`); no migration. `VideoAPI(can=guest_can)` checks them.
- **Guests** may watch: `GUEST_PERMS` has `video.watch`, and `guest_may` lets through `GET /video`, the GETs in `GUEST_VIDEO_GETS` (named; anything video-shelf adds stays signed-in only until listed) `POST progress`, which video-shelf answers 200 with `saved: false` for a `None` user (`video_user`), and `POST convert` (see Converting). Favourites, watched marks, folders and `roots` answer 401. `video_can.guest` tells the page to hide favourites and watched marks. Tests: `tests/test_video_tab.py` (`GuestRuleTests`, `test_guests_watch_but_keep_nothing`).
- **Folders hidden from guests** (migration 13, `video_hidden`, one row per hidden folder; no row is open): `Accounts.video_guest_hidden()` is cached and dropped on every change; `make_visible` gives video-shelf's `visible()` only for a guest with something hidden, so signed-in requests cost no query. `VideoGuestsAdmin` (`AdminAPI` `video-guests`, `roles.manage`) sets it and audits `video guests changed`. It needs `video.watch` too (`within`): otherwise someone could open a folder to guests and watch it signed out. Its polled state reads `roots(counts=False)` and sends server paths only with `video.manage`. Removing a folder drops its row (`forget_video_roots`), so a folder added again starts open.
- **Styled (ASS) subtitles** are video-shelf's: JASSUB in the page, its files and the video's fonts from `GET asset`, `fonts` and `font`, which guests need too (`GUEST_VIDEO_GETS`). No fonts are looked up online. **Picture (PGS) subtitles** are its own reader and a canvas; the track comes from `GET subs` with `picture=1`, so guests get them without a new rule.
- **Audit:** `AuditedVideoAPI` records `video folder added` / `video folder removed`, `video match set` (the service, its id and title) and `video match cleared`. Progress, watched marks and favourites are per user and not audited.
- **Converting** is video-shelf's `Converter` (`library.converter`): an MP4 copy with the picture copied and the sound copied or made AAC, for what the browser says it can't play. Harbor only sets its limits: `HARBOR_VIDEO_STREAMS` (jobs at once), `_GUEST_STREAMS` (jobs only guests asked for; never remove this cap: signed-out visitors could otherwise take the CPU) and `_CACHE` (whole GB), all "now" settings through `modules/video.py` `_apply`. Starting a job is a POST so the Origin check covers it. Tests: `test_converting_*` in `tests/test_video_tab.py`; the jobs themselves are tested in video-shelf.
- **Online lookup** is video-shelf's `Lookup` (`library.lookup`), off by default. Harbor passes `HARBOR_VIDEO_LOOKUP` (on the Settings tab, "restart") and `HARBOR_VIDEO_TMDB_KEY` (secret, handled like `HARBOR_API_KEY`: `.env` only, `repr=False`, never in `EDITABLE`, the state, a note, the audit log or `doctor`'s text). TMDB on without the token is a start-up note, never a failed start, because the Settings tab can turn it on. The `lookup-*` actions are POSTs under `video.manage`, never for guests; they add no GETs. Tests stub `library.lookup.services`; never ask AniList or TMDB from a test.
- **Downloads:** `file.kept` (priority `KEPT_VIDEO`, after Library) calls `Library.scan_file` **in its own thread**: ffprobe, and a full scan holding video-shelf's scan lock, must never hold up a download worker. A file outside the video folders, or not a video, is ignored.
- **Shutdown:** closed at position 85, after both queues (a finished download may still be indexed) and before Games. video-shelf's `close()` kills running conversions and stops a running scan at its next file.
- Thumbnails, subtitles, their fonts and converted copies go in `~/.cache/harbor/video/` (`default_video_data`), never next to the videos. `harbor backup` and `doctor` include `video.db` (`HARBOR_VIDEO_DB`); never point a test at the real one.
- Settings: `HARBOR_VIDEO_DB`, `HARBOR_VIDEO_SCAN` (on the Settings tab, "restart"), the three converting ones, `HARBOR_VIDEO_FFMPEG`, `HARBOR_VIDEO_FFPROBE` (paths: never on the Settings tab).

## Debrid (`debrid.py`, `modules/debrid.py`)

- **Off by default** (`HARBOR_DEBRID`); refuses to start without accounts or Download. Magnets wait in `Waiting` (table `debrid_items`, migration 14) and one thread asks Real-Debrid about them; file-host links go straight to the queue. Its page part is `web/src/Debrid.svelte`, inside the Download tab, so it's a module without a `part`.
- **Secrets:** the key is the owner's saved site key for `api.real-debrid.com`, and a resolved link counts as a secret too. Neither goes into a job, the state, history, saved jobs, the audit log or a message. `RealDebrid` follows no redirect and writes its own error texts: never pass on the service's or urllib's. `test_key_and_real_addresses_never_show` reads every file harbor wrote.
- **Downloads** carry `auth_ref="debrid"` and Real-Debrid's own link; `download.url` gives the real address at each attempt (dl-queue's `url_for`). A client can't set `auth_ref` (`EnvKeyDownloadAPI`). With the module off, such a download fails instead of saving a web page as the file.
- **Who:** `debrid.use` and `download`, browser sessions only (never the extension's token or a guest). Everyone sees only their own list.
- **Never delete anything from the user's Real-Debrid account.** Never talk to the real service from a test: `tests/fake_rd.py` is the stand-in, set through `debrid.BASE`. There is no setting for the address, so a key can't be sent elsewhere.
- **Shutdown:** its thread stops at position 15, before unfinished jobs are saved.

## The Library tab

- cbz-shelf's `LibraryAPI` is mounted at `/api/library/`, and its page at `/library`. Harbor's tab frames that page (`<iframe>`, loaded the first time the tab opens). This works because the shared server sends `X-Frame-Options: SAMEORIGIN`.
- `make_library_hook` is the convert queue's `on_convert_change`: a conversion that finishes inside a library folder is indexed at once with `Library.scan_file`. Conversions elsewhere are ignored. A full rescan runs at start-up (`HARBOR_LIBRARY_SCAN`).
- On shutdown, close the library last, after both queues.
- Library behaviour (scanning, metadata layers, the reader) belongs in cbz-shelf, not here; follow its AGENTS.md rules. Never point a test at the user's library database (`HARBOR_LIBRARY_DB`, default `~/.local/share/harbor/library.db`).

## Accounts (`accounts.py`)

- **Where it's checked.** cbz-webp's shared server takes `auth=HarborSignIn(accounts)`, so every page and API needs a signed-in user except `HarborSignIn.PUBLIC` (the sign-in page, `POST /api/account/login`, `GET /api/account/status`) and what a guest may do (`perms.guest_may`). `current_user()` (from `cbzwebp.web`) names the user inside an API. Never take a user id from a request body or query.
- **Guests** (signed out, accounts on) may read the library, watch videos (see "The Video tab") and nothing else: `GET /`, `/library`, `/video`, `/api/state`, `/api/library/*` and the named video actions, with `perms.GUEST_PERMS` (`library.read`, `video.watch`) through `guest_can`. Their reading progress, reader settings and Continue-reading changes are answered 200 but not saved (`GuestSafeLibraryAPI`), because a 401 there sends the reader to the sign-in page. Favourites and everything else answer 401. With accounts on, no current user means a guest, not "no accounts": `GuardedQueueAPI` and `HarborAPI` get `guests=True`, so a guest's `/api/state` has empty `jobs`/`downloads`, `harbor` holds only `version`, and `account` is `null`. A request carrying a token or an extension `Origin` is never a guest (the extension learns it needs a token from a 401). Don't widen the guest set without a test in `tests/test_accounts.py`.
- **Secrets.**
  - Passwords are stored only as scrypt hashes (`hash_password`). Session ids and extension tokens are random, and only their SHA-256 is stored.
  - Never log, print or put into `/api/state` a password, session id or token. `HarborSignIn.user` adds `_sid` to the user for sign-out and password changes; `AccountAPI.state` must never include it.
  - A token is shown once, in the answer to `token-create`.
- **Cookie.** `HttpOnly; SameSite=Strict; Path=/`, plus `Secure` with `HARBOR_SECURE_COOKIE` (HTTPS only). The Origin and JSON-only checks on POST still apply, the sign-in POST included.
- **Sign-in failures.** Wrong names and wrong passwords get the same answer, and an unknown name is checked against a dummy hash so timing doesn't tell. `LOCK_AFTER` failures for a name in `LOCK_WINDOW` lock it.
- **Tokens** have a scope (migration 6). `extension` tokens are for the Chrome extension (`X-Harbor-Token` header): they can use the console but can't manage the account (no password change, no new tokens). `reader` tokens are for reader apps (OPDS), sent as HTTP Basic with the account's name; `HarborSignIn.user` accepts Basic only with a reader token of that account, never a password. A reader token's user has only `READER_PERMS`, and `HarborSignIn.allows` limits it to `GET /api/library/*`. Signed out, `opds` and `file` answer 401 with a Basic challenge (`GuestSafeLibraryAPI`), so apps ask for credentials; the web page's guest view is unchanged. Tests: `tests/test_reader_app.py`.
- **Tailscale sign-in** (`tailscale.py`, off by default, migration 15 `users.tailscale_login`): a provider after `local`, so a harbor credential always comes first. The login header is believed only because harbor listens on loopback: `check_reach` refuses it otherwise, and never loosen that. `identity()` also wants Serve's own forwarding headers (HTTPS, a `*.ts.net` host equal to the real `Host`, which a DNS-rebound page can't fake), exactly one login, and no `Tailscale-Funnel-Request`. There is no session: the user has `_via` (the login) instead of `_sid`, and `in_browser(user)` is the check for "a person, not a token". Linking (`user-tailscale`) is as strong as setting a password, so it goes through `target()`'s no-escalation rule, and is audited. Tests: `tests/test_tailscale.py`, with `tests/fake_serve.py` standing in for Serve.
- **No sign-up page.** The first account comes from `harbor user add NAME --admin`. The last enabled admin can't be disabled or removed.
- **Permissions** (`accounts.PERMISSIONS`, fixed list; roles in the `roles` table, Admin id 1 locked with all of them). `current_user()["perms"]` holds the request user's. Where each is checked:
  - `perms.GuardedQueueAPI` wraps ConvertAPI and DownloadAPI: `convert`/`download` to add, `delete_original` and `convert` for what an add would do afterwards, and own-jobs-only for cancel and retry without `jobs.see_all`, which also gates pause, cancel all and clear. `JobOwners` records who queued each job: API adds, the download → convert hand-off (`make_on_saved`), retries (they keep the original owner) and restores (`QueueStore` saves `owner`).
  - cbz-shelf's `LibraryAPI(can=perms.can)`: `library.read`, `library.edit`, `library.manage`.
  - `HarborSignIn.allows`: `/api/dirs` needs `convert`, `download` or `library.manage`.
  - `admin.AdminAPI`: `users.manage` and `roles.manage`, with the no-escalation rule: a non-admin hands out, edits and acts on only what is within their own permissions.
  - The page hides what you can't use (`applyAccess` and `can` in `web/src/`), but the checks above are what count. A new action that changes something shared needs a permission check here, with a test in `tests/test_permissions.py`.
- **Per-user defaults** (`accounts.PREFS`, table `prefs`): validated, never the API key. `HarborSignIn.user` adds them to the user as `prefs`. `HarborAPI.state` merges `USER_PAGE_PREFS` over `page_defaults()`, and `GuardedQueueAPI` merges `quality` and `method` into the convert `defaults`, so the page and the extension get them without knowing about accounts. The page saves field changes with `POST /api/account/prefs` (browser sessions only). `download_presets` (`PRESET_FIELDS`, at most `PRESETS_MAX`, names unique in any case, never a key field) is a list the page writes whole; picking one fills the form for that download only and doesn't save the folder as the default. The extension reads them from `harbor.download_presets` and resolves its chosen one inside `send()`, so the context menu uses it too. Without accounts the page keeps presets in `localStorage` and the extension gets none.
- **Library access** (migration 3, `library_access`): no row means a library is open to every role with `library.read` and to guests. `roles_json` NULL is every role, a list names the only roles (Admin always sees all), and `guests` 0 hides it from guests. `Accounts.library_rules()` is cached in memory and dropped on every change; `remove_role` takes the role off every list. `perms.make_visible` is cbz-shelf's `LibraryAPI(visible=)`: it returns None when nothing is hidden from the request's user, so the common case costs no query. cbz-shelf enforces it (404 by id, filtered lists). `AdminAPI` `library-access` needs `roles.manage`; a non-admin may change only libraries they can see, and only roles within their own permissions. Library names and folders are managed in cbz-shelf's page (`library.manage`), not here. A new library is open to everyone until the admin narrows it.
- **Library data per user.** `LibraryAPI` gets `user_of=_user_id`. At start-up, `Library.give_user_data(0, first_admin)` hands pre-accounts progress and favourites to the first admin.
- **Schema changes** go in `accounts.MIGRATIONS`, one step each; never drop user data.
- **Tests** use a temp accounts database. Never point one at `~/.local/share/harbor/harbor.db`.

## Saved site keys (`sitekeys.py`)

- Each account's own API keys and tokens (migration 10, `site_keys`), managed in the Account dialog's Sites tab through `AccountAPI` `site-key-set`/`site-key-remove`: browser sessions only, and only with `download`. Plan: `docs/plan-site-credentials.md`.
- **Secrets:** Fernet-encrypted with the key in `secret.key` next to the accounts database (0600, made on first use), never in the database. `list` and `/api/state` give label, site, kind, name and `readable`, never the secret; saving with an empty secret keeps the old one. Audit lines name the label and site only. `harbor backup` copies `secret.key` only with `--with-secrets`; `harbor doctor` warns when it isn't 0600.
- **Use:** key mode `"auto"` (page, presets and per-user defaults; not `HARBOR_AUTH_MODE`). `EnvKeyDownloadAPI` turns it into `auth_ref="auto"` and clears any `auth_ref` a client sent. dl-queue calls `app.make_auth_for` at each attempt: the owner's (`JobOwners.get_settled`) most specific matching key (exact host, then the longest path; `*.example.com` is subdomains only), sent only to `https://` or loopback URLs; else the `.env` key; else none. `QueueStore` saves `auth_ref`, never a key, and restores inside `owners.adding` so the key is picked for the right owner. Tests: `tests/test_sitekeys.py`.

## History, audit log, backup and doctor

- **History** (`history.py`, its own database so it works with accounts off): one record per job, written when the job first reaches done, skipped, failed or cancelled. `on_change` fires on every progress tick, so `History.on_change` dedupes by `(kind, id) → finished_at` (a retry reuses the id) and queues the record for a writer thread, which waits for the owner with `JobOwners.get_settled`. A worker never waits on SQLite. `cli.close_all` sets `history.enabled = False` before shutting the queues down (cancelled-by-shutdown jobs are restored, not finished) and closes it after them. Never record `auth`. `HistoryAPI` shows your own records, everyone's with `jobs.see_all` (`all=1`), and nothing to guests (`guests=True`, and `/api/history/` isn't in `guest_may`). `history_saved` in `/api/state` is cached and dropped on every write.
- **Audit log** (`Accounts.audit`, table `audit`, migration 4): written by the API layers, which know the actor: `AccountAPI` (sign-in, failed sign-in, lockout, password, tokens, sessions), `AdminAPI` (every successful action), `AuditedLibraryAPI` (folders and libraries) and `cli.cmd_user` (actor "command line"). Never pass a password, session id or token as a target or detail. A new admin or account action gets an audit line and a check in `SessionsAndAuditTests`. Pruned once a day on write (`HARBOR_AUDIT_DAYS`).
- **Sessions**: `HarborSignIn.user` records the request's User-Agent in a thread-local (`request_agent()`), and `login` stores it. A session is named to its owner by the first `SESSION_HANDLE` hex characters of its id's hash; `revoke_session` matches that and the user id.
- **In-library warning** (`LibraryCheckDownloadAPI`, `library_matches`): adds `in_library` to a download add's answer, checking only the libraries the user can see. It never refuses an add, and a failure only logs.
- **`harbor backup`** only reads the live files (SQLite backup API from a read-only connection) and only deletes its own `YYYYmmdd-HHMMSS` folders beyond `--keep`. **`harbor doctor`** opens databases with `mode=ro`, so it never migrates them; it compares the dependency modules' `__version__` with the checkout's pins.

## Speed limit, quiet hours, watch folders

- The limit and hours are dl-queue's (`DownloadQueue(rate=, hours=)`); harbor only validates `HARBOR_DOWNLOAD_RATE`/`_HOURS` with dl-queue's own parsers and passes them to `build`.
- **Download lanes** are dl-queue's `Lane`s too. Harbor stores them in the accounts database (migration 7, `Accounts.lanes/set_lane/remove_lane`, checked with dl-queue's `Lane`, `parse_size` and `parse_hours`), `AdminAPI` `lane-set`/`lane-remove` need `download.lanes`, audit every change and call `dq.set_lanes(queue_lanes(accounts))` so changes are live. `cli.cmd_ui` applies them right after opening the accounts database, before restoring saved jobs. `QueueStore` saves each download's `lane`; a saved lane that's gone restores into the default lane with a note. Guests get `download_lanes: []` (`GuardedQueueAPI`). Lane roles (migration 8, `roles_json`, NULL every role; `Accounts.lane_allowed`, Admin always): `GuardedQueueAPI(accounts=)` hides other lanes from `download_lanes` and refuses an add into one (403); `remove_role` takes the role off lane lists. Users with `download.lanes` see every lane in the state (to pause it), but adding still follows the lists. Restores (`QueueStore`) and retries don't re-check lane roles: the job was allowed when queued. `lane-pause` (dl-queue's, live, not saved across restarts) needs `download.lanes` in `GuardedQueueAPI`; any new queue action needs an explicit check there, since unlisted actions pass through. `HARBOR_DOWNLOAD_FAIR` is dl-queue's `fair`. Plan: `docs/plan-download-lanes.md`.
- Watch folders are cbz-webp's `Watcher`. `cli.cmd_ui` starts it after restoring saved jobs and stops it first in `close_all`. `HARBOR_WATCH_DELETE_ORIGINAL` is separate from `HARBOR_DELETE_ORIGINAL` and defaults to false; never tie them together. A watch folder that doesn't exist is a note on the page, not a failed start.
- `tests/test_limits_watch.py` starts a real `harbor ui` subprocess with temp files, `HARBOR_ACCOUNTS=false` and a temp `HOME`.

## Saved jobs (`state.py`)

- Never write the API key. Only `auth_mode` and `auth_name` are saved; restore uses the `.env` key or skips the download with a note.
- The shutdown order in `cli.cmd_ui` matters: save, disable the store, then stop the download queue, then the convert queue. `shutdown()` marks running jobs cancelled, and saving after that would drop them.
- Saves are batched: `on_change` only marks the store changed and schedules one save `SAVE_DELAY` later. That save re-checks `enabled` under the store's lock, and setting `enabled = False` cancels it, so nothing writes after shutdown disables the store. The snapshot is taken under the same lock as the write. `save()` (shutdown, restore) writes at once; `flush()` writes now if something changed, for tests that read the file right after a change.
- A job is saved with its owner. The batch delay lets an API add record its owners (`JobOwners.adding`) before the save runs.
- Only queued and running jobs are saved. Restoring removes a download's recorded `.part` first; resuming across restarts is not supported.
- Save with a temp file and `os.replace`, mode 0600. A file that won't parse is moved to `.bad`, never deleted.

## The Chrome extension

- Its ID comes from the `key` in `extension/manifest.json`, so it's the same wherever it's loaded. `harbor/extension.py` holds that ID, and `test_extension.py` recomputes it from the key. The private key was thrown away; it's only needed to pack a `.crx`, which isn't done. Never commit a private key.
- Harbor trusts the extension because of its exact `Origin`, which Chrome sets. Never widen `allowed_origins` to a pattern.
- The extension never handles the API key: it sends `key: ""` and harbor fills in the `.env` key.
- `host_permissions` are `http://localhost/*` and `http://127.0.0.1/*` (any port) and nothing more, and the popup refuses any other harbor address.
- Bump `version` in the manifest when you change the extension. A user reloads it from `chrome://extensions`.
- To test it in a browser, use Playwright's Chromium (`~/.cache/ms-playwright/chromium-*/chrome-linux64/chrome`) with `--load-extension`; branded Chrome ignores that flag. Run it against a throwaway harbor on a free port, never the user's.

## Never touch the user's real files while testing

- Run against temp folders and `helpers.FileServer` on `127.0.0.1` only, never a real URL, folder or API key.
- To try the console, start your own copy on a free port (`bin/harbor ui -p <port>`, with the dependencies on `PYTHONPATH`) and a temp `HARBOR_STATE_FILE`, and stop it by PID when done. Never point a test at the user's state file.
- The user's harbor runs under pm2 as `harbor` on 8765. Don't stop, restart or delete it, and never touch the `grove` pm2 process. After changing harbor, tell the user to run `pm2 restart harbor`.

## Test and lint

```bash
pip install --target .deps .        # once, or after bumping a pin; .deps is git-ignored
PYTHONPATH=.deps python3 -m unittest discover -s tests
ruff check . && ruff format --check .
(cd web && npm ci && npm run build && npm test) # after changing web/; commit harbor/ui/app.js with it
```

To test against local checkouts of the two tools instead of the pinned tags: `pip install --target .deps ../cbz-webp ../dl-queue`.

`SharedCodeInStepTests` compares the code cbz-webp and dl-queue share by copy: `BaseQueue`, the generic server part of `web.py`, and `normalize_path`. If it fails after a bump, the two tools have drifted. Fix them there, not here.

## Rules for the code

- **No dependencies besides the tools and `cryptography`** (and Pillow through cbz-webp). `cryptography` is only for saved site keys (`sitekeys.py`), pinned in `pyproject.toml`, and checked by `missing_dependencies`. Standard library otherwise. The page has no CDN and makes no external requests: it is hand-written JS plus the Svelte part compiled from `web/`, whose npm packages are build-time only.
- **Python 3.10+.** CI tests 3.10 through 3.14.
- **The console stays local and guarded.** The guards live in the shared `serve` from cbz-webp. Don't add a handler here; add an action to an API object in the right tool instead.
- **Reaching harbor from other devices** goes through `config.check_reach`, which `cli.cmd_ui` and `harbor doctor` both run: anything but a loopback `HARBOR_HOST`, or `HARBOR_TRUST_PROXY`, needs HTTPS (harbor's own certificate, or a proxy on this machine), `HARBOR_SECURE_COOKIE`, accounts, and `HARBOR_ALLOWED_HOSTS`. Never weaken a rule there without the user asking; add a case to `tests/test_reach.py` for any change. The shared server only trusts `X-Forwarded-*` from loopback connections. The Chrome extension stays on localhost: with harbor's own HTTPS, `HARBOR_LOCAL_PORT` opens a second, plain-HTTP server on 127.0.0.1 only (`server.local_server`, same APIs and checks, started and stopped by `cli.cmd_ui`). It never binds anything but 127.0.0.1. Test HTTPS against a throwaway certificate made with `openssl` in a temp folder, never the user's.
- **The page must work offline and in dark mode.** Every second Svelte updates only what changed, so a form someone is typing in is never redrawn; keep it that way (no `{@html}` of polled data, no re-keying a list on every poll).
- **To change the logo**, edit `assets/logo.svg`, then replace the inline `<svg>` in the page's `<h1>` (`harbor/ui/shell.html`) and the favicon `href` (URL-encoded) with it. `LogoTests` fails until all three match.

## Releasing

1. Set `__version__` in `harbor/__init__.py`.
2. Move the `## Unreleased` notes in `CHANGELOG.md` under a new `## <version>` heading, and name the cbz-webp and dl-queue versions it pins.
3. Commit, push to `main`, wait for CI to pass.
4. `git tag v<version> && git push origin v<version>`.

`release.yml` checks the tag against `__version__` and the CHANGELOG, runs CI, builds the wheel and publishes a GitHub release. The repo is private, so the release is visible only to people with access. Tag only when the user asks for a release.
