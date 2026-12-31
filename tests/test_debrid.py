"""The Debrid module against a stand-in Real-Debrid (``fake_rd``): magnets wait, their files are
picked and become downloads; the key and the real file addresses never show; who may use it."""

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from fake_rd import KEY, SECRET, FakeRD, magnet
from test_permissions import PW, HttpBase

from dlqueue import download
from harbor import accounts as A
from harbor import debrid
from harbor.app import serve_modules
from harbor.config import Settings
from harbor.events import Events
from harbor.history import History
from harbor.module import Core, StartError, loaded, open_all, start_all, stop_all
from harbor.modules import debrid as D
from harbor.perms import JobOwners
from harbor.sitekeys import SiteKeys, Vault
from harbor.state import QueueStore


class DebridBase(HttpBase):
    """A harbor with Download and Debrid only, opened as ``cmd_ui`` does."""

    STEPS = ("queued", "downloading")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.rd = FakeRD(self.STEPS)
        patch = mock.patch.object(debrid, "BASE", self.rd.base)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.rd.close)
        self.acc = A.Accounts(self.dir / "h.db")
        self.acc.add("Ann", PW, admin=True)
        self.acc.add("Mo", PW)  # Member: no debrid.use
        self.keys = SiteKeys(self.acc, Vault(self.dir / "secret.key"))
        self.dl = self.dir / "dl"
        self.dl.mkdir()
        self.sid = {}
        self.open()

    def open(self, **settings):
        self.settings = Settings(
            convert=False, library=False, games=False, debrid=True, retries=1, **settings
        )
        self.store = QueueStore(self.dir / "queue.json", delay=0.01)
        self.owners = JobOwners()
        self.history = History(self.dir / "history.db", 30, self.owners)

        def changed(job):
            self.store.on_change(job)
            self.history.on_change(job)

        self.core = Core(
            self.settings,
            Events(),
            self.owners,
            self.acc,
            self.history,
            self.keys,
            self.store,
            on_change=changed,
        )
        self.opened = open_all(self.core, loaded(self.settings))
        self.dq = self.core.states["download"].queue
        self.dq.backoff = 0
        self.waiting = self.core.states.get("debrid")
        if self.waiting:
            self.waiting.gap = 0.01
        self.store.attach(None, self.dq, self.owners)
        self.server = serve_modules(0, self.core, self.opened)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.notes = self.store.restore("")
        start_all(self.core, self.opened)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        stop_all(self.core, self.opened, save=True)

    def tearDown(self):
        self.close()
        self.acc.close()
        self.tmp.cleanup()

    def save_key(self, who="Ann", secret=KEY):
        site = self.req(who, "GET", "/api/state")[1]["debrid"]["site"]
        body = {"label": "Real-Debrid", "host": site, "mode": "bearer", "secret": secret}
        self.assertEqual(self.req(who, "POST", "/api/account/site-key-set", body)[0], 200)

    def add(self, *links, who="Ann", **more):
        body = {"links": list(links), "dest": str(self.dl), "after": {"convert": False}, **more}
        return self.req(who, "POST", "/api/debrid/add", body)

    def items(self, who="Ann"):
        return self.req(who, "GET", "/api/state")[1]["debrid"]["items"]

    def until(self, check, what):
        """Wait for ``check()``; requests that would wait seconds are asked again at once."""
        end = time.monotonic() + 15
        while time.monotonic() < end:
            if got := check():
                return got
            for item in list(self.waiting._items.values()):
                item.next_at = 0
            self.waiting._quiet.clear()
            self.waiting._wake.set()
            time.sleep(0.02)
        self.fail(f"never: {what}; items {self.items()}, jobs {self.dq.snapshot()}")

    def state(self, state):
        return self.until(lambda: [x for x in self.items() if x["state"] == state], state)[0]

    def downloads(self, n):
        jobs = self.until(
            lambda: (
                len(j := self.dq.jobs()) == n and all(x.state not in ("queued", "running") for x in j) and j
            ),
            f"{n} finished downloads",
        )
        return sorted(jobs, key=lambda j: j.filename or "")


