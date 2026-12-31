"""``harbor backup`` and ``harbor doctor``.

``backup`` copies harbor's databases with SQLite's online backup API (safe while harbor runs) and
the saved-jobs file, into a new timestamped folder. It only reads the live files, and only ever
deletes its own older backup folders (named like ``20261119-021800``) beyond ``keep``.

``doctor`` only reads: it opens the databases read-only (so it never runs a migration), and
checks settings, file modes, dependency versions, library folders and the port.
"""

from __future__ import annotations

import http.client
import json
import os
import re
import shutil
import socket
import sqlite3
import stat
import time
from pathlib import Path

from .config import (
    ConfigError,
    Settings,
    also_list,
    check_reach,
    extra_entries,
    host_list,
    path_setting,
    reaches_others,
    xdg_path,
)
from .space import given

BACKUP_NAME = re.compile(r"^\d{8}-\d{6}$")
PINNED = {
    "cbz-webp": "cbzwebp",
    "dl-queue": "dlqueue",
    "cbz-shelf": "cbzshelf",
    "rpgm-shelf": "rpgmshelf",
    "video-shelf": "videoshelf",
}


def data_files(settings: Settings, extras=()) -> dict[str, Path]:
    """harbor's databases and saved-jobs file, by label, as the settings place them: the core's and
    every module's, on or off (a module that is off keeps its data), and ``extras``' (third-party
    modules from ``HARBOR_MODULES_EXTRA``)."""
    from .accounts import default_accounts_db
    from .history import default_history_db
    from .module import builtin
    from .state import default_state_file

    files = {
        "accounts": path_setting(settings.accounts_db, default_accounts_db()),
        "history": path_setting(settings.history_db, default_history_db()),
    }
    for m in builtin() + tuple(extras):
        if m.databases:
            files.update(m.databases(settings))
    files["saved jobs"] = path_setting(settings.state_file, default_state_file())
    return files


def default_backup_dir() -> Path:
    return xdg_path("XDG_DATA_HOME", "harbor", "backups")


def backup(
    settings: Settings, dest: Path | None = None, keep: int = 7, with_secrets: bool = False
) -> tuple[Path, list[str]]:
    """Copy the files into ``dest/<timestamp>/``. Returns the folder and what was copied.
    ``secret.key`` (it unlocks saved site keys) only ``with_secrets``: without it, the saved keys in
    the accounts copy can't be read."""
    root = Path(dest).expanduser() if dest else default_backup_dir()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    folder = root / time.strftime("%Y%m%d-%H%M%S")
    while folder.exists():  # two backups in one second
        time.sleep(1)
        folder = root / time.strftime("%Y%m%d-%H%M%S")
    folder.mkdir(mode=0o700)
    done = []
    for label, src in data_files(settings, _extras(settings, done)).items():
        if not src.is_file():
            continue
        target = folder / src.name
        if src.suffix == ".db":
            with _ro(src) as s, sqlite3.connect(target) as t:
                s.backup(t)
            s.close()
            t.close()
        else:
            shutil.copyfile(src, target)
        target.chmod(0o600)
        done.append(f"{label}: {src} → {target}")
    secret = _secret_key(settings)
    if with_secrets and secret.is_file():
        target = folder / secret.name
        shutil.copyfile(secret, target)
        target.chmod(0o600)
        done.append(f"site key secret: {secret} → {target}")
    if keep > 0:
        mine = sorted(p for p in root.iterdir() if p.is_dir() and BACKUP_NAME.match(p.name))
        for old in mine[:-keep]:
            shutil.rmtree(old)
    return folder, done


def _extras(settings: Settings, lines: list[str]) -> tuple:
    """The allow-listed third-party modules, for their databases; one that won't load is skipped
    with a line saying so (backup still copies harbor's own files)."""
    from .module import load_extra

    if not extra_entries(settings):
        return ()
    try:
        return load_extra(settings)
    except ConfigError as e:
        lines.append(f"skipped third-party modules: {e}")
        return ()


def _secret_key(settings: Settings) -> Path:
    from .sitekeys import key_file

    return key_file(data_files(settings)["accounts"])


# ---------------------------------------------------------------- doctor
OK, WARN, FAIL = "ok", "warn", "FAIL"


def _mode_note(path: Path) -> str | None:
    """A warning when a private file can be read by other users."""
    try:
        mode = stat.S_IMODE(path.stat().st_mode)
    except OSError:
        return None
    return f"{path} can be read by other users (chmod 600 {path})" if mode & 0o077 else None


