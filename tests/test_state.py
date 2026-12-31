"""Tests for keeping unfinished jobs across restarts (harbor/state.py)."""

import json
import os
import stat
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from helpers import FileServer, comic_entries, make_zip

from dlqueue import download
from dlqueue.download import Auth, DownloadQueue
from harbor.app import build
from harbor.perms import JobOwners
from harbor import state
from harbor.state import QueueStore

KEY = FileServer.KEY


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.state_file = self.dir / "state" / "queue.json"
        self.files_server = FileServer()
        self.queues = []
        self.stores = []

    def tearDown(self):
        for store in self.stores:
            store.enabled = False  # no scheduled save after the folder is gone
        for q in self.queues:
            q.shutdown()
        self.files_server.close()
        self.tmp.cleanup()

    def start(self, paused=True, owners=None, delay=None, games_of=None):
        store = QueueStore(self.state_file) if delay is None else QueueStore(self.state_file, delay)
        cq, dq = build(
            jobs=1,
            image_threads=1,
            downloads=1,
            timeout=10,
            retries=0,
            on_change=store.on_change,
            games_of=games_of,
            keep_parts=True,
        )
        store.attach(cq, dq, owners)
        self.stores.append(store)
        self.queues += [dq, cq]
        cq.set_paused(paused)
        dq.set_paused(paused)
        return store, cq, dq

    def stop(self, store, cq, dq):
        """What `harbor ui` does on shutdown."""
        store.save()
        store.enabled = False
        dq.shutdown()
        cq.shutdown()

    def saved(self):
        return json.loads(self.state_file.read_text())

    def test_saves_unfinished_jobs_without_the_key(self):
        owners = JobOwners()
        store, cq, dq = self.start(owners=owners)
        make_zip(self.dir / "A.zip", comic_entries())
        with owners.adding("convert", cq, 7):  # what an add through the API does
            cq.add([self.dir / "A.zip"], 70, delete_original=False, method=2)
        with owners.adding("download", dq, 8):
            dq.add(
                [self.files_server.base + "/secure/x.zip"],
                self.dir,
                Auth("bearer", KEY),
                after={"quality": 60},
            )
        dq.add([self.files_server.base + "/secure/y.zip"], self.dir, Auth("query", KEY, "api_key"))
        store.flush()
        data = self.saved()
        self.assertEqual(
            data["convert"],
            [
                {
                    "path": str((self.dir / "A.zip").resolve()),
                    "quality": 70,
                    "delete_original": False,
                    "overwrite": False,
                    "method": 2,
                    "owner": 7,
                }
            ],
        )
        self.assertEqual([d["auth_mode"] for d in data["downloads"]], ["bearer", "query"])
        self.assertEqual([d["owner"] for d in data["downloads"]], [8, None])
        self.assertEqual(data["downloads"][0]["after"]["quality"], 60)
        self.assertNotIn(KEY, self.state_file.read_text())
        self.assertEqual(stat.S_IMODE(os.stat(self.state_file).st_mode), 0o600)

    def test_changes_are_saved_in_batches_with_their_owner(self):
        owners = JobOwners()
        _store, cq, _dq = self.start(owners=owners, delay=2)  # long enough to see nothing saved yet
        for name in ("A", "B"):
            make_zip(self.dir / f"{name}.zip", comic_entries())
        with owners.adding("convert", cq, 7):  # the add's change is seen before its owner is set
            cq.add([self.dir / "A.zip", self.dir / "B.zip"], 70)
        self.assertFalse(self.state_file.exists())  # not saved per change
        deadline = time.monotonic() + 10
        while not self.state_file.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertEqual([c["owner"] for c in self.saved()["convert"]], [7, 7])

    def test_no_save_once_disabled(self):
        store, cq, _dq = self.start()
        make_zip(self.dir / "A.zip", comic_entries())
        cq.add([self.dir / "A.zip"], 70)  # schedules a save
        store.enabled = False  # what shutdown does before stopping the queues
        store.flush()
        time.sleep(store.delay + 0.3)
        self.assertFalse(self.state_file.exists())

    def test_finished_and_cancelled_jobs_are_dropped(self):
        store, _cq, dq = self.start(paused=False)
        (_job,), _ = dq.add([self.files_server.base + "/files/x/a.bin"], self.dir)
        dq.wait_idle()
        dq.set_paused(True)
        (job2,), _ = dq.add([self.files_server.base + "/files/x/b.bin"], self.dir)
        dq.cancel(job2.id)
        store.flush()
        self.assertEqual(self.saved()["downloads"], [])

    def test_restore_after_restart(self):
        store, cq, dq = self.start()
        make_zip(self.dir / "A.zip", comic_entries())
        cq.add([self.dir / "A.zip"], 70, delete_original=False, method=1)
        dq.add([self.files_server.base + "/secure/Ch.zip"], self.dir, Auth("header", KEY, "X-API-Key"))
        dq.add([self.files_server.base + "/files/x/free.zip"], self.dir, after={"convert": False})
        self.stop(store, cq, dq)

        store2, cq2, dq2 = self.start()
        notes = store2.restore(api_key=KEY)
        self.assertEqual(notes, ["restored 3 unfinished job(s) from the last run"])
        (conv,) = cq2.jobs()
        self.assertEqual((conv.quality, conv.method, conv.delete_original), (70, 1, False))
        dls = dq2.jobs()
        self.assertEqual([d.auth.mode for d in dls], ["header", "none"])
        self.assertEqual(dls[0].auth.key, KEY)
        self.assertEqual(dls[1].after["convert"], False)
        dq2.set_paused(False)
        dq2.wait_idle()
        self.assertEqual([d.state for d in dls], ["done", "done"])

    def test_restore_keeps_the_lane(self):
        from dlqueue.download import Lane

        store, cq, dq = self.start()
        dq.set_lanes([Lane("manga"), Lane("books")])
        dq.add([self.files_server.base + "/files/x/a.zip"], self.dir, lane="manga")
        dq.add([self.files_server.base + "/files/x/b.zip"], self.dir, lane="books")
        self.stop(store, cq, dq)
        self.assertEqual([d["lane"] for d in self.saved()["downloads"]], ["manga", "books"])

        store2, _cq2, dq2 = self.start()
        dq2.set_lanes([Lane("manga")])  # "books" was removed while harbor was stopped
        notes = store2.restore()
        self.assertEqual([d.lane for d in dq2.jobs()], ["manga", ""])
        self.assertTrue(
            any("download lane 'books' is gone; queued without a lane" in n for n in notes), notes
        )

    def test_restore_keeps_add_to_games_or_notes_its_folder_is_gone(self):
        from unittest import mock

        lib = mock.Mock()
        lib.roots.return_value = [{"id": 1, "path": "/g1"}, {"id": 2, "path": "/g2"}]
        store, cq, dq = self.start(games_of=lambda: lib)
        dq.add([self.files_server.base + "/files/x/a.zip"], self.dir, after={"games": {"root": 1}})
        dq.add([self.files_server.base + "/files/x/b.zip"], self.dir, after={"games": {"root": 2}})
        self.stop(store, cq, dq)
        self.assertEqual([d["after"]["games"] for d in self.saved()["downloads"]], [{"root": 1}, {"root": 2}])

        lib.roots.return_value = [{"id": 1, "path": "/g1"}]  # folder 2 was removed while stopped
        store2, _cq2, dq2 = self.start(games_of=lambda: lib)
        notes = store2.restore()
        a, b = dq2.jobs()
        self.assertEqual((a.after.get("games"), a.after["convert"]), ({"root": 1}, False))
        self.assertEqual((b.after.get("games"), b.after["convert"]), (None, False))
        self.assertTrue(any("b.zip: its games folder is gone" in n for n in notes), notes)

    def test_running_job_comes_back_and_stale_part_is_removed(self):
        store, _cq, dq = self.start(paused=False)
        (job,), _ = dq.add([self.files_server.base + "/slow"], self.dir)
        while job.done == 0:
            time.sleep(0.05)
        store.save()  # a hard kill now would leave this file and a .part
        (self.dir / "slow.part").write_bytes(b"stale")  # simulate the .part a hard kill leaves
        store.enabled = False
        dq.shutdown()
        self.assertEqual(self.saved()["downloads"][0]["filename"], "slow")

        store2, _cq2, dq2 = self.start()
        store2.restore()
        self.assertFalse((self.dir / "slow.part").exists())
        self.assertEqual(len(dq2.jobs()), 1)

    HALF = len(FileServer.RESUME_BODY) // 2  # where /resume cuts the first request off

    def half_way(self, auth=None):
        """Harbor stopped while a download was half done. The path of its ``.part``."""
        store, cq, dq = self.start(paused=False)
        dq.retries, dq.backoff = 5, 30
        with mock.patch.object(download, "SAFE_BYTES", 1024):
            (job,), _ = dq.add([self.files_server.base + "/resume/big.bin"], self.dir, auth)
            deadline = time.time() + 10
            while not job.message.startswith("retry") and time.time() < deadline:
                time.sleep(0.02)
        self.stop(store, cq, dq)
        self.assertEqual(
            self.saved()["downloads"][0]["resume"],
            {"filename": "big.bin", "size": self.HALF, "validator": '"v1"'},
        )
        return self.dir / "big.bin.part"

    def finish(self, dq):
        dq.set_paused(False)
        dq.wait_idle()
        self.assertEqual([j.state for j in dq.jobs()], ["done"], [j.message for j in dq.jobs()])
        self.assertEqual((self.dir / "big.bin").read_bytes(), self.files_server.body)
        self.assertFalse((self.dir / "big.bin.part").exists())
        return self.files_server.requests[-1]["headers"].get("Range")

    def test_a_download_carries_on_after_a_restart(self):
        self.assertTrue(self.half_way().exists())
        store, _cq, dq = self.start()
        store.restore()
        self.assertEqual(self.finish(dq), f"bytes={self.HALF}-")
        store.flush()
        self.assertEqual(self.saved()["downloads"], [])

    def test_a_waiting_download_keeps_its_place_over_a_second_restart(self):
        part = self.half_way()
        store, cq, dq = self.start()  # paused: its turn doesn't come
        store.restore()
        self.stop(store, cq, dq)
        self.assertTrue(part.exists())
        store, _cq, dq = self.start()
        store.restore()
        self.assertEqual(self.finish(dq), f"bytes={self.HALF}-")

    def test_a_kill_right_after_start_up_loses_nothing(self):
        part = self.half_way()
        before = self.saved()
        store, _cq, _dq = self.start()
        store.restore()  # then a kill: nothing is stopped or saved again
        self.assertEqual(self.saved()["downloads"], before["downloads"])
        self.assertEqual(part.stat().st_size, self.HALF)

    def test_a_given_up_safe_point_is_saved_before_the_file_is_overwritten(self):
        part = self.half_way()
        self.files_server.etag, self.files_server.body = '"v2"', b"new" * 90000
        store, _cq, dq = self.start(delay=60)  # so no batched save can be the one that did it
        store.restore()
        self.assertEqual(self.saved()["downloads"][0]["resume"]["size"], self.HALF)
        seen = []
        real = DownloadQueue._take

        def take(q, job, n):  # called with the first chunk, before it is written
            seen.append((self.saved()["downloads"][0]["resume"], job.message))
            return real(q, job, n)

        with mock.patch.object(DownloadQueue, "_take", take):
            self.finish(dq)
        self.assertEqual(seen[0], (None, "starting over: the file changed on the server"))
        self.assertFalse(part.exists())

    def test_a_download_that_isnt_restored_leaves_no_part(self):
        part = self.half_way(Auth("bearer", KEY))
        store, _cq, dq = self.start()
        notes = store.restore("")  # its key is gone
        self.assertTrue(any("API key" in n for n in notes), notes)
        self.assertEqual((dq.jobs(), part.exists()), ([], False))

    def test_a_download_waits_for_a_folder_that_isnt_there(self):
        self.half_way()
        data = self.saved()
        drive, unplugged = self.dir / "drive", self.dir / "unplugged"
        unplugged.mkdir()
        (self.dir / "big.bin.part").rename(unplugged / "big.bin.part")
        data["downloads"][0]["dest_dir"] = str(drive)
        self.state_file.write_text(json.dumps(data))
        for _ in range(2):  # two starts without the drive
            store, cq, dq = self.start()
            notes = store.restore()
            self.assertTrue(any("kept until its folder is back" in n for n in notes), notes)
            self.assertEqual(dq.jobs(), [])
            self.stop(store, cq, dq)
            self.assertEqual(self.saved()["downloads"], data["downloads"])
        unplugged.rename(drive)
        store, _cq, dq = self.start()
        store.restore()
        dq.set_paused(False)
        dq.wait_idle()
        self.assertEqual((drive / "big.bin").read_bytes(), FileServer.RESUME_BODY)
        self.assertEqual(self.files_server.requests[-1]["headers"]["Range"], f"bytes={self.HALF}-")
        store.flush()
        self.assertEqual(self.saved()["downloads"], [])

    @unittest.skipIf(os.geteuid() == 0, "root reads every folder")
    def test_a_folder_that_cant_be_read_doesnt_stop_harbor(self):
        self.half_way()
        data = self.saved()
        locked = self.dir / "locked"
        (locked / "in").mkdir(parents=True)
        first = data["downloads"][0]
        data["downloads"] = [first | {"dest_dir": str(locked / "in")}, first]
        self.state_file.write_text(json.dumps(data))
        store, _cq, dq = self.start()
        locked.chmod(0)
        try:
            notes = store.restore()
        finally:
            locked.chmod(0o700)
        self.assertTrue(any("kept until its folder is back" in n for n in notes), notes)
        self.assertEqual(self.finish(dq), f"bytes={self.HALF}-")  # the one after it is restored
        store.flush()
        self.assertEqual(self.saved()["downloads"], data["downloads"][:1])

    def test_a_kept_record_never_removes_a_newer_downloads_file(self):
        part = self.half_way()
        data = self.saved()
        data["downloads"].append(
            data["downloads"][0] | {"resume": {**data["downloads"][0]["resume"], "size": 5}}
        )
        self.state_file.write_text(json.dumps(data))  # the same link twice: added again meanwhile
        store, _cq, dq = self.start()
        store.restore()
        self.assertTrue(part.exists())
        self.assertEqual(self.finish(dq), f"bytes={self.HALF}-")

    def test_without_restoring_the_kept_files_are_removed(self):
        part = self.half_way()
        store, _cq, dq = self.start()
        self.assertEqual(store.discard(), [])
        self.assertEqual((part.exists(), dq.jobs()), (False, []))

    def test_a_failed_save_stops_nobody_and_is_tried_again(self):
        self.half_way()
        store, _cq, dq = self.start(delay=0.05)
        store.restore()
        states = []

        def changed(job):  # as harbor does: the history is told after the store
            store.on_change(job)
            states.append(job.state)

        dq.on_change = changed
        real, failed = os.replace, []

        def replace(a, b):
            if failed or threading.current_thread().name.startswith("download"):
                failed.append(1)  # the save made at once, by the download's own thread, then the next
            if 0 < len(failed) < 3:
                raise OSError("disk full")
            return real(a, b)

        with (
            mock.patch("harbor.state.os.replace", replace),
            mock.patch.object(state, "SAVE_RETRY", 0.05),
            mock.patch("builtins.print"),
        ):
            self.finish(dq)
            deadline = time.time() + 5
            while (self.saved()["downloads"] or states[-1] != "done") and time.time() < deadline:
                time.sleep(0.02)
        self.assertGreaterEqual(len(failed), 3)  # failed twice in a row
        self.assertEqual(states[-1], "done")
        self.assertEqual(self.saved()["downloads"], [])

    def test_a_safe_point_given_up_during_a_save_isnt_written(self):
        self.half_way()
        store, _cq, dq = self.start()
        store.restore()
        (job,) = dq.jobs()
        store._resumable.clear()

        class Ids(set):
            def add(self, x):  # the download gives it up at the worst moment
                super().add(x)
                job.resume = None

        store._resumable = Ids()
        store.save()
        self.assertIsNone(self.saved()["downloads"][0]["resume"])

    def test_a_damaged_safe_point_starts_over(self):
        for bad in ({"filename": "../../x", "size": 5, "validator": "v"}, {"size": 5}, "x"):
            with self.subTest(bad=bad):
                part = self.half_way()
                data = self.saved()
                data["downloads"][0]["resume"] = bad
                self.state_file.write_text(json.dumps(data))
                store, _cq, dq = self.start()
                store.restore()
                self.assertFalse(part.exists())
                self.assertIsNone(self.finish(dq))
                (self.dir / "big.bin").unlink()
                self.files_server.counts.clear()

    def test_download_needing_a_key_without_env_key(self):
        store, cq, dq = self.start()
        dq.add([self.files_server.base + "/secure/x.zip"], self.dir, Auth("bearer", "typed-in-page"))
        self.stop(store, cq, dq)
        store2, _cq2, dq2 = self.start()
        notes = store2.restore(api_key="")
        self.assertEqual(dq2.jobs(), [])
        self.assertIn("isn't kept across restarts", notes[0])
        self.assertEqual(self.saved()["downloads"], [])  # saved again after restoring

    def test_missing_archive_is_a_note(self):
        store, cq, dq = self.start()
        make_zip(self.dir / "A.zip", comic_entries())
        cq.add([self.dir / "A.zip"], 80)
        self.stop(store, cq, dq)
        (self.dir / "A.zip").unlink()
        store2, cq2, _ = self.start()
        notes = store2.restore()
        self.assertEqual(cq2.jobs(), [])
        self.assertIn("not restored: conversion of", notes[0])

    def test_unreadable_file_is_moved_aside(self):
        self.state_file.parent.mkdir(parents=True)
        self.state_file.write_text("{not json")
        store, _, _ = self.start()
        self.assertEqual(store.restore(), [])
        self.assertTrue(self.state_file.with_name("queue.json.bad").exists())

    def test_no_file_is_fine(self):
        store, _, _ = self.start()
        self.assertEqual(store.restore(), [])


