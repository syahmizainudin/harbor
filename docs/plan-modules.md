# Plan: harbor as a core with modules

Status: plan written and decisions settled 2026-12-03 (see "Decisions"). Nothing built yet.

## What was asked

- Turn harbor into a small core that loads features as modules (Convert, Download, Library, Games and later ones), so a feature can be added or left out without changing the core.
- Call them **modules** in the code; "extension" already means the Chrome extension.
- The core keeps the shared server and its guards, sign-in and permission checks, settings validation, the page shell, history, the audit log, backup and doctor.
- A module declares its API, its tab or page, its settings, its permissions, its part of `/api/state`, and its start-up and shutdown steps.
- This comes before "User management as a module" (which depends on it) and before the Node front-end build (which will compile one page file per module).

## Where it lives

Only harbor changes. The modules are harbor's glue around the tools (cbz-webp, dl-queue, cbz-shelf, rpgm-shelf). The rule in `AGENTS.md` still holds: queue, file, library and game logic stays in the tools. A request still takes the path in `docs/design.md`, "A request's path". The modules only decide which API objects and pages are in the table at step 5.

- `harbor/module.py`: the `Module` declaration, the `Core` handed to each module, the loader, the start and stop order.
- `harbor/modules/convert.py`, `download.py`, `library.py`, `games.py`: today's glue, moved out of `app.py` and `cli.py`.
- `harbor/events.py`: the events modules publish and subscribe to, which is how two modules connect (decision 2).
- The core stays in `app.py` (`serve_harbor` reduced to the shared APIs), `cli.py`, `config.py`, `accounts.py`, `perms.py`, `admin.py`, `history.py`, `state.py`, `maint.py`, `page.py`.

## Today's coupling

The plan has to cover each of these. They are all in the code today.

**Start-up order** in `cli.cmd_ui`:

1. Settings, `check_reach`
2. Library database (always opened, even if nobody uses the tab)
3. Accounts, `apply_saved`, site keys
4. `QueueStore`, `JobOwners`, `History`
5. `build`: the convert queue, then the download queue with `on_saved` (the hand-off) and `check_after`
6. `dq.auth_for` (site keys), `store.attach`
7. Download lanes; pre-accounts library data handed to the first admin
8. Games database and `GameServer` (games port)
9. `serve_harbor` (and the local HTTP listener)
10. Library scan, `store.restore`, the watch-folder `Watcher`

**Shutdown order** in `close_all`: `Watcher`, save the store, disable store and history, download queue, convert queue, history, library, games. This is not the reverse of start-up, so each module needs its own stop position, not just "reverse order".

**Links between features** (in `app.py` and `cli.py`):

| Link | Today |
|---|---|
| Download → Convert | `make_on_saved` queues the conversion and carries the owner over |
| Download → Games | `make_on_saved` (before the archive check), `games_of`, `on_unpacked`, audit `games unpacked` |
| Download kept → Library | `make_library_file_hook` |
| Convert finished → Library | `make_library_hook` (`on_convert_change`) |
| Library → Download | `LibraryCheckDownloadAPI` wraps `/api/download/` (the in-library warning) |
| `after` validation | `check_after` knows about convert options and games folders |
| Restores | `QueueStore` restores `after.games` and drops it when the folder is gone |
| Admin | `AdminAPI(accounts, library, download_queue, live)` (library access, lanes, settings) |
| Settings tab | `LiveSettings` changes convert defaults and the download queue while running |
| Watch folders | cbz-webp's `Watcher` adds to the convert queue |

**Lists that name every feature:**

- `page.PARTS` (tabs) and `test_page_and_merged_state` (the `/api/state` keys)
- `config.VARS` and the `Settings` fields, `.env.example`
- `livesettings.EDITABLE` and `READ_ONLY`
- `accounts.PERMISSIONS`, and the migrations that grant them to roles (11: `games.play` to Member)
- `perms.guest_may` and `HarborSignIn.allows` (paths)
- `maint`: the databases for `backup` and `doctor`, and each tool's `MIGRATIONS`
- The Chrome extension's `afterFor` (Convert, Add to Games)

## What a module declares

One object per module:

