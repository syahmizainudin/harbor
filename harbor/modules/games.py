"""The Games module: rpgm-shelf, and downloads unpacked into a games folder."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from . import AFTER_GAMES

NAME = "games"


def check_after(games_of: Callable[[], object] | None):
    """``download.check_after``: ``after.games`` = ``{root: <games folder id>}``. A download for
    Games is never converted or deleted, and this answer wins over Convert's."""

    def check(after: dict, *_) -> dict:
        games = after.get("games")
        if not games:
            return {}
        root = games.get("root") if isinstance(games, dict) else None
        if isinstance(root, bool) or not isinstance(root, int):
            raise ValueError("games must be {root: <games folder id>}")
        games_lib = games_of() if games_of else None
        if games_lib is None:
            raise ValueError("Games is off (HARBOR_GAMES)")
        if root not in {r["id"] for r in games_lib.roots()}:
            raise ValueError("no such games folder")
        return {"convert": False, "delete_original": False, "games": {"root": root}}

    return check


def unpack_download(games_of: Callable[[], object] | None, events=None):
    """``download.saved``: unpack a download into Games when ``after.games`` asks. Claimed even when
    it fails, so a game zip never reaches the converter; the zip is always kept, and the row says
    why. ``games.unpacked(job, zip_path, game)`` follows a success."""

    def saved(job, path: Path) -> bool:
        games = job.after.get("games")
        if not games:
            return False
        games_lib = games_of() if games_of else None
        if games_lib is None:
            job.message = "saved; not added to Games: Games is off"
            return True
        try:
            game = games_lib.unpack(str(path), games["root"])
        except KeyError:
            job.message = "saved; not added to Games: that games folder was removed"
            return True
        except (ValueError, OSError) as e:
            job.message = f"saved; not added to Games: {e}"
            return True
        job.message = f"saved; added to Games as {game['title']}"
        if events is not None:
            events.notify("games.unpacked", job, path, game)
        return True

    return saved


def subscribe(events, games_of) -> None:
    from . import AFTER_GAMES, SAVED_GAMES

    events.on("download.check_after", AFTER_GAMES, check_after(games_of), NAME)
    events.on("download.saved", SAVED_GAMES, unpack_download(games_of, events), NAME)


def _databases(settings) -> dict[str, Path]:
    from ..app import default_games_db

    return {"games": Path(settings.games_db).expanduser() if settings.games_db else default_games_db()}


def _schema() -> dict[str, int]:
    from rpgmshelf import library as G

    return {"games": len(G.MIGRATIONS)}


class State:
    def __init__(self, library, server):
        self.library, self.server = library, server


def _open(core) -> State:
    import sqlite3

    from rpgmshelf.gameserver import GameServer
    from rpgmshelf.library import Library as GamesLibrary

    from ..module import StartError

    s = core.settings
    try:
        games_lib = GamesLibrary(_databases(s)["games"], local_saves=s.games_local_saves)
    except (OSError, sqlite3.Error) as e:
        raise StartError(f"harbor: cannot open the games database: {e}") from e
    try:
        # Games never run on harbor's own port: a game is untrusted JavaScript (rpgm-shelf).
        server = GameServer(games_lib, s.games_port, public_url=s.games_url).start()
    except OSError as e:
        games_lib.close()
        raise StartError(
            f"harbor: cannot listen on 127.0.0.1:{s.games_port} for games: {e}",
            "harbor: set HARBOR_GAMES_PORT to a free port, or HARBOR_GAMES=false",
        ) from e
    subscribe(core.events, lambda: games_lib)
    return State(games_lib, server)


def apis_for(games_lib, game_server, accounts=None) -> dict:
    from rpgmshelf.web import GamesAPI

    from ..app import AuditedGamesAPI
    from ..perms import can, guest_can

    guests = accounts is not None

    def games_user():
        """The harbor user a play token and saves belong to (0 without accounts)."""
        from cbzwebp.web import current_user

        user = current_user()
        return int(user["id"]) if user else (None if guests else 0)

    api = GamesAPI(games_lib, game_server, user_of=games_user, can=guest_can if guests else can)
    if guests:
        api = AuditedGamesAPI(api, accounts, games_lib)
    return {"/api/games/": api}


def _apis(core, st: State) -> dict:
    return apis_for(st.library, st.server, core.accounts)


def _pages() -> dict[str, bytes]:
    from rpgmshelf.web import UI_HTML

    return {"/games": UI_HTML}


def _start(core, st: State) -> None:
    import threading

    if core.settings.games_scan and st.library.roots():
        threading.Thread(target=st.library.scan, name="games-scan", daemon=True).start()


def _stop(core, st: State) -> None:
    st.server.stop()  # independent of the queues
    st.library.close()


def after_refusal(after: dict, perms: set) -> str | None:
    """Who may have a download unpacked into Games. Allowed, it skips the convert checks: a
    download for Games is never converted (``check_after``)."""
    if not after.get("games"):
        return None
    if "games.manage" not in perms:
        return "you may not add downloads to Games: choose Convert or Keep the file"
    return ""


# "restart", not "now": a game open in the old mode would send its saves in the old format (an MV
# save compressed into games.db, or uncompressed to a save/ file). Play tokens live in memory, so
# after a restart every game is opened again in the new mode.
EDITABLE = {
    "games_local_saves": (
        "Games",
        "Keep saves in each game's own save/ folder, shared by every user (true/false)",
        "restart",
    )
}


def _module():
    from ..module import Module

    return Module(
        name=NAME,
        label="Games",
        setting="games",
        settings=("games", "games_port", "games_url", "games_db", "games_scan", "games_local_saves"),
        editable=EDITABLE,
        databases=_databases,
        schema=_schema,
        permissions=(
            ("games.play", "Play games (own saves)"),
            ("games.manage", "Manage game folders and scans"),
        ),
        grants={"Member": ("games.play",)},  # given by migration 11 for installs from before modules
        after_keys=("games",),
        after_refusal=(AFTER_GAMES, after_refusal),
        part="games",
        pages=_pages,
        open=_open,
        apis=_apis,
        start=_start,
        stops=((90, _stop),),
    )


MODULE = _module()
