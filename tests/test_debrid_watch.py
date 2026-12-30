"""Watching a video while Real-Debrid sends it: Debrid hands the file to Video (``video.remote``), against
the stand-in (``fake_rd``) and with a made-up ffprobe."""

import http.client
import json
import unittest
from unittest import mock

from fake_rd import KEY, SECRET, magnet
from test_debrid import DebridBase
from test_permissions import PW

from harbor.modules import video as V

SUMMARY = {
    "container": "matroska,webm",
    "duration": 1440.0,
    "video": {"codec": "h264", "profile": "High", "width": 1920, "height": 1080, "bits": 8,
              "mime": "avc1.640028"},
    "audio": [],
    "subs": [],
}  # fmt: skip
FILM = b"video" + bytes(i % 251 for i in range(300_000))


class WatchBase(DebridBase):
    REMOTE = 1

    def open(self, **settings):
        patches = (
            mock.patch.object(V, "missing_programs", return_value=[]),
            mock.patch.object(V, "default_video_data", return_value=self.dir / "video-data"),
        )
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        more = {"video": True, "video_db": str(self.dir / "video.db"), "video_scan": False}
        super().open(**{**more, "video_remote": self.REMOTE, **settings})
        if lib := self.core.states.get("video"):
            lib.remotes._probe, lib.remotes.backoff = lambda path: SUMMARY, 0.01

    def debrid(self, who="Ann"):
        return self.req(who, "GET", "/api/state")[1]["debrid"]

    def videos(self, who="Ann"):
        return self.debrid(who)["videos"]

    def watch(self, *links, who="Ann"):
        return self.req(who, "POST", "/api/debrid/add", {"links": list(links), "watch": True})

    def playable(self, n=1, who="Ann"):
        def check():
            v = self.videos(who)
            return (
                len(v) == n and all(x["state"] == "playable" and x["arrived"] == x["size"] for x in v) and v
            )

        return self.until(check, f"{n} playable videos")

    def bytes_of(self, who, video_id, span):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request(
            "GET", f"/api/video/stream?id={video_id}", headers={"Range": span, "Cookie": self.cookie(who)}
        )
        r = conn.getresponse()
        got = r.status, r.read()
        conn.close()
        return got

    def cookie(self, who):
        self.req(who, "GET", "/api/state")  # signs in
        return f"harbor_session={self.sid[who]}"