def _pins() -> dict[str, str]:
    """Dependency name -> pinned version, from the installed harbor or this checkout."""
    reqs: list[str] = []
    try:
        from importlib.metadata import requires

        reqs = requires("harbor") or []
    except Exception:  # noqa: BLE001 - not installed: read the checkout's pyproject.toml
        pass
    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    if pyproject.is_file():  # a checkout: its own pins are the ones that count
        reqs = re.findall(r'"([a-z-]+\s*@\s*git\+[^"]+)"', pyproject.read_text(encoding="utf-8"))
    pins = {}
    for r in reqs:
        m = re.match(r"([a-z-]+)\s*@\s*git\+\S+@v([\w.]+)", r)
        if m:
            pins[m.group(1)] = m.group(2)
    return pins


def _ro(path: Path) -> sqlite3.Connection:
    """A read-only connection: never creates, writes or migrates the file."""
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)


def _db_version(path: Path) -> int:
    with _ro(path) as c:
        v = c.execute("PRAGMA user_version").fetchone()[0]
    c.close()
    return v


def _video_programs(settings: Settings) -> list[tuple[str, str]]:
    """With Video on: ffprobe is required (Video won't start without it), ffmpeg makes thumbnails
    and subtitles. Each is run once with -version."""
    import subprocess

    out = []
    for name, program, level in (
        ("ffprobe", settings.video_ffprobe, FAIL),
        ("ffmpeg", settings.video_ffmpeg, WARN),
    ):
        try:
            done = subprocess.run(
                [program, "-version"], capture_output=True, text=True, timeout=10, check=True
            )
        except (OSError, subprocess.SubprocessError):
            why = "Video won't start" if level == FAIL else "no thumbnails, subtitles or converted files"
            var = f"HARBOR_VIDEO_{name.upper()}"
            out.append((level, f"{name} doesn't run ({program}): {why}; install ffmpeg or set {var}"))
            continue
        first = (done.stdout.splitlines() or [""])[0]
        out.append((OK, first.split(" Copyright")[0] or f"{name} runs"))
    return out


Check = tuple[str, str]  # (level, message)


def doctor(
    settings: Settings, loaded: tuple | None = None, pins: dict | None = None, folders: bool = True
) -> list[Check]:
    """(level, message) for each check, in the order they are printed. The running harbor's Status
    section gives ``loaded``, its third-party modules, and ``pins``, the versions it started with:
    then no module is loaded again, and its ports, which it holds itself, aren't checked. Without
    ``folders`` the lines naming the library's folders are left out, for someone who may not see them."""
    out = _settings_file(settings)
    extras, lines = _extra_modules(settings) if loaded is None else (loaded, _extra_lines(loaded))
    out += lines + _dependencies(_pins() if pins is None else pins) + _module_settings(settings)
    files = data_files(settings, extras)
    out += _databases(settings, files, extras)
    out += _site_key_secret(settings)
    if folders:
        out += _library_folders(settings, files["library"])
    out += _admin_account(settings, files["accounts"])
    out += _saved_jobs(files["saved jobs"])
    out += _reach(settings)
    if loaded is None:
        out += _ports(settings)
    return out


def _settings_file(settings: Settings) -> list[Check]:
    if not settings.source:
        return [(OK, "no .env file; using the defaults")]
    out = [(OK, f"settings from {settings.source}")]
    note = _mode_note(Path(settings.source))
    if note and (settings.api_key or settings.video_tmdb_key):
        out.append((WARN, f"{note}: it holds the API key"))
    elif note:
        out.append((WARN, note))
    return out


def _extra_modules(settings: Settings) -> tuple[tuple, list[Check]]:
    """The allow-listed third-party modules that load, and a line for each (or why they don't)."""
    from .module import load_extra

    if not extra_entries(settings):
        return (), []
    try:
        extras = load_extra(settings)
    except ConfigError as e:
        return (), [(FAIL, str(e))]
    return extras, _extra_lines(extras)


def _extra_lines(extras: tuple) -> list[Check]:
    from .module import ORIGINS

    return [
        (WARN, f"third-party module {m.name} {m.version} from {ORIGINS[m.name]}: runs with full access")
        for m in extras
    ]


def _dependencies(pins: dict[str, str]) -> list[Check]:
    """Each tool is installed, at the version harbor pins, with the API harbor needs."""
    import importlib

    from .app import missing_dependencies

    out: list[Check] = []
    for name, module in PINNED.items():
        try:
            have = importlib.import_module(module).__version__
        except ImportError:
            out.append((FAIL, f"{name} is not installed (pip install --target .deps .)"))
            continue
        want = pins.get(name)
        if want and have != want:
            out.append(
                (FAIL, f"{name} {have} is installed, harbor pins {want} (pip install --target .deps .)")
            )
        else:
            out.append((OK, f"{name} {have}"))
    out.extend((FAIL, f"the installed dependencies lack {m}") for m in missing_dependencies())
    return out


