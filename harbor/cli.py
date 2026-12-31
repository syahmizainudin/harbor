"""Command line: ``harbor ui`` starts the console; ``harbor user ...`` manages accounts;
``harbor backup`` and ``harbor doctor`` back up and check its files."""

from __future__ import annotations

import argparse
import getpass
import os
import signal
import sqlite3
import sys
import threading
import webbrowser
from pathlib import Path

from . import __version__
from .accounts import Accounts, default_accounts_db, register_modules
from .app import missing_dependencies, serve_modules
from .config import (
    ConfigError,
    check_reach,
    host_list,
    load_settings,
    path_setting,
    reaches_others,
    watch_list,
)
from .events import Events
from .history import History, default_history_db
from .module import (
    ORIGINS,
    Core,
    StartError,
    builtin,
    load_extra,
    loaded,
    off_after_keys,
    open_all,
    start_all,
    stop_all,
)
from .perms import JobOwners
from .sitekeys import SiteKeys, Vault, key_file
from .state import QueueStore, default_state_file


def _quality(v: str) -> int:
    q = int(v)
    if not 1 <= q <= 100:
        raise argparse.ArgumentTypeError("quality must be 1-100")
    return q


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="harbor",
        description="Download files and convert .zip/.cbz archives to WebP .cbz, from one local web page.",
    )
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser(
        "ui",
        help="start the local web console",
        description="Flags override environment variables, which override the .env file. "
        "Without --env-file, harbor reads $HARBOR_ENV_FILE, ./.env or ~/.config/harbor/.env if present.",
    )
    # Defaults are None so a flag that wasn't given doesn't override the .env file.
    u.add_argument("--env-file", help="settings file to read (default: see above)")
    u.add_argument("-p", "--port", type=int, help="port on 127.0.0.1 (default 8765)")
    u.add_argument("-q", "--quality", type=_quality, help="default WebP quality 1-100 (default 80)")
    u.add_argument("-j", "--jobs", type=int, help="archives converted at the same time (default 1)")
    u.add_argument(
        "-t",
        "--threads",
        type=int,
        help=f"image-encoding threads for all conversions (default {os.cpu_count()})",
    )
    u.add_argument("-d", "--downloads", type=int, help="downloads at the same time (default 2)")
    u.add_argument("--open", action="store_true", help="open the console in a browser")

    us = sub.add_parser("user", help="manage accounts (who can sign in to the console)")
    us.add_argument("--env-file", help="settings file to read, for HARBOR_ACCOUNTS_DB")
    usub = us.add_subparsers(dest="user_cmd", required=True)
    a = usub.add_parser("add", help="add an account (asks for its password)")
    a.add_argument("name")
    a.add_argument("--admin", action="store_true", help="make it an admin (the Admin role)")
    a.add_argument("--role", help="its role (default Member; see `harbor user roles`)")
    a.add_argument("--password-stdin", action="store_true", help="read the password from standard input")
    pw = usub.add_parser("passwd", help="set an account's password (signs it out everywhere)")
    pw.add_argument("name")
    pw.add_argument("--password-stdin", action="store_true", help="read the password from standard input")
    usub.add_parser("list", help="list accounts")
    usub.add_parser("roles", help="list roles and their permissions")
    r = usub.add_parser("role", help="give an account another role")
    r.add_argument("name")
    r.add_argument("role")
    for cmd, text in (
        ("disable", "stop an account signing in (ends its sessions and tokens)"),
        ("enable", "let a disabled account sign in again"),
        ("remove", "delete an account; its reading progress stays in the library database"),
    ):
        usub.add_parser(cmd, help=text).add_argument("name")
    b = sub.add_parser(
        "backup",
        help="copy harbor's databases and saved jobs to a new backup folder (safe while harbor runs)",
    )
    b.add_argument("--env-file", help="settings file to read, for where the databases are")
    b.add_argument(
        "--to", metavar="DIR", help="where to make backups (default ~/.local/share/harbor/backups)"
    )
    b.add_argument(
        "--keep", type=int, default=7, help="newest backups to keep in that folder; 0 keeps all (default 7)"
    )
    b.add_argument(
        "--with-secrets",
        action="store_true",
        help="also copy secret.key, which unlocks saved site keys (keep such backups private)",
    )
    d = sub.add_parser("doctor", help="check settings, dependencies, databases and folders (changes nothing)")
    d.add_argument("--env-file", help="settings file to read")
    return ap


