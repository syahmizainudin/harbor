"""The Games tab: rpgm-shelf mounted at /games and /api/games/, its permissions, play tokens for
harbor's users, audit lines, and a planted session cookie that can't hide the real one."""

import http.client
import json
import unittest
from pathlib import Path

from test_permissions import PW, HttpBase

from harbor import accounts as A


def make_game(folder: Path, title: str) -> None:
    """A fake MV game: what rpgm-shelf's scanner looks at."""
    (folder / "js").mkdir(parents=True)
    (folder / "data").mkdir()
    (folder / "index.html").write_text('<html><script src="js/main.js"></script></html>')
    (folder / "js" / "rpg_core.js").write_text("//")
    (folder / "js" / "main.js").write_text("//")
    (folder / "data" / "System.json").write_text(json.dumps({"gameTitle": title}))


class GamesTabTests(HttpBase):
    GAMES = True

    def setUp(self):
        super().setUp()
        make_game(self.dir / "Games" / "Quest", "Quest")

    def guest(self, method, path, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Content-Type": "application/json"} if body is not None else {}
        conn.request(method, path, body=json.dumps(body).encode() if body is not None else None, headers=h)
        r = conn.getresponse()
        out = r.status, r.getheader("Location"), r.read()
        conn.close()
        return out

    def add_folder(self):
        status, res = self.req("Ann", "POST", "/api/games/add-root", {"path": str(self.dir / "Games")})
        self.assertEqual(status, 200, res)
        return res

    def test_admin_adds_a_folder_and_members_play(self):
        root = self.add_folder()
        self.assertEqual(root["games"], 1)
        log = self.acc.audit_log(10, 0, "games folder added")["items"]
        self.assertEqual((log[0]["target"], log[0]["detail"]), (root["path"], "1 game(s)"))
        mo = self.req("Mo", "GET", "/api/state")[1]
        self.assertEqual([g["title"] for g in mo["games"]], ["Quest"])
        self.assertEqual(mo["games_can"], {"play": True, "manage": False})
        self.assertNotIn("folder", mo["games"][0])
        status, play = self.req("Mo", "POST", "/api/games/play", {"id": mo["games"][0]["id"]})
        self.assertEqual(status, 200, play)
        server = self.games[1]
        self.assertEqual(server.tokens.check(play["token"]), (self.acc.get("Mo")["id"], mo["games"][0]["id"]))
        self.assertEqual(play["port"], server.port)
        self.assertEqual(self.req("Mo", "POST", "/api/games/add-root", {"path": "/tmp"})[0], 403)
        self.assertEqual(self.req("Ann", "POST", "/api/games/remove-root", {"id": root["id"]})[0], 200)
        log = self.acc.audit_log(10, 0, "games folder removed")["items"]
        self.assertEqual((log[0]["target"], log[0]["detail"]), (root["path"], "saves kept"))

    def test_tags_are_audited_and_favourites_are_per_user(self):
        self.add_folder()
        gid = self.games[0].games()[0]["id"]
        status, res = self.req("Ann", "POST", "/api/games/tags", {"id": gid, "tags": ["RPG", " short "]})
        self.assertEqual((status, res), (200, {"tags": ["RPG", "short"]}), res)
        log = self.acc.audit_log(10, 0, "games tags changed")["items"]
        self.assertEqual((log[0]["target"], log[0]["detail"]), ("Quest", "RPG, short"))
        self.assertEqual(self.req("Mo", "POST", "/api/games/tags", {"id": gid, "tags": []})[0], 403)
        self.assertEqual(self.req("Mo", "POST", "/api/games/favourite", {"id": gid, "on": True})[0], 200)
        mo = self.req("Mo", "GET", "/api/state")[1]["games"][0]
        self.assertEqual((mo["favourite"], mo["tags"]), (True, ["RPG", "short"]))
        self.assertFalse(self.req("Ann", "GET", "/api/state")[1]["games"][0]["favourite"])

    def test_unpack_is_audited(self):
        import zipfile

        root = self.add_folder()
        src = self.dir / "src"
        make_game(src / "Zipped", "Zipped")
        z = self.dir / "Zipped Game.zip"
        with zipfile.ZipFile(z, "w") as zf:
            for f in src.rglob("*"):
                if f.is_file():
                    zf.write(f, f.relative_to(src).as_posix())
        body = {"path": str(z), "root": root["id"]}
        self.assertEqual(self.req("Mo", "POST", "/api/games/unpack", body)[0], 403)
        status, game = self.req("Ann", "POST", "/api/games/unpack", body)
        self.assertEqual((status, game["title"]), (200, "Zipped"), game)
        log = self.acc.audit_log(10, 0, "games unpacked")["items"]
        self.assertEqual((log[0]["target"], log[0]["detail"]), (game["folder"], f"from {z}"))
        self.assertTrue(z.is_file())

    def until(self, ok, timeout=15):
        import time

        end = time.monotonic() + timeout
        while not ok():
            self.assertLess(time.monotonic(), end, "timed out")
            time.sleep(0.05)

    def test_a_download_added_to_games(self):
        import io
        import zipfile

        from helpers import FileServer

        root = self.add_folder()
        src = self.dir / "src"
        make_game(src / "Fetched", "Fetched")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            for f in src.rglob("*"):
                if f.is_file():
                    zf.write(f, f.relative_to(src).as_posix())
        files = FileServer({"Fetched.zip": buf.getvalue(), "comic.zip": b"not a game"})
        self.addCleanup(files.close)
        out = self.dir / "dl"
        out.mkdir()
        body = {
            "urls": [files.base + "/files/a/Fetched.zip"],
            "dest": str(out),
            "after": {"games": {"root": root["id"]}},
        }
        self.assertEqual(self.req("Ann", "POST", "/api/download/add", body)[0], 200)
        status, err = self.req(
            "Ann", "POST", "/api/download/add", {**body, "after": {"games": {"root": 999}}}
        )
        self.assertEqual((status, err["error"]), (400, "no such games folder"))
        (job,) = self.dq.jobs()
        self.until(lambda: job.message.startswith("saved;"))  # the hand-off runs right after the job is done
        self.assertEqual(job.message, "saved; added to Games as Fetched")
        self.assertEqual(self.cq.jobs(), [])  # never converted
        self.assertTrue((out / "Fetched.zip").is_file())  # the zip is kept
        self.assertTrue((self.dir / "Games" / "Fetched" / "index.html").is_file())
        self.assertIn("Fetched", [g["title"] for g in self.games[0].games()])
        log = self.acc.audit_log(10, 0, "games unpacked")["items"]
        self.assertEqual(log, [])  # audited by cli's on_unpacked hook, not wired in this server
        body["urls"] = [files.base + "/files/a/comic.zip"]
        self.req("Ann", "POST", "/api/download/add", body)
        job = next(j for j in self.dq.jobs() if j.url.endswith("comic.zip"))
        self.until(lambda: job.message.startswith("saved;"))
        self.assertTrue(job.message.startswith("saved; not added to Games: can't unpack"), job.message)
        self.assertTrue((out / "comic.zip").is_file())

    def test_local_saves_on_the_settings_tab_apply_after_restart(self):
        status, res = self.req(
            "Ann", "POST", "/api/admin/setting-set", {"name": "games_local_saves", "value": "true"}
        )
        self.assertEqual(status, 200, res)
        row = {r["name"]: r for r in res["settings"]}["games_local_saves"]
        got = (row["group"], row["applies"], row["value"], row["running"])
        self.assertEqual(got, ("Games", "restart", "true", "false"))
        self.assertEqual(self.acc.saved_settings()["games_local_saves"], "true")
        self.assertFalse(self.games[0].local_saves)  # open games keep their format until a restart
        self.assertEqual(
            self.req("Ann", "POST", "/api/admin/setting-set", {"name": "games_local_saves", "value": "x"})[0],
            400,
        )

    def test_reader_and_guest_cant_play(self):
        self.add_folder()
        rea = self.req("Rea", "GET", "/api/state")[1]
        self.assertEqual((rea["games"], rea["games_can"]["play"]), ([], False))
        gid = self.games[0].games()[0]["id"]
        self.assertEqual(self.req("Rea", "POST", "/api/games/play", {"id": gid})[0], 403)
        status, _, body = self.guest("GET", "/api/state")
        self.assertEqual(json.loads(body)["games"], [])
        self.assertEqual(self.guest("POST", "/api/games/play", {"id": gid})[0], 401)
        status, location, _ = self.guest("GET", "/games")
        self.assertEqual((status, location), (303, "/login"))
        self.assertEqual(self.req("Mo", "GET", "/games")[0], 200)

    def test_new_and_upgraded_roles(self):
        roles = {r["name"]: r["perms"] for r in self.acc.roles()}
        self.assertIn("games.play", roles["Member"])
        self.assertNotIn("games.play", roles["Reader"])
        self.assertNotIn("games.manage", roles["Member"])


class PlantedCookieTests(HttpBase):
    """A game on another port of the same host can set a cookie named like harbor's session."""

    def state_with(self, cookie):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", "/api/state", headers={"Cookie": cookie})
        st = json.loads(conn.getresponse().read())
        conn.close()
        return st["account"]

    def test_the_real_session_wins(self):
        _, sid = self.acc.login("Ann", PW)
        for cookie in (
            f"harbor_session=planted; harbor_session={sid}",
            f"harbor_session={sid}; harbor_session=planted",
            f'other=1; harbor_session="planted"; harbor_session={sid}',
        ):
            self.assertEqual((self.state_with(cookie) or {}).get("name"), "Ann", cookie)
        self.assertIsNone(self.state_with("harbor_session=planted"))
        self.assertEqual(
            A.session_ids({"Cookie": "; ".join(f"harbor_session=x{i}" for i in range(9))}),
            [f"x{i}" for i in range(A.SESSION_COOKIES_MAX)],
        )


class GamesSettingsTests(unittest.TestCase):
    def test_defaults(self):
        from harbor.config import Settings

        s = Settings()
        self.assertEqual((s.games, s.games_port, s.games_db, s.games_scan), (True, 8768, "", True))
        self.assertFalse(s.games_local_saves)

    def open_games(self, **settings):
        import tempfile

        from harbor.config import Settings
        from harbor.events import Events
        from harbor.module import Core
        from harbor.modules import games

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        s = Settings(games_db=str(Path(tmp.name) / "games.db"), games_port=0, **settings)
        st = games._open(Core(settings=s, events=Events(), owners=None))
        self.addCleanup(st.library.close)
        self.addCleanup(st.server.stop)
        return st.library

    def test_games_address_reaches_the_games_server(self):
        import tempfile

        from harbor.config import Settings
        from harbor.events import Events
        from harbor.module import Core
        from harbor.modules import games

        for url in ("", "https://my-pc.tail1234.ts.net:8443"):
            with tempfile.TemporaryDirectory() as tmp:
                s = Settings(games_db=str(Path(tmp) / "games.db"), games_port=0, games_url=url)
                st = games._open(Core(settings=s, events=Events(), owners=None))
                try:
                    self.assertEqual(st.server.public_url, url)
                    self.assertEqual(st.server.httpd.server_address[0], "127.0.0.1")
                    api = games.apis_for(st.library, st.server)["/api/games/"]
                    self.assertEqual(api.state()["games_remote"], bool(url))
                finally:
                    st.server.stop()
                    st.library.close()

    def test_local_saves_off_by_default(self):
        self.assertFalse(self.open_games().local_saves)

    def test_local_saves_reach_the_games_library(self):
        self.assertTrue(self.open_games(games_local_saves=True).local_saves)


if __name__ == "__main__":
    unittest.main()
