import assert from "node:assert/strict";
import { test } from "node:test";
import { backupText, checkRows, driveRows, versionRows } from "../src/statusrows.js";

const GB = 1024 ** 3;

test("checks: problems first, then warnings, what passed apart", () => {
  const r = checkRows([{ level: "ok", text: "a" }, { level: "warn", text: "b" }, { level: "fail", text: "c" }, { level: "warn", text: "d" }]);
  assert.deepEqual(r.bad.map(c => c.text), ["c", "b", "d"]);
  assert.deepEqual(r.passed.map(c => c.text), ["a"]);
  assert.equal(r.summary, "1 problem, 2 warnings");
});

test("checks: all passed", () => {
  const r = checkRows([{ level: "ok", text: "a" }, { level: "ok", text: "b" }]);
  assert.deepEqual([r.bad, r.summary], [[], "All 2 checks passed."]);
});

test("a drive: how full it is, and a folder with two uses once", () => {
  const folders = [{ label: "Library", path: "/m/a" }, { label: "Downloads", path: "/m/b" }, { label: "Watch folder", path: "/m/b" }];
  const [d] = driveRows([{ mount: "/m", total: 200 * GB, free: 50 * GB, folders }]);
  assert.deepEqual([d.pct, d.text], [75, "50.0 GB free of 200.0 GB"]);
  assert.deepEqual(d.folders, [{ path: "/m/a", labels: ["Library"] }, { path: "/m/b", labels: ["Downloads", "Watch folder"] }]);
});

test("folders without a path are counted for each library", () => {
  const folders = [{ label: "Library", path: null }, { label: "Library", path: null }, { label: "Games", path: null }, { label: "Downloads", path: "/d" }];
  const [d] = driveRows([{ mount: "/", total: 2, free: 1, folders }]);
  assert.deepEqual(d.folders.map(f => [f.labels.join(), f.path]), [["Library", "2 folders"], ["Games", "1 folder"], ["Downloads", "/d"]]);
});

test("a full drive, a big one, and one that reports nothing", () => {
  const text = (total, free) => { const [d] = driveRows([{ mount: "/", total, free, folders: [] }]); return [d.pct, d.text]; };
  assert.deepEqual(text(10 * GB, 0), [100, "0 B free of 10.0 GB"]);
  assert.deepEqual(text(4096 * GB, 1024 * GB), [75, "1.0 TB free of 4.0 TB"]);
  assert.equal(driveRows([{ mount: null, total: 1, free: 1, folders: [] }])[0].mount, "A drive"); // it is a folder this person may not see
  assert.deepEqual(text(0, 0), [0, "0 B free of 0 B"]);
});

test("backups", () => {
  assert.equal(backupText({ count: 0, last: null }, 1e6), "No backup yet.");
  assert.match(backupText({ count: 1, last: 1e6 - 7200 }, 1e6), /^The newest was made 2 hours ago \(.+\)\. 1 backup kept\.$/);
  assert.equal(backupText({ count: 3, last: null }, 1e6), "3 backups kept."); // a folder whose name isn't a time
});

test("versions: a restart after an update, a wrong one, one that isn't there", () => {
  const rows = versionRows([
    { name: "harbor", running: "1.0", pinned: null, disk: "1.0" },
    { name: "a", running: "1.0", pinned: "1.0", disk: "1.1" },
    { name: "b", running: "1.0", pinned: "1.2", disk: "1.0" },
    { name: "c", running: null, pinned: "1.0", disk: null },
  ]);
  assert.deepEqual(rows.map(r => [r.running, r.note, r.bad]), [
    ["1.0", "", false],
    ["1.0", "1.1 is installed: restart harbor to use it", false],
    ["1.0", "harbor needs 1.2", true],
    ["–", "not installed", true],
  ]);
});

test("a drive with less free than downloads leave is low", () => {
  const row = keep => { const [d] = driveRows([{ mount: "/", total: 10 * GB, free: 4 * GB, folders: [] }], keep); return [d.low, d.text]; };
  assert.deepEqual(row(5 * GB), [true, "4.0 GB free of 10.0 GB, under the 5.0 GB to keep free"]);
  assert.deepEqual([row(4 * GB)[0], row(0)[0], row(undefined)[0]], [false, false, false]);
});