class FetchTests(DebridBase):
    def test_pick_files_and_download_them(self):
        link = self.rd.put(
            magnet(1, "Show"),
            "Show S1",
            ("Show/e1.mkv", b"one"),
            ("Show/e2.mkv", b"two!"),
            ("Show/x.nfo", b"n"),
        )
        self.save_key()
        self.assertEqual(self.add(link), (200, {"waiting": 1, "queued": 0, "duplicates": 0}))
        self.assertEqual(self.add(link)[1]["duplicates"], 1)
        item = self.state("choose")
        self.assertEqual((item["name"], item["files"], item["picked"]), ("Show S1", 3, 0))
        files = self.req("Ann", "GET", f"/api/debrid/files?id={item['id']}")[1]["files"]
        self.assertEqual(
            [(f["path"], f["bytes"]) for f in files][:2], [("Show/e1.mkv", 3), ("Show/e2.mkv", 4)]
        )
        for bad in ([], [99], "1", [True], None):
            self.assertEqual(
                self.req("Ann", "POST", "/api/debrid/pick", {"id": item["id"], "files": bad})[0], 400
            )
        self.assertEqual(
            self.req("Ann", "POST", "/api/debrid/pick", {"id": item["id"], "files": [2, 1]})[0], 200
        )
        jobs = self.downloads(2)
        self.assertEqual([(j.state, j.filename) for j in jobs], [("done", "e1.mkv"), ("done", "e2.mkv")])
        self.assertEqual((self.dl / "e2.mkv").read_bytes(), b"two!")
        self.assertEqual(self.items(), [])
        self.assertEqual(self.acc._q("SELECT count(*) FROM debrid_items")[0][0], 0)
        self.assertEqual(self.owners.get("download", jobs[0].id), self.acc.get("Ann")["id"])
        self.assertNotIn("DELETE", {m for m, _ in self.rd.calls})  # nothing removed from the account

    def test_one_file_needs_no_picking_and_a_host_link_no_waiting(self):
        self.save_key()
        link = self.rd.put(magnet(2), "Film", ("Film.mkv", b"film"))
        host = "https://host.example/abc"
        self.assertEqual(self.add(link, host)[1], {"waiting": 1, "queued": 1, "duplicates": 0})
        jobs = self.downloads(2)
        self.assertEqual([j.filename for j in jobs], ["Film.mkv", "hosted file.bin"])
        self.assertEqual(jobs[1].url, host)

    def test_key_and_real_addresses_never_show(self):
        self.save_key()
        self.rd.fail["file"] = [(503,), (403,)]  # retried with a new address, then refused
        self.add(self.rd.put(magnet(3), "Film", ("Film.mkv", b"film")))
        (job,) = self.downloads(1)
        self.assertEqual((job.state, job.message), ("failed", "HTTP 403 from the file's server"))
        self.assertEqual(self.rd.minted, 2)  # asked again for the second attempt
        self.assertEqual(self.req("Ann", "POST", "/api/download/retry", {"id": job.id})[0], 200)
        self.until(lambda: any(j.state == "done" for j in self.dq.jobs()), "the retry")
        self.assertTrue(all("Authorization" not in f["headers"] for f in self.rd.fetched))
        self.store.save()
        time.sleep(0.1)  # the history's own thread
        seen = [json.dumps(self.req("Ann", "GET", p)[1]) for p in ("/api/state", "/api/history/list")]
        seen += [json.dumps(self.dq.snapshot()), json.dumps(self.acc.audit_log(100, 0, ""), default=str)]
        for f in self.dir.rglob("*"):
            if f.is_file():
                seen.append(f.read_bytes().decode("latin-1"))
        self.assertIn("/d/T1x1", "".join(seen))  # the link that needs the account does
        for secret in (SECRET, KEY):
            self.assertNotIn(secret, "".join(seen))

    def test_hand_off_refused_keeps_the_item(self):
        self.save_key()
        gone = self.dir / "gone"
        gone.mkdir()
        self.add(self.rd.put(magnet(4), "Film", ("Film.mkv", b"film")), dest=str(gone))
        gone.rmdir()
        self.assertIn("does not exist", self.state("failed")["message"])
        gone.mkdir()
        self.assertEqual(self.req("Ann", "POST", "/api/debrid/retry", {"id": self.items()[0]["id"]})[0], 200)
        self.downloads(1)
        self.assertEqual((gone / "Film.mkv").read_bytes(), b"film")