def cmd_backup(args) -> int:
    from .maint import backup

    try:
        if args.keep < 0:
            raise ConfigError("--keep must be 0 or more")
        folder, done = backup(
            load_settings({}, args.env_file), Path(args.to) if args.to else None, args.keep, args.with_secrets
        )
    except (ConfigError, OSError, sqlite3.Error) as e:
        print(f"harbor: {e}", file=sys.stderr)
        return 2
    for line in done:
        print(line)
    print(f"Backed up {len(done)} file(s) to {folder}" if done else f"Nothing to back up yet; made {folder}")
    return 0


def cmd_doctor(args) -> int:
    from .maint import FAIL, doctor

    try:
        settings = load_settings({}, args.env_file)
    except (ConfigError, OSError) as e:
        print(f"FAIL  settings: {e}")
        return 1
    results = doctor(settings)
    for level, message in results:
        print(f"{level:<4}  {message}")
    failed = sum(level == FAIL for level, _ in results)
    print(f"\n{failed} problem(s) found." if failed else "\nNo problems found.")
    return 1 if failed else 0


def _read_password(from_stdin: bool) -> str:
    if from_stdin:
        return sys.stdin.readline().rstrip("\n")
    first = getpass.getpass("Password: ")
    if getpass.getpass("Again: ") != first:
        raise ValueError("the passwords don't match")
    return first


CLI = "command line"  # the audit log's actor for `harbor user ...`


def cmd_user(args) -> int:
    try:
        settings = load_settings({}, args.env_file)
        accounts = Accounts(
            path_setting(settings.accounts_db, default_accounts_db()), audit_days=settings.audit_days
        )
    except (ConfigError, OSError, sqlite3.Error) as e:
        print(f"harbor: {e}", file=sys.stderr)
        return 2
    try:
        c = args.user_cmd
        if c == "add":
            first = accounts.count() == 0
            if args.role:
                accounts.role(args.role)  # unknown role: fail before asking for a password
            password = _read_password(args.password_stdin)
            user = accounts.add(args.name, password, admin=args.admin, role=args.role)
            accounts.audit("user added", user["name"], f"role {user['role']}", actor=CLI)
            print(f"Added {user['name']} ({user['role']}).")
            if first and not user["admin"]:
                print("Note: no admin yet. Add one with --admin to manage users later.")
        elif c == "passwd":
            accounts.get(args.name)
            accounts.set_password(args.name, _read_password(args.password_stdin))
            accounts.audit("password reset", args.name, "signed out everywhere", actor=CLI)
            print(f"Password changed for {args.name}; signed out everywhere.")
        elif c == "list":
            for u in accounts.users():
                print(f"{u['name']}  ({u['role']}{', disabled' if u['disabled'] else ''})")
            if not accounts.count():
                print("No accounts yet: harbor user add NAME --admin")
        elif c == "roles":
            for r in accounts.roles():
                perms = "every permission" if r["locked"] else ", ".join(r["perms"]) or "nothing"
                print(f"{r['name']}  ({r['members']} member(s)): {perms}")
        elif c == "role":
            before = accounts.get(args.name)["role"]
            user = accounts.set_role(args.name, args.role)
            accounts.audit("role given", user["name"], f"{before} → {user['role']}", actor=CLI)
            print(f"{user['name']} is now {user['role']}.")
        elif c in ("disable", "enable"):
            accounts.set_disabled(args.name, c == "disable")
            accounts.audit(f"user {c}d", args.name, actor=CLI)
            print(f"{args.name} {'disabled' if c == 'disable' else 'enabled'}.")
        elif c == "remove":
            accounts.remove(args.name)
            accounts.audit("user removed", args.name, actor=CLI)
            print(f"Removed {args.name}.")
    except (ValueError, KeyError) as e:
        print(f"harbor: {str(e).strip(chr(39) + chr(34))}", file=sys.stderr)
        return 2
    finally:
        accounts.close()
    return 0