```python
Module(
    name="games",                 # also its setting HARBOR_GAMES (decision 3)
    interface=1,                  # the module interface version it was written for (decision 1)
    label="Games",
    subscribe={"download.saved": (10, unpack_game)},   # event: (priority, handler); see "Events"
    settings=("games_port", "games_db", "games_scan"),   # names in config.VARS it owns
    editable={},                  # its rows for livesettings.EDITABLE / READ_ONLY
    permissions=[("games.play", "Play games (own saves)"),
                 ("games.manage", "Manage game folders and scans")],
    grants={"Member": ["games.play"]},   # given once, the first time the module loads
    databases={"games": games_db_path},  # for backup and doctor, with the tool's MIGRATIONS
    part="games",                 # harbor/ui/games.html, or None
    pages={"/games": GAMES_HTML},
    guest_paths=(),               # added to perms.guest_may (none for games)
    dir_perms=(),                 # perms that open /api/dirs (HarborSignIn.allows): Convert, Download, Library
    admin={},                     # actions added to /api/admin/ (Download: lane-set, lane-remove; Library: library-access)
    open=open_games,              # (core) -> state: opens databases, starts servers
    apis=games_apis,              # (core, state) -> {"/api/games/": api}
    start=start_games,            # after the server is up: scans, restores
    stop=stop_games, stop_at=80,  # shutdown position (today's order: watcher 10 ... games 80)
)
```

`Core` holds what every module may use: `settings`, `accounts` (or None), `owners`, `history`, `notes`, `audit(...)`, `can`, and `events`. A module never reaches into another module's objects; it only sees what arrives in an event.

## Events

Modules connect only through events (decision 2). `Core.events` has three kinds:

- **notify**: every subscriber runs, in priority order (`convert.changed`, `file.kept`).
- **claim**: subscribers run in priority order until one returns True; the rest are skipped. This is how a download goes to Games *instead of* Convert (`download.saved`).
- **collect**: every subscriber returns a dict, merged into one answer (`download.check_after`, `download.added`).

Rules every subscriber follows:

1. It runs on the emitting thread (a download or convert worker), so it never waits on another worker. Slow work goes to its own thread.
2. An exception is logged with the module's name and counts as "not claimed" or "nothing to add". It never stops the emitter or the other subscribers. A claim handler that fails after claiming puts its own note on the job row, as today (`saved; not added to Games: ...`).
3. Priorities are numbers declared by the module. All of them are listed in one table, below, and `tests/test_modules.py` pins that table, so the order stays readable in one place.
4. An event's payload carries the job's owner (`owners.get_settled`), so a subscriber never looks it up through another module.

Today's links as events:

| Event | Kind | Emitted by | Subscribers (priority) |
|---|---|---|---|
| `download.saved(job, path)` | claim | Download | Games (10: `after.games`), Convert (20: an archive with `after.convert`) |
| `file.kept(path, owner)` | notify | Download, when `download.saved` is unclaimed | Library (10: index it if it's in a library folder) |
| `convert.changed(job, owner)` | notify | Convert | Library (10: index a finished conversion) |
| `download.check_after(after, user)` | collect | Download, on add and on restore | Games (10: `games`), Convert (20: `convert`, `quality`, `delete_original`, `method`). A key no loaded module claims is refused, and on restore dropped with a note |
| `download.added(urls, user)` | collect | Download, after an add | Library (`in_library`) |
| `games.unpacked(job, zip, game, owner)` | notify | Games | the core's audit (`games unpacked`) |

`download.check_after` keeps today's two cross-module rules:

- It runs in the same priority order as `download.saved`, and the payload carries the request user and their permissions. Each handler checks the permissions for its own keys and raises 403, so the first refusal wins: `after.games` without `games.manage` is refused before the convert checks, as today. `GuardedQueueAPI` stops naming `convert`, `delete_original` or `games.manage` for `after`.
- Answers are merged in priority order, and an earlier subscriber's keys win. Games answers `convert: false, delete_original: false` when `games` is set, so a game zip is never converted or deleted, whatever the client sent.

History and saved jobs are the core's and stay direct calls, not events. Admin actions and settings come from the module's declaration, under today's URLs so the Admin tab doesn't change:

- `Module.admin` actions are added to `AdminAPI` at `/api/admin/`. The core's wrapper still checks the permission, applies the no-escalation rule and writes the audit line. Download contributes `lane-set` and `lane-remove` (`lane-pause` stays in `GuardedQueueAPI`), Library contributes `library-access`.
- `Module.editable` rows come with an `apply(name, value)` for "now" settings, which `LiveSettings._apply` calls instead of reaching into the queues.
- `Module.dir_perms` replaces the permission names in `HarborSignIn.allows`' `/api/dirs` rule.

## Permissions and data when a module is left out

- `accounts.PERMISSIONS` becomes the core's permissions plus those of the loaded modules. The Admin roles matrix shows only those.
- **First load grants.** A module's `grants` are applied once, the first time harbor starts with that module, recorded in a new `module_seen` table (one migration). The migration marks the four existing modules as seen, so nothing is granted twice. (Migration 11 did this by hand for `games.play`.)
- **Leaving a module out never deletes anything.** Its permissions stay in roles' `perms_json`, its database stays on disk, its saved settings stay in `settings`. Turned back on, it comes back as it was. `harbor doctor` notes a database that belongs to a module that's off.
- A permission that no loaded module declares is never granted by any check. The permission checks stay in the core (`GuardedQueueAPI`, `can`, `allows`), so user management can move out later through `current_user()` and `can(permission)` alone.

## Phases

### Phase 1: the four features become modules, nothing changes for the user

- `module.py` with `Module`, `Core`, the loader and the order. The four modules hold today's code, moved rather than rewritten.
- `events.py`, and `cmd_ui` and `serve_harbor` loop over the modules instead of naming them. The links in "Today's coupling" become the events above, or move into the module that owns both ends (watch folders into Convert, lanes into Download); `make_on_saved`, `make_library_hook`, `make_library_file_hook`, `LibraryCheckDownloadAPI` and `check_after` go away as named functions.
- `config.VARS`, `EDITABLE`, `PERMISSIONS`, `guest_may` and `maint`'s database list are gathered from the modules. The `Settings` fields stay where they are: the dataclass already holds them, and splitting it is not needed to load or leave out a module.
- **Gate:** with every module on, the page is byte for byte the same (a test compares `page.build()` output before and after), every existing test passes unchanged, and `/api/state` has the same keys.
- New tests (`tests/test_modules.py`): with a module left out, its tab, API prefix, `/api/state` keys, settings, permissions and databases are absent, and the start and stop order holds. With Games off it behaves as `HARBOR_GAMES=false` does today.

### Phase 2: Convert, Download and Library can be left out

- Settings to turn each one off (decision 3). Games already can be.
- The page is still built once, with every built-in part in it (`page.build` runs at import, before settings are read). `/api/state` gains `harbor.modules`, the loaded module names. `applyPerms` hides a missing module's tab, as `games_can` hides Games today, and the Download tab's **Then** choice offers only Convert or Add to Games when that module is loaded. Not chosen: building a page per configuration, which would drop the single `UI_HTML` and complicate the Node build. `check_after` refuses an `after` that names a missing module.
- The Library database is opened only when the Library module is on.
- The extension's `afterFor` reads which modules are on from `/api/state` (`harbor.modules`).
- Bump the extension `version`.

### Phase 3: modules from other packages

- `HARBOR_MODULES_EXTRA=package.module:NAME,...` is the allow list. Settings load in two passes: the core's settings first (`HARBOR_MODULES_EXTRA` among them), then the allow-listed modules are imported and their `HARBOR_<NAME>_*` settings validated with their own validators. Until then an unknown `HARBOR_` name still stops start-up. Their values go in `Settings.extra[name]`, not in dataclass fields. Nothing is found by scanning or by entry points; a package that isn't named isn't loaded. A name that won't import, or whose `interface` differs from harbor's, stops start-up with the name and the reason.
- A third-party module may not reuse a core or loaded module's name, API prefix, page path, event priority slot or setting. Its settings must be `HARBOR_<NAME>_*`, its permissions `<name>.*`. The loader refuses a clash at start.
- Its tab frames its own page (as Library and Games do). It never adds a part to harbor's own page, so `page.build` and the byte-identical gate cover only harbor's modules.
- It gets the same `Core` as harbor's modules, which means full access inside the process. The allow list is the only protection, and `README.md` and `.env.example` say so in those words.
- `harbor doctor` lists every loaded module: name, version, where it was imported from, and whether it is harbor's or third-party. Start-up prints the third-party ones.
- `docs/modules.md`: the interface (`Module` fields, `Core`, the events and their payloads) as a versioned contract. A change that breaks it bumps `interface`.
- Tests load a module from a temp package on `sys.path`: allowed, not allowed, wrong interface, each kind of clash.

## Decisions (settled 2026-12-03)

1. **Modules from other packages are allowed**, named in an explicit allow list (`HARBOR_MODULES_EXTRA`), with an interface version check (phase 3). Not chosen: only modules shipped in harbor.
2. **Modules connect through core events** (`download.saved`, `convert.changed`, ...), with the rules in "Events". Not chosen: explicit links in the core. The claim order and priorities that made links attractive are kept readable by the pinned priority table.
3. **One setting per module, `HARBOR_<NAME>=true|false`**, default on and declared by the module. `HARBOR_GAMES` already works this way. Not chosen: one `HARBOR_MODULES` list.
4. **All four can be left out** (phase 2), so for example a harbor that is only a library reader is possible. Not chosen: Convert and Download staying in the core.

## What the next items need from this

- **User management as a module:** the core keeps `current_user()`, `can(permission)`, `guest_may` and `check_reach`. `check_reach` must refuse remote access when no sign-in module is loaded. The first-load grants above are the same mechanism a users module would use for its own permissions.
- **Node front-end build:** it consumes `harbor/ui/<part>.html` per module, as today. `Module.part` is the only place it has to look. Third-party modules frame their own pages, so the build never sees them.