class TroubleTests(DebridBase):
    def test_busy_is_asked_again_and_a_refusal_is_not(self):
        self.save_key()
        link = self.rd.put(magnet(1), "Film", ("Film.mkv", b"film"))
        self.rd.fail["torrents/addMagnet"] = [
            (429, 34, {"Retry-After": "200"}),
            (503, 21, {}),
            (500, None, {}),
        ]
        self.add(link)
        self.downloads(1)
        self.rd.fail["torrents/addMagnet"] = [(503, 35, {})]
        self.add(link)
        self.assertIn("infringing", self.state("failed")["message"])
        n = len(self.rd.calls)
        time.sleep(0.2)
        self.assertEqual(len(self.rd.calls), n)

    def test_waits_as_long_as_asked(self):
        self.save_key()
        self.rd.fail["torrents/addMagnet"] = [(429, 34, {"Retry-After": "200"})]
        self.add(self.rd.put(magnet(1), "F", ("f", b"f")))
        end = time.monotonic() + 5
        while not self.items()[0]["message"] and time.monotonic() < end:
            time.sleep(0.02)
        self.assertIn("slow down; trying again", self.items()[0]["message"])
        self.assertGreater(self.waiting._items[self.items()[0]["id"]].next_at - time.monotonic(), 150)

    def test_slow_down_holds_the_whole_account(self):
        self.save_key()
        self.rd.fail["torrents/addMagnet"] = [(429, 34, {})]
        self.add(*[self.rd.put(magnet(n), "F", ("f", b"f")) for n in range(1, 6)])
        time.sleep(0.5)
        self.assertEqual([p for _, p in self.rd.calls], ["torrents/addMagnet"])  # not once per link
        self.add("https://host.example/x")  # a download's address waits too
        time.sleep(0.3)
        self.assertEqual(len(self.rd.calls), 1)
        self.assertGreater(self.waiting._quiet_for(self.acc.get("Ann")["id"]), 50)

    def test_an_unexpected_hand_off_error_keeps_the_item(self):
        self.save_key()
        with mock.patch.object(self.dq, "add", side_effect=RuntimeError("https://" + SECRET)):
            self.add(self.rd.put(magnet(1), "F", ("f", b"f")))
            message = self.state("failed")["message"]
        self.assertEqual(message, "not added to the queue (RuntimeError)")

    def test_statuses_that_end_it(self):
        self.save_key()
        self.add(magnet(9))  # the service doesn't know it: magnet_error
        self.assertIn("can't read this magnet", self.state("failed")["message"])

    def test_a_dead_torrent(self):
        self.rd.steps = ["downloading", "dead"]
        self.save_key()
        self.add(self.rd.put(magnet(1), "F", ("f", b"f")))
        self.assertIn("nobody is sharing", self.state("failed")["message"])

    def test_key_wrong_missing_or_removed(self):
        self.assertEqual(self.add(magnet(1)), (400, {"error": D.NO_KEY}))
        self.save_key(secret="WRONG")
        self.add(magnet(1))
        self.assertEqual(self.state("failed")["message"], debrid.BAD_KEY)
        self.keys.remove(self.acc.get("Ann")["id"], self.keys.list(self.acc.get("Ann")["id"])[0]["id"])
        self.req("Ann", "POST", "/api/debrid/retry", {"id": self.items()[0]["id"]})
        self.until(lambda: self.items()[0]["message"] == D.NO_KEY, "says the key is missing")

    def test_removed_while_waiting(self):
        self.save_key()
        self.add(self.rd.put(magnet(1), "F", ("a", b"a"), ("b", b"b")))
        item = self.state("choose")
        self.assertEqual(self.req("Ann", "POST", "/api/debrid/remove", {"id": item["id"]})[0], 200)
        self.assertEqual(self.items(), [])
        self.assertEqual(self.req("Ann", "POST", "/api/debrid/remove", {"id": item["id"]})[0], 404)
        self.assertEqual(self.dq.jobs(), [])

    def test_bad_links(self):
        self.save_key()
        for bad in ("magnet:?dn=x", "ftp://x/y", "hello", "https://a b", ""):
            with self.subTest(bad):
                self.assertEqual(self.add(bad)[0], 400)
        self.assertEqual(self.add(*[magnet(n) for n in range(51)])[0], 400)
        self.assertEqual(self.add(magnet(1), dest="/no/such/folder")[0], 400)
        self.assertEqual(self.add(magnet(1), lane="nope")[0], 400)
        self.assertEqual(self.add(magnet(1), after={"convert": True})[0], 400)  # Convert is off
        self.assertEqual(self.items(), [])

    def test_the_client_follows_no_redirect(self):
        self.rd.fail["torrents/addMagnet"] = [(302, None, {"Location": self.rd.host + "/file/a/host/b"})]
        client = debrid.RealDebrid()
        from dlqueue.download import Auth

        with self.assertRaises(debrid.DebridError):
            client.add(Auth("bearer", KEY), magnet(1))
        self.assertEqual(self.rd.fetched, [])
        for bad in ("../x", "", "a/b"):
            with self.assertRaises(debrid.DebridError):
                client.info(Auth("bearer", KEY), bad)