def _module_settings(settings: Settings) -> list[Check]:
    """What Download, Debrid and Video need besides being turned on."""
    out: list[Check] = []
    if settings.download:
        if settings.min_free:
            size = f"{settings.min_free / 1024**3:.6g} GB"
            out.append((OK, f"downloads wait while a drive has less than {size} free"))
        elif settings.min_free_also:  # the command line doesn't read what the Settings tab saved
            where = "HARBOR_MIN_FREE, or the Settings tab"
            out.append((WARN, f"HARBOR_MIN_FREE_ALSO does nothing until a limit is set ({where})"))
        for folder in also_list(settings):
            if not os.path.isdir(given(folder)):
                out.append((WARN, f"HARBOR_MIN_FREE_ALSO: {folder} isn't there: its drive isn't checked"))
    if settings.debrid:
        if settings.accounts and settings.download:
            out.append((OK, "Debrid is on: the links people add there are sent to Real-Debrid"))
        else:
            out.append((FAIL, "HARBOR_DEBRID needs HARBOR_ACCOUNTS and HARBOR_DOWNLOAD"))
    if settings.video_remote and not (settings.debrid and settings.video):
        out.append((WARN, "HARBOR_VIDEO_REMOTE does nothing without HARBOR_DEBRID and HARBOR_VIDEO"))
    if settings.video:
        out.extend(_video_programs(settings))
        if settings.video_lookup != "off":
            out.append((OK, f"Video looks series up online ({settings.video_lookup}): their titles are sent"))
        if settings.video_lookup in ("tmdb", "both"):
            if settings.video_tmdb_key:
                out.append((OK, "HARBOR_VIDEO_TMDB_KEY is set"))
            else:
                out.append((WARN, "HARBOR_VIDEO_TMDB_KEY is not set: TMDB isn't asked"))
    return out


def _databases(settings: Settings, files: dict[str, Path], extras: tuple) -> list[Check]:
    """Each database opens, isn't newer than this harbor, and is private. One whose module is off
    is only noted."""
    from .accounts import MIGRATIONS
    from .module import builtin

    expected = {"accounts": len(MIGRATIONS)}  # label -> the schema this harbor has
    skip = set() if settings.accounts else {"accounts"}
    for m in builtin() + tuple(extras):
        if not m.enabled(settings):
            skip.update(m.databases(settings) if m.databases else ())
        elif m.schema:
            try:
                expected.update(m.schema())
            except ImportError:  # already reported with the dependencies; that schema can't be compared
                pass
    out: list[Check] = []
    for label, path in files.items():
        if label == "saved jobs":
            continue
        if label in skip:
            if label != "accounts" and path.is_file():  # kept for when the module is back on
                out.append((OK, f"{label} database {path} is kept; its module is off"))
            continue
        if not path.is_file():
            out.append((OK, f"{label} database not created yet ({path})"))
            continue
        try:
            version = _db_version(path)
        except sqlite3.Error as e:
            out.append((FAIL, f"{label} database {path} can't be read: {e}"))
            continue
        want = expected.get(label)
        if want is not None and version > want:
            out.append(
                (
                    FAIL,
                    f"{label} database {path} is newer than this harbor (schema {version}, expects {want})",
                )
            )
        elif want is not None and version < want:
            out.append(
                (OK, f"{label} database {path} is upgraded at the next start (schema {version} → {want})")
            )
        else:
            out.append((OK, f"{label} database {path}"))
        if note := _mode_note(path):
            out.append((WARN, note))
    return out


def _site_key_secret(settings: Settings) -> list[Check]:
    secret = _secret_key(settings)
    if not (settings.accounts and secret.is_file()):
        return []
    mode = stat.S_IMODE(secret.stat().st_mode)
    if mode & 0o077:
        return [(WARN, f"{secret} can be read by other users (mode {mode:o}): chmod 600 {secret}")]
    return [(OK, f"site key secret {secret}")]


def library_roots(db: Path) -> list[str]:
    """The folders in a library's database: the three libraries (books, videos, games) keep them alike."""
    with _ro(db) as c:
        roots = [r[0] for r in c.execute("SELECT path FROM roots ORDER BY path")]
    c.close()
    return roots