class WatchTests(WatchBase):
    def test_a_magnet_is_picked_and_played(self):
        self.save_key()
        link = self.rd.put(magnet(1), "Show", ("Show/S01E01.mkv", FILM), ("Show/read me.txt", b"x"))
        self.assertTrue(self.debrid()["watch"])
        self.assertEqual(self.watch(link)[1], {"waiting": 1, "queued": 0, "duplicates": 0})
        item = self.state("choose")
        self.assertTrue(item["watch"])
        self.assertEqual(
            self.req("Ann", "POST", "/api/debrid/pick", {"id": item["id"], "files": [1]})[0], 200
        )
        v = self.playable()[0]
        self.assertEqual((v["name"], v["size"], self.items()), ("S01E01.mkv", len(FILM), []))
        status, ep = self.req("Ann", "GET", f"/api/video/episode?id={v['id']}")[:2]
        self.assertEqual((status, ep["title"], ep["live"]["whole"]), (200, "S01E01.mkv", True))
        self.assertEqual(self.bytes_of("Ann", v["id"], "bytes=1000-1999"), (206, FILM[1000:2000]))
        self.assertEqual(self.dq.jobs(), [])  # not a download
        self.assertEqual(self.req("Ann", "POST", "/api/debrid/unwatch", {"id": v["id"]})[0], 200)
        self.assertEqual(self.videos(), [])
        self.assertEqual(self.req("Ann", "POST", "/api/debrid/unwatch", {"id": v["id"]})[0], 404)
        self.assertEqual(self.req("Ann", "POST", "/api/debrid/unwatch", {"id": "x"})[0], 400)

    def test_a_host_link_goes_straight_on(self):
        self.save_key()
        r = self.watch("https://host.example/a", "https://host.example/a")
        self.assertEqual((r[0], r[1]["queued"]), (200, 1))
        v = self.until(lambda: [x for x in self.videos() if x["state"] == "failed"], "its answer")[0]
        self.assertEqual(v["message"], "hosted file.bin isn't a video")

    def test_only_your_own(self):
        self.acc.add("Bea", PW, admin=True)
        self.save_key()
        self.watch(self.rd.put(magnet(1), "A", ("a.mkv", FILM)))
        vid = self.playable()[0]["id"]
        self.assertEqual(self.videos("Bea"), [])
        self.assertEqual(self.req("Bea", "POST", "/api/debrid/unwatch", {"id": vid})[0], 404)
        for who, status in (("Bea", 404), ("Mo", 403)):  # Mo may not watch at all
            self.assertEqual(self.req(who, "GET", f"/api/video/episode?id={vid}")[0], status)
            self.assertEqual(self.bytes_of(who, vid, "bytes=0-9")[0], status)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)  # a guest
        for action in ("episode", "stream"):
            conn.request("GET", f"/api/video/{action}?id={vid}")
            r = conn.getresponse()
            self.assertEqual((r.status, r.read()), (404, b'{"error": "not found"}'))
        self.assertEqual(self.bytes_of("Ann", vid, "bytes=0-4"), (206, b"video"))

    def test_nothing_secret_shows(self):
        self.save_key()
        self.watch(self.rd.put(magnet(1), "A", ("a.mkv", FILM)))
        vid = self.playable()[0]["id"]
        self.rd.fail["unrestrict"] = [(503, 25, {})]
        self.watch(self.rd.put(magnet(2), "B", ("b.mkv", FILM)))
        self.playable(2)
        shown = json.dumps(
            [self.req("Ann", "GET", p)[1] for p in ("/api/state", f"/api/video/episode?id={vid}")]
        )
        for f in self.dir.rglob("*"):
            if f.is_file():
                shown += f.name + f.read_bytes().decode("latin-1")
        self.assertNotIn(SECRET, shown)
        self.assertNotIn(KEY, shown)
        for f in self.rd.fetched:  # the key goes to the API only
            self.assertNotIn("Authorization", f["headers"])

    def test_a_removed_or_disabled_account(self):
        self.acc.add("Bea", PW, admin=True)
        self.save_key("Bea")
        self.watch(self.rd.put(magnet(1), "A", ("a.mkv", FILM)), who="Bea")
        vid = self.playable(who="Bea")[0]["id"]
        bea = next(u["id"] for u in self.acc.users() if u["name"] == "Bea")
        remotes = self.core.states["video"].remotes
        self.assertTrue(remotes.owned(vid, bea))
        self.acc.remove("Bea")
        self.acc.add("Cy", PW)
        self.assertEqual(next(u["id"] for u in self.acc.users() if u["name"] == "Cy"), bea)  # the same number
        self.assertFalse(remotes.owned(vid, bea))

    def test_full_puts_the_magnet_back(self):
        self.save_key()
        with mock.patch("videoshelf.remote.ITEMS_MAX", 1):
            link = self.rd.put(magnet(1), "A", ("a.mkv", FILM), ("b.mkv", FILM))
            self.watch(link)
            item = self.state("choose")
            self.req("Ann", "POST", "/api/debrid/pick", {"id": item["id"], "files": [1, 2]})
            self.assertIn("at most 1 videos", self.state("failed")["message"])
            self.assertEqual(self.videos(), [])  # all of them, or none

    def test_a_waiting_one_survives_a_restart(self):
        self.save_key()
        link = self.rd.put(magnet(1), "A", ("a.mkv", FILM), ("b.mkv", FILM))
        self.watch(link)
        item = self.state("choose")
        self.close()
        self.open()
        self.assertTrue(self.items()[0]["watch"])
        self.req("Ann", "POST", "/api/debrid/pick", {"id": item["id"], "files": [2]})
        self.assertEqual(self.playable()[0]["name"], "b.mkv")

    def test_needs_video_watch(self):
        self.save_key()
        perms = json.dumps(["download", "debrid.use"])
        self.acc._x("UPDATE roles SET perms_json = ? WHERE name = 'Member'", (perms,))
        self.save_key("Mo")
        d = self.debrid("Mo")
        self.assertEqual((d["watch"], d["videos"]), (False, []))
        self.assertEqual(self.watch("https://host.example/a", who="Mo")[0], 403)
        self.assertEqual(
            self.req("Ann", "POST", "/api/debrid/add", {"links": ["https://a.b/c"], "watch": 1})[0], 400
        )


class WiringTests(WatchBase):
    def test_event_priorities(self):
        have = self.core.events.priorities()
        for event in ("video.remote", "video.remotes", "video.remote_remove"):
            self.assertEqual(have[event], [(10, "video")])


class OffTests(WatchBase):
    REMOTE = 0

    def test_off_by_default(self):
        self.save_key()
        self.assertEqual((self.debrid()["watch"], self.debrid()["videos"]), (False, []))
        status, r = self.watch("https://host.example/a")[:2]
        self.assertEqual((status, "turned off" in r["error"]), (400, True))

    def test_without_video(self):
        self.close()
        self.open(video=False)
        self.save_key()
        self.assertFalse(self.debrid()["watch"])
        self.assertEqual(self.watch("https://host.example/a")[0], 400)


if __name__ == "__main__":
    unittest.main()