class WhoTests(DebridBase):
    def role(self, *perms):
        rid = self.acc.role("Member")["id"]
        have = [p for p in self.acc.role("Member")["perms"] if p != D.USE]
        self.assertEqual(
            self.req("Ann", "POST", "/api/admin/role-update", {"id": rid, "perms": [*have, *perms]})[0], 200
        )
        self.sid.pop("Mo", None)

    def test_only_with_the_permission_and_only_your_own(self):
        self.assertNotIn("debrid", self.req("Mo", "GET", "/api/state")[1])
        for method, path, body in (
            ("POST", "add", {"links": [magnet(1)], "dest": str(self.dl)}),
            ("POST", "remove", {"id": 1}),
            ("GET", "files?id=1", None),
        ):
            self.assertEqual(self.req("Mo", method, "/api/debrid/" + path, body)[0], 403, path)
        self.save_key()
        self.add(self.rd.put(magnet(1), "F", ("a", b"a"), ("b", b"b")))
        item = self.state("choose")
        self.role(D.USE)
        st = self.req("Mo", "GET", "/api/state")[1]["debrid"]
        self.assertEqual((st["key"], st["items"]), (False, []))  # Ann's key is Ann's
        self.assertEqual(self.req("Mo", "GET", f"/api/debrid/files?id={item['id']}")[0], 404)
        for action in ("remove", "retry", "pick"):
            body = {"id": item["id"], "files": [1]}
            self.assertEqual(self.req("Mo", "POST", "/api/debrid/" + action, body)[0], 404)

    def test_needs_download_too(self):
        rid = self.acc.role("Member")["id"]
        self.req("Ann", "POST", "/api/admin/role-update", {"id": rid, "perms": ["library.read", D.USE]})
        self.assertNotIn("debrid", self.req("Mo", "GET", "/api/state")[1])
        self.assertEqual(self.add(magnet(1), who="Mo")[0], 403)
        self.assertEqual(self.req("Mo", "POST", "/api/debrid/pick", {"id": 1, "files": [1]})[0], 403)

    def test_not_for_guests_or_the_extensions_token(self):
        import http.client

        _, token = self.acc.create_token(self.acc.get("Ann")["id"], "Chrome")
        for headers, want in (({}, 401), ({"X-Harbor-Token": token}, 403)):
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            conn.request("GET", "/api/debrid/files?id=1", headers=headers)
            self.assertEqual(conn.getresponse().status, want)
            conn.close()
            conn.request("GET", "/api/state", headers=headers)
            self.assertNotIn("debrid", json.loads(conn.getresponse().read()))
            conn.close()

    def test_a_client_cant_choose_the_reference(self):
        body = {"urls": ["https://host.example/x"], "dest": str(self.dl), "auth_ref": D.REF}
        self.dq.set_paused(True)
        self.assertEqual(self.req("Ann", "POST", "/api/download/add", body)[0], 200)
        self.assertEqual(self.dq.jobs()[0].auth_ref, "")

    def test_a_removed_account_takes_its_links_along(self):
        self.role(D.USE)
        self.save_key("Mo")
        self.add(self.rd.put(magnet(1), "F", ("a", b"a"), ("b", b"b")), who="Mo")
        self.until(lambda: self.items("Mo")[0]["state"] == "choose", "choose")
        self.acc.remove("Mo")
        self.assertEqual(self.acc._q("SELECT count(*) FROM debrid_items")[0][0], 0)