def _ui_settings(args):
    """The settings ``harbor ui`` starts with and the third-party modules they name, or None once
    it has said why harbor can't start with them."""
    flags = {k: getattr(args, k) for k in ("port", "quality", "jobs", "threads", "downloads")}
    try:
        for k in ("jobs", "threads", "downloads"):
            if flags[k] is not None and flags[k] < 1:
                raise ConfigError(f"--{k} must be at least 1")
        settings = load_settings(flags, args.env_file)
    except (ConfigError, OSError) as e:
        print(f"harbor: {e}", file=sys.stderr)
        return None
    try:
        extras = load_extra(settings)  # HARBOR_MODULES_EXTRA: imported only when named there
    except ConfigError as e:
        print(f"harbor: {e}", file=sys.stderr)
        return None
    if extras:
        register_modules(extras)
        for m in extras:
            print(
                f"harbor: third-party module {m.name} {m.version} from {ORIGINS[m.name]}"
                " (runs with full access)",
                flush=True,
            )
    problems = check_reach(settings)
    if problems:
        for problem in problems:
            print(f"harbor: {problem}", file=sys.stderr)
        print('harbor: not started; see README, "Reading from other devices".', file=sys.stderr)
        return None
    return settings, extras


def _apply_saved_settings(settings, accounts: Accounts) -> None:
    """Before anything uses them: settings saved on the Admin page (not those set in .env)."""
    from .livesettings import apply_saved

    if used := apply_saved(settings, accounts.saved_settings()):
        accounts.session_seconds = settings.session_days * 86400
        accounts.audit_days = settings.audit_days
        print(f"harbor: settings from the Admin page: {', '.join(used)}", flush=True)


def _reach_note(settings) -> str | None:
    """The start-up line naming how other devices reach harbor; None when only this computer can."""
    if not reaches_others(settings):
        return None
    names = ", ".join(host_list(settings))
    return f"reachable from other devices as {names} (listening on {settings.host})"


def _audit_unpacked(accounts: Accounts, owners: JobOwners):
    """``games.unpacked``: a download unpacked into Games is audited like an unpack from the Games
    page, with the download's owner as the actor."""

    def games_unpacked(job, zip_path, game) -> None:
        uid = owners.get_settled("download", job.id)
        actor = next((u for u in accounts.users() if u["id"] == uid), None)
        accounts.audit("games unpacked", game.get("folder", ""), f"from {zip_path} (a download)", actor=actor)

    return games_unpacked