class ModuleOffTests(unittest.TestCase):
    """A queue whose module is off (HARBOR_CONVERT / HARBOR_DOWNLOAD=false): its saved jobs wait."""

    setUp, tearDown, start, stop, saved = (
        StoreTests.setUp,
        StoreTests.tearDown,
        StoreTests.start,
        StoreTests.stop,
        StoreTests.saved,
    )

    def bare(self, convert=True):
        """Paused queues with no store of their own; ``convert=False``: no Convert module, as with
        HARBOR_CONVERT=false (the download queue alone, and no convert queue)."""
        if convert:
            cq, dq = build(jobs=1, image_threads=1, downloads=1, timeout=10, retries=0)
        else:
            from harbor.events import Events
            from harbor.modules import download

            cq, dq = (
                None,
                download.make_queue(
                    Events(),
                    workers=1,
                    timeout=10,
                    retries=0,
                    off={"convert": "Convert is off (HARBOR_CONVERT)"},
                ),
            )
        self.queues += [q for q in (dq, cq) if q is not None]
        for q in (cq, dq):
            if q is not None:
                q.set_paused(True)
        return cq, dq

    def test_saved_jobs_wait_for_their_module(self):
        store, cq, dq = self.start()
        make_zip(self.dir / "A.zip", comic_entries())
        cq.add([self.dir / "A.zip"], 70, delete_original=False)
        dq.add([self.files_server.base + "/files/x.zip"], self.dir, after={"convert": False})
        self.stop(store, cq, dq)
        saved = self.saved()

        off = QueueStore(self.state_file)  # Convert off: no convert queue
        self.stores.append(off)
        _, dq2 = self.bare(convert=False)
        off.attach(None, dq2)
        notes = off.restore()
        self.assertIn("1 saved conversion(s) wait until HARBOR_CONVERT is on again", notes)
        self.assertEqual(len(dq2.jobs()), 1)
        off.save()
        self.assertEqual(self.saved()["convert"], saved["convert"])  # written back as it was
        off.enabled = False

        both = QueueStore(self.state_file)  # on again: the conversion comes back
        self.stores.append(both)
        cq3, dq3 = self.bare()
        both.attach(cq3, dq3)
        both.restore()
        self.assertEqual([j.path for j in cq3.jobs()], [str(self.dir / "A.zip")])

    def test_download_asking_for_a_module_that_is_off_is_only_saved(self):
        store, cq, dq = self.start()
        dq.add([self.files_server.base + "/files/x.zip"], self.dir, after={"convert": True, "quality": 70})
        self.stop(store, cq, dq)
        again = QueueStore(self.state_file)
        self.stores.append(again)
        _, dq2 = self.bare(convert=False)
        again.attach(None, dq2)
        again.off = {"convert": "Convert is off (HARBOR_CONVERT)"}
        notes = again.restore()
        self.assertTrue(
            any("Convert is off (HARBOR_CONVERT); the file will only be saved" in n for n in notes)
        )
        (job,) = dq2.jobs()
        self.assertFalse(job.after.get("convert"))


if __name__ == "__main__":
    unittest.main()