class RestartTests(DebridBase):
    def test_a_waiting_link_and_a_download_go_on(self):
        self.save_key()
        self.add(self.rd.put(magnet(1), "F", ("a.mkv", b"a"), ("b.mkv", b"b")))
        item = self.state("choose")
        self.dq.set_paused(True)
        self.add("https://host.example/x")
        self.close()
        self.open()
        self.assertEqual([(x["id"], x["state"]) for x in self.items()], [(item["id"], "choose")])
        self.req("Ann", "POST", "/api/debrid/pick", {"id": item["id"], "files": [1]})
        self.assertEqual([j.filename for j in self.downloads(2)], ["a.mkv", "hosted file.bin"])

    def test_a_half_done_download_carries_on_with_a_new_address(self):
        self.save_key()
        self.rd.etag, film = '"f1"', bytes(range(251)) * 8000  # 2 MB
        self.dq.limiter.rate = 1024 * 1024
        with mock.patch.object(download, "SAFE_BYTES", 1):
            self.add(self.rd.put(magnet(5), "Film", ("Film.mkv", film)))
            self.until(lambda: self.dq.jobs() and self.dq.jobs()[0].resume, "a safe point")
            self.dq.limiter.rate = 1  # and no further
            self.close()
        saved = (self.dir / "queue.json").read_text()
        size = json.loads(saved)["downloads"][0]["resume"]["size"]
        self.assertTrue(0 < size < len(film))
        self.open()
        (job,) = self.downloads(1)
        self.assertEqual((job.state, job.filename), ("done", "Film.mkv"), job.message)
        self.assertTrue((self.dl / "Film.mkv").read_bytes() == film)
        self.assertEqual(self.rd.fetched[-1]["headers"].get("Range"), f"bytes={size}-")
        self.assertEqual(self.rd.minted, 2)  # a fresh address after the restart
        for secret in (SECRET, KEY):
            self.assertNotIn(secret, saved)

    def test_off_since_fails_instead_of_saving_a_web_page(self):
        self.save_key()
        self.dq.set_paused(True)
        self.add("https://host.example/x")
        self.close()
        real = loaded
        with mock.patch(f"{__name__}.loaded", lambda s: tuple(m for m in real(s) if m.name != "debrid")):
            self.open()
        end = time.monotonic() + 10
        while self.dq.jobs()[0].state in ("queued", "running") and time.monotonic() < end:
            time.sleep(0.02)
        self.assertIn("debrid module, which is off", self.dq.jobs()[0].message)
        self.assertEqual(list(self.dl.iterdir()), [])


class WiringTests(DebridBase):
    def test_event_priorities(self):
        have = self.core.events.priorities()
        self.assertEqual(have["download.url"], [(10, "debrid")])
        self.assertEqual(have["download.check"], [(10, "download")])
        self.assertEqual(have["download.queue"], [(10, "download")])


class StartTests(unittest.TestCase):
    def test_needs_accounts_and_download(self):
        for settings, accounts in ((Settings(debrid=True), None), (Settings(debrid=True, download=False), 1)):
            with self.assertRaises(StartError):
                D.MODULE.open(Core(settings, Events(), None, accounts))

    def test_off_by_default(self):
        self.assertNotIn("debrid", [m.name for m in loaded(Settings())])


if __name__ == "__main__":
    unittest.main()