def cmd_ui(args) -> int:
    missing = missing_dependencies()
    if missing:
        print(
            f"harbor: the installed dependencies are too old (missing {', '.join(missing)}). "
            "Reinstall them (pip install --target .deps .) and start again.",
            file=sys.stderr,
        )
        return 2
    given = _ui_settings(args)
    if given is None:
        return 2
    settings, extras = given

    notes: list[str] = []  # restore notes, shown on the page
    accounts = site_keys = None
    if settings.accounts:
        try:
            accounts = Accounts(
                path_setting(settings.accounts_db, default_accounts_db()),
                settings.session_days,
                settings.secure_cookie,
                settings.audit_days,
            )
        except (OSError, sqlite3.Error) as e:
            print(f"harbor: cannot open the accounts database: {e}", file=sys.stderr)
            return 2
        _apply_saved_settings(settings, accounts)
        site_keys = SiteKeys(
            accounts, Vault(key_file(path_setting(settings.accounts_db, default_accounts_db())))
        )
    store = QueueStore(path_setting(settings.state_file, default_state_file()))
    owners = JobOwners()  # who queued each job, shared by the hand-off, the saved state and the API
    try:
        history = History(
            path_setting(settings.history_db, default_history_db()), settings.history_days, owners
        )
    except (OSError, sqlite3.Error) as e:
        print(f"harbor: cannot open the history database: {e}", file=sys.stderr)
        if accounts:
            accounts.close()
        return 2

    def changed(job) -> None:
        store.on_change(job)
        history.on_change(job)

    core = Core(settings, Events(), owners, accounts, history, site_keys, store, notes, on_change=changed)
    if accounts is not None:
        core.events.on("games.unpacked", 0, _audit_unpacked(accounts, owners), "harbor")
        if accounts.first_admin() is None:
            print("harbor: no admin account yet. Run: harbor user add NAME --admin", flush=True)
    modules = loaded(settings) + extras
    if not modules:
        print(
            "harbor: every module is off (HARBOR_CONVERT, _DOWNLOAD, _LIBRARY, _GAMES); nothing to serve",
            file=sys.stderr,
        )
        history.close()
        if accounts:
            accounts.close()
        return 2
    for m in builtin():
        if m not in modules:
            print(f"harbor: {m.label} is off (HARBOR_{(m.setting or m.name).upper()})", flush=True)
    if watch_list(settings) and not settings.convert:
        notes.append("Not watching folders: Convert is off (HARBOR_CONVERT)")
    if accounts is not None:
        for label, role, perms in accounts.grant_new_modules(modules):  # once, on a module's first load
            print(f"harbor: {label} gave the {role} role: {', '.join(perms)}", flush=True)
    try:
        opened = open_all(core, modules)
    except StartError as e:
        for line in e.lines:
            print(line, file=sys.stderr)  # the core and opened modules are stopped already
        if accounts:
            accounts.close()
        return 2
    queue = {name: getattr(core.states.get(name), "queue", None) for name in ("convert", "download")}
    store.attach(queue["convert"], queue["download"], owners)  # None for a module that is off
    store.off = off_after_keys(settings)

    def close_all(save: bool) -> None:
        """Stop everything in order (``module.stop_all``). ``save=False`` keeps the last run's saved jobs."""
        stop_all(core, opened, save)

    try:
        server = serve_modules(settings.port, core, opened)
    except (OSError, ValueError) as e:  # ssl.SSLError is an OSError: a bad certificate or key
        print(f"harbor: cannot listen on {settings.host}:{settings.port}: {e}", file=sys.stderr)
        close_all(save=False)  # keep the saved jobs for the next start
        if accounts:
            accounts.close()
        return 2
    saved = store.restore(settings.api_key) if settings.restore else store.discard()
    notes[:0] = saved  # before the start-up notes
    start_all(core, opened)  # library scan, watch folders: after restoring saved jobs
    for note in notes:
        print(f"harbor: {note}", flush=True)
    url = f"http{'s' if settings.tls_cert else ''}://127.0.0.1:{settings.port}/"
    if reach := _reach_note(settings):
        print(f"harbor: {reach}", flush=True)
    local = getattr(server, "local_server", None)
    if local is not None:
        threading.Thread(target=local.serve_forever, name="local-http", daemon=True).start()
        print(
            f"harbor: for this computer and the Chrome extension: http://127.0.0.1:{settings.local_port}/",
            flush=True,
        )
    print(f"harbor console: {url}  (Ctrl+C to stop; running jobs are cancelled, originals kept)", flush=True)
    if settings.source:
        secret = settings.api_key or settings.video_tmdb_key
        print(f"settings from {settings.source}{' (includes an API key)' if secret else ''}", flush=True)

    def stop(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping…", flush=True)
    finally:
        server.server_close()
        if local is not None:
            local.shutdown()
            local.server_close()
        close_all(save=True)
        if accounts:
            accounts.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    commands = {"user": cmd_user, "backup": cmd_backup, "doctor": cmd_doctor}
    return commands.get(args.cmd, cmd_ui)(args)


if __name__ == "__main__":
    sys.exit(main())
