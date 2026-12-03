"""The Games module: rpgm-shelf, and downloads unpacked into a games folder."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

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
