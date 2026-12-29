# Writing a harbor module

A module adds a feature to harbor from another Python package. Harbor loads it only when its name is in `HARBOR_MODULES_EXTRA` in `.env`. This file is the contract between harbor and such a module: module interface version **1** (`harbor.module.INTERFACE`). A change that breaks it bumps the number, and harbor then refuses modules written for another one.

> **A module runs inside harbor with full access**: accounts, saved site keys, the API key and every file harbor can reach. The allow list is the only protection. Only list a package you trust as much as harbor itself.

## Loading it

```ini
HARBOR_MODULES_EXTRA=harbor_notes            # imports harbor_notes and takes its MODULE
HARBOR_MODULES_EXTRA=pkg.notes:NOTES_MODULE  # another attribute name
HARBOR_NOTES_LIMIT=25                        # the module's own setting (see options)
```

The package must be importable by harbor's Python (installed next to harbor's dependencies, or on its path). At start-up harbor prints each one it loaded with the file it came from, and `harbor doctor` lists them. If a listed module fails to import or breaks a rule below, harbor doesn't start and says which module and why.

## The declaration

The package exposes one `harbor.module.Module`:

```python
from harbor.module import Module

MODULE = Module(
    "notes",  # its name: lowercase letters, digits and _, not one of harbor's
    "Notes",  # the label on its tab
    version="1.2",
    permissions=(("notes.read", "Read notes"), ("notes.write", "Write notes")),
    grants={"Member": ("notes.read",)},  # given once, the first time it loads
    options={"limit": (lambda value, var: int(value), 10)},  # HARBOR_NOTES_LIMIT, default 10
    databases=lambda settings: {"notes": path},  # backed up by `harbor backup`
    open=open_notes,  # (core) -> state; raise harbor.module.StartError to stop start-up
    apis=lambda core, state: {"/api/notes/": NotesAPI(state)},
    pages=lambda: {"/notes": PAGE_HTML},
    tab="/notes",  # a sidebar tab that frames this page
    tab_perm="notes.read",  # who sees the tab (None: anyone signed in)
    start=start_notes,  # (core, state), once the server is up
    stops=((85, close_notes),),  # (position, (core, state) -> None)
)
```

### What it may use

- `core.settings.extra[<name>]`: its options, checked with its own converters.
- `core.events`: subscribe with `core.events.on(event, priority, handler, name)`, or emit its own events. Two handlers never share a priority on one event; a clash stops start-up. The events harbor emits are listed in `docs/plan-modules.md` ("Events").
- `core.accounts` (None without accounts), `core.owners`, `core.history`, `core.notes` (lines shown on the page).
- In an API, `cbzwebp.web.current_user()` names the signed-in user (None without accounts), and `harbor.perms.can(permission)` checks a permission.

### Rules harbor checks at start-up

- Its name is new: not a built-in module's (`convert`, `download`, `library`, `games`, `video`), not one of harbor's paths (`api`, `admin`, `account`, `login`, `home`, `harbor`, `history`, `state`, `dirs`), and not another listed module's.
- Its database labels are its name or start with `<name>.`, so it can't stand in for one of harbor's files in a backup.
- If its `open` raises (a bug, or an event priority that's taken), harbor stops starting cleanly and names the module. If a `stop` raises, harbor says so and goes on shutting down.
- Its permissions start with `<name>.`. `grants`, `dir_perms` and `tab_perm` name only its own permissions.
- It serves only under its name: APIs under `/api/<name>/`, pages at `/<name>` or `/<name>/...`, and its tab frames one of those pages.
- Its settings are its `options`, read from `HARBOR_<NAME>_<KEY>`. It doesn't own harbor's settings and adds no Settings tab rows. A `HARBOR_` name in `.env` that neither harbor nor a listed module knows still stops start-up.
- It adds no part to harbor's own page (it has a framed tab instead) and no Admin page part (not offered yet).
- `after_keys` (what a download's `after` may ask of it) start with its name.

### What harbor does for it

- Every page and API needs a signed-in user when accounts are on; guests reach none of a module's paths, and a signed-out visitor's `/api/state` gets nothing from its `state()`. The shared server's guards (Host, Origin, JSON-only POST) apply as for harbor's own APIs. The permission checks inside its API are its own.
- Its permissions show on the Admin page's roles matrix while it's loaded. Taken off the allow list, roles keep them, harbor ignores them, and they come back when it's listed again.
- Its databases are in `harbor backup`, and its `stops` run at shutdown at their position among harbor's own (`harbor.module.STOP_*`; the built-in modules use 10 to 90).