def _library_folders(settings: Settings, library_db: Path) -> list[Check]:
    if not (settings.library and library_db.is_file()):
        return []
    try:
        roots = library_roots(library_db)
    except sqlite3.Error as e:
        return [(WARN, f"couldn't read the library folders: {e}")]
    out: list[Check] = []
    for r in roots:
        try:
            there = stat.S_ISDIR(os.stat(r).st_mode)
        except (FileNotFoundError, NotADirectoryError):
            there = False
        except OSError as e:  # no permission, or a drive that doesn't answer
            out.append((WARN, f"library folder {r} can't be read: {e.strerror or e}"))
            continue
        out.append((OK, f"library folder {r}") if there else (WARN, f"library folder {r} is missing"))
    return out


def _admin_account(settings: Settings, accounts_db: Path) -> list[Check]:
    if not settings.accounts:
        return [(WARN, "accounts are off (HARBOR_ACCOUNTS=false): anyone who can reach the page can use it")]
    if not accounts_db.is_file():
        return [(WARN, "no accounts yet: harbor user add NAME --admin")]
    try:
        with _ro(accounts_db) as c:
            admins = c.execute(
                "SELECT count(*) FROM users WHERE disabled = 0 AND (is_admin = 1 OR role_id = 1)"
            ).fetchone()[0]
        c.close()
    except sqlite3.Error:  # the database check above has said why it can't be read
        return []
    return [] if admins else [(WARN, "no admin who can sign in: harbor user add NAME --admin")]


def _saved_jobs(state: Path) -> list[Check]:
    if not state.is_file():
        return []
    try:
        json.loads(state.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [(WARN, f"saved jobs {state} won't load ({e}); harbor moves it to .bad at start")]
    return [(OK, f"saved jobs {state}")]


def _reach(settings: Settings) -> list[Check]:
    """Whether these settings may start harbor, how it is reached, and its certificate."""
    out: list[Check] = [(FAIL, problem) for problem in check_reach(settings)]
    if reaches_others(settings):
        how = "a reverse proxy" if settings.trust_proxy else f"HTTPS on {settings.host}"
        out.append((OK, f"reachable from other devices as {', '.join(host_list(settings))}, through {how}"))
    if settings.tailscale_signin:
        out.append(
            (
                OK,
                "Tailscale sign-in is on: only `tailscale serve` may pass requests to harbor"
                " (no other proxy, and never Funnel)",
            )
        )
    if settings.tls_cert and Path(settings.tls_cert).expanduser().is_file():
        out.append(_cert_check(Path(settings.tls_cert).expanduser()))
    if settings.tls_cert and not settings.local_port:
        out.append((WARN, "the Chrome extension can't reach harbor over HTTPS: set HARBOR_LOCAL_PORT for it"))
    return out


def _ports(settings: Settings) -> list[Check]:
    out: list[Check] = []
    if settings.local_port and settings.tls_cert:
        out.append(_port_check(settings.local_port))
    out.append(_port_check(settings.port, https=bool(settings.tls_cert)))
    return out


def _cert_check(path: Path) -> tuple[str, str]:
    """When the certificate expires (read with the ssl module's own decoder)."""
    import ssl

    try:
        info = ssl._ssl._test_decode_cert(str(path))  # the stdlib's only certificate reader
        left = (ssl.cert_time_to_seconds(info["notAfter"]) - time.time()) / 86400
    except (OSError, ValueError, KeyError, AttributeError) as e:
        return WARN, f"couldn't read the certificate {path}: {e}"
    if left < 0:
        return FAIL, f"the certificate {path} expired {int(-left)} day(s) ago"
    if left < 14:
        return WARN, f"the certificate {path} expires in {int(left)} day(s)"
    return OK, f"certificate {path}, valid for {int(left)} more day(s)"


def _port_check(port: int, https: bool = False) -> tuple[str, str]:
    try:
        socket.create_connection(("127.0.0.1", port), timeout=1).close()
    except OSError:
        return OK, f"port {port} is free"
    try:
        if https:  # only asking who answers: the certificate is checked above, not here
            import ssl

            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            conn = http.client.HTTPSConnection("127.0.0.1", port, timeout=2, context=ctx)
        else:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
        conn.request("GET", "/api/account/status", headers={"Host": f"127.0.0.1:{port}"})
        resp = conn.getresponse()
        resp.read()
        conn.close()
        if resp.getheader("Server", "").startswith("local-console"):
            return OK, f"harbor is running on port {port}"
    except (OSError, http.client.HTTPException):
        pass
    return WARN, f"something else is listening on port {port}"
