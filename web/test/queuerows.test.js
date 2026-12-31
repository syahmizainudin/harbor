import assert from "node:assert/strict";
import { test } from "node:test";
import { activity, convertRow, convertRows, counts, debridRow, downloadRow, downloadRows, FILTERS, historyRow, lowSpaceRows, pausedQueues, shown, stripLine, videoRow } from "../src/queuerows.js";

const dl = o => ({ id: 1, name: "a.zip", url: "https://x.test/a.zip", dest_dir: "/d", after: {}, lane: "", auth_ref: "", auth_mode: "none", state: "queued", done: 0, total: 0, message: "", output: null, linked_id: null, finished_at: null, ...o });
const cv = o => ({ id: 1, name: "a.zip", path: "/d/a.zip", quality: 80, method: 4, delete_original: false, state: "queued", done: 0, total: 0, bytes_in: 0, bytes_out: 0, message: "", kept: [], finished_at: null, ...o });
const rd = o => ({ id: 1, name: "Show", state: "new", progress: 0, message: "", files: 0, dest_dir: "/d", watch: false, lane: "", ...o });
const brief = r => [r.flag, r.word, r.group, r.acts.map(a => a.label).join()];
const post = r => r.acts.map(a => `${a.path} ${a.body.id}`).join();

test("a download in each state", () => {
  assert.deepEqual(brief(downloadRow(dl({}))), ["wait", "Waiting", "waiting", "Cancel"]);
  assert.deepEqual(brief(downloadRow(dl({ state: "running" }))), ["run", "Downloading", "running", "Cancel"]);
  assert.deepEqual(brief(downloadRow(dl({ state: "done" }))), ["done", "Done", "finished", ""]);
  assert.deepEqual(brief(downloadRow(dl({ state: "skipped" }))), ["skip", "Skipped", "finished", ""]);
  assert.deepEqual(brief(downloadRow(dl({ state: "failed" }))), ["fail", "Failed", "need", "Retry"]);
  assert.deepEqual(brief(downloadRow(dl({ state: "cancelled" }))), ["cancel", "Cancelled", "finished", "Retry"]);
  assert.deepEqual(brief(downloadRow(dl({ state: "resting" }))), ["wait", "Resting", "waiting", ""]); // one this page doesn't know
});

test("a download's bar: a share, unknown without a size, none unless it runs", () => {
  assert.equal(downloadRow(dl({ state: "running", done: 50, total: 200 })).pct, 25);
  assert.equal(downloadRow(dl({ state: "running", done: 50 })).pct, null);
  assert.equal(downloadRow(dl({ state: "done", done: 50, total: 50 })).pct, undefined);
});

test("stages: only when there is more than one", () => {
  const st = o => { const r = downloadRow(dl(o), o.c); return [r.stages.join(">"), r.stages[r.now]]; };
  assert.deepEqual(st({}), ["", undefined]);
  assert.deepEqual(st({ after: { convert: true } }), ["Download>Convert", "Download"]);
  assert.deepEqual(st({ after: { convert: true }, name: "a.pdf" }), ["", undefined]);
  assert.deepEqual(st({ after: { convert: true }, state: "done" }), ["", undefined]); // it wasn't an archive after all
  assert.deepEqual(st({ auth_ref: "debrid", after: { convert: true } }), ["Real-Debrid>Download>Convert", "Download"]);
  assert.deepEqual(st({ auth_ref: "debrid", after: { convert: true }, name: "T3X1" }), ["Real-Debrid>Download>Convert", "Download"]); // not named yet
  assert.deepEqual(st({ auth_ref: "debrid" }), ["Real-Debrid>Download", "Download"]);
  assert.deepEqual(st({ state: "done", linked_id: 7, c: cv({ id: 7 }) }), ["Download>Convert", "Convert"]);
});

test("a finished download follows its conversion, and its button acts on the conversion", () => {
  const f = o => downloadRow(dl({ id: 3, state: "done", linked_id: 7, message: "saved; queued for conversion" }), cv({ id: 7, ...o }));
  assert.deepEqual([...brief(f({})), post(f({}))], ["wait", "Waiting to convert", "waiting", "Cancel", "/api/cancel 7"]);
  assert.deepEqual(brief(f({ state: "running", done: 1, total: 4 })), ["run", "Converting", "running", "Cancel"]);
  assert.equal(f({ state: "running", done: 1, total: 4 }).pct, 25);
  const bad = f({ state: "failed", message: "not a zip" });
  assert.deepEqual([...brief(bad), bad.text, bad.tone, post(bad)], ["fail", "Conversion failed", "need", "Retry", "not a zip", "bad", "/api/retry 7"]);
  assert.deepEqual(brief(f({ state: "cancelled" })), ["cancel", "Conversion cancelled", "finished", "Retry"]);
  assert.deepEqual([...brief(f({ state: "done" })), f({ state: "done" }).text], ["done", "Done", "finished", "", ""]);
  assert.equal(f({ state: "skipped", message: "already all WebP" }).text, "not converted, already all WebP");
  const gone = downloadRow(dl({ state: "done", linked_id: 7, message: "saved; queued for conversion" }));
  assert.deepEqual([gone.word, gone.text, gone.links.length], ["Done", "its conversion is no longer in the Convert queue", 0]);
});

test("a file that was saved but not handed on says so, without a Retry that would download it again", () => {
  const r = downloadRow(dl({ state: "done", message: "saved; not added to Games: Games is off" }));
  assert.deepEqual([r.word, r.text, r.tone, r.group, r.acts.length], ["Saved", "not added to Games: Games is off", "warn", "finished", 0]);
  assert.equal(downloadRow(dl({ state: "done", message: "saved" })).text, "");
  assert.equal(downloadRow(dl({ state: "cancelled", message: "cancelled" })).text, "");
});

test("what an open row shows", () => {
  const f = Object.fromEntries(downloadRow(dl({ lane: "night", auth_mode: "bearer", output: "/d/a.zip", after: { convert: true, quality: 80, method: 4, delete_original: true } })).facts);
  assert.deepEqual(f, { From: "https://x.test/a.zip", Folder: "/d", "Saved as": "/d/a.zip", Lane: "night", "API key": "sent as bearer", Then: "convert to WebP at 80%, effort 4, the downloaded .zip deleted once the .cbz is checked" });
  const c = Object.fromEntries(convertRow(cv({ state: "done", deleted: "/d/a.zip", kept: Array.from({ length: 22 }, (_, i) => "f" + i) })).facts);
  assert.equal(c.Settings, "WebP at 80%, effort 4, the original kept");
  assert.equal(c.Deleted, "a.zip");
  assert.match(c["Kept as they were"], /f19 and 2 more$/);
});

test("Real-Debrid: every state, and only choosing and failing need you", () => {
  const w = s => brief(debridRow(rd({ state: s, files: 8 })));
  for (const [s, word] of [["new", "Sending"], ["preparing", "Reading"], ["picked", "Starting"], ["fetching", "Fetching"]]) assert.deepEqual(w(s), ["run", word, "running", "Remove"]);
  assert.deepEqual(w("choose"), ["you", "Choose files", "need", "Choose files"]);
  assert.deepEqual(w("failed"), ["fail", "Failed", "need", "Retry"]);
  assert.deepEqual(debridRow(rd({ state: "choose" })).more.map(a => a.path), ["/api/debrid/remove"]);
  assert.equal(debridRow(rd({ state: "choose" })).files.id, 1);
  assert.equal(debridRow(rd({ state: "fetching", progress: 40 })).pct, 40);
  assert.deepEqual(debridRow(rd({ watch: true })).stages, ["Real-Debrid", "Watch"]);
});

test("a video: running until all of it is here, playable before that", () => {
  const v = o => videoRow({ id: -4, name: "E1", state: "playable", size: 100, arrived: 35, message: "", ...o });
  assert.deepEqual([...brief(v({})), v({}).pct, v({}).acts[0].hash], ["done", "Ready to play", "running", "Play", 35, "#/play/-4"]);
  assert.deepEqual([v({ arrived: 100 }).group, v({ arrived: 100 }).pct], ["finished", undefined]);
  assert.deepEqual(brief(v({ state: "preparing", size: 0, arrived: 0 })), ["run", "Getting ready", "running", "Remove"]);
  assert.deepEqual([...brief(v({ state: "failed" })), v({ state: "failed" }).acts[0].ask], ["fail", "Failed", "need", "Remove", ""]);
});

test("the list: needs you, running, waiting in order, finished newest first; keys never collide", () => {
  const rows = downloadRows({
    debrid: { items: [rd({ state: "choose" }), rd({ id: 2, state: "fetching" })], videos: [{ id: 1, name: "V", state: "playable", size: 9, arrived: 9 }] },
    downloads: [dl({ id: 1 }), dl({ id: 2, state: "done", finished_at: 10 }), dl({ id: 3, state: "failed", finished_at: 9 }), dl({ id: 4, state: "running" }), dl({ id: 5 }), dl({ id: 6, state: "done", finished_at: 20 })],
    jobs: [cv({ id: 1 })],
  });
  assert.deepEqual(rows.map(r => r.key), ["r1", "d3", "r2", "d4", "d1", "d5", "v1", "d6", "d2"]);
  assert.deepEqual(counts(rows), { all: 9, need: 2, running: 2, waiting: 2, finished: 3 });
  assert.deepEqual(downloadRows(null), []);
  assert.deepEqual(convertRows({ downloads: [] }), []); // Convert off
});

test("filters, and an open row stays in one it has left", () => {
  const rows = convertRows({ jobs: [cv({ id: 1 }), cv({ id: 2, state: "failed" })] }), none = new Set();
  assert.deepEqual(FILTERS.map(([f]) => shown(rows, f, none).length), [2, 1, 0, 1, 0]);
  assert.deepEqual(shown(rows, "running", new Set(["c2"])).map(r => r.key), ["c2"]);
});

test("a finished job from the history", () => {
  const r = historyRow({ id: 5, kind: "convert", name: "a.zip", source: "/d/a.zip", output: "/d/a.cbz", state: "done", bytes_in: 2048, bytes_out: 1024, message: "", finished_at: 5 });
  assert.deepEqual([r.word, r.size, r.facts], ["Done", "2.0 KB → 1.0 KB", [["From", "/d/a.zip"], ["Saved as", "/d/a.cbz"]]]);
  assert.equal(r.acts.length, 0);
  assert.equal(historyRow({ id: 6, kind: "download", name: "a", state: "done", message: "saved; queued for conversion" }).text, "sent to Convert");
});

const BOTH = { download: true, convert: true };
test("activity: a chain counts once, finished jobs not at all", () => {
  const st = {
    downloads: [dl({ id: 1, state: "done", linked_id: 1 }), dl({ id: 2, state: "done", linked_id: 2 }), dl({ id: 3, state: "done" }), dl({ id: 4 })],
    jobs: [cv({ id: 1, state: "failed" }), cv({ id: 2, state: "running" }), cv({ id: 3, state: "failed" }), cv({ id: 4, state: "done" })],
    debrid: { items: [rd({ id: 1, state: "choose" })], videos: [] },
  };
  assert.deepEqual(activity(st, BOTH).map(r => [r.key, r.tab]), [["r1", "download"], ["d1", "download"], ["c3", "convert"], ["d2", "download"], ["d4", "download"]]);
  assert.deepEqual(activity(st, { convert: true }).map(r => r.key), ["c1", "c3", "c2"]); // no Downloads tab: the conversions themselves
  const only = activity(st, { download: true });
  assert.deepEqual(only.map(r => r.key), ["r1", "d1", "d2", "d4"]);
  assert.ok(only.every(r => !r.links.length)); // nothing offers a tab this user doesn't have
  assert.deepEqual([activity(st, {}), activity(null, BOTH), activity({ jobs: [] }, BOTH)], [[], [], []]);
});

test("the strip's line", () => {
  const line = (downloads, st = {}) => { const s = { downloads, ...st }, rows = activity(s, BOTH); return stripLine(rows, pausedQueues(s, rows)); };
  assert.equal(line([]), null);
  assert.equal(line([dl({ state: "done" })]), null);
  assert.deepEqual(line([dl({ state: "running", done: 1, total: 4 }), dl({ id: 2, state: "running" }), dl({ id: 3 }), dl({ id: 4, state: "failed" })]),
    { flag: "run", name: "a.zip", pct: 25, rest: "1 more running, 1 waiting", need: "1 needs you" });
  assert.deepEqual(line([dl({}), dl({ id: 2 })], { downloads_paused: true, paused: true }), { flag: "wait", name: "", pct: undefined, rest: "2 waiting, downloads paused", need: "" });
  assert.deepEqual(line([dl({ state: "failed" })]), { flag: "fail", name: "a.zip", pct: undefined, rest: "Failed", need: "1 needs you" });
  assert.deepEqual([line([dl({ state: "failed" }), dl({ id: 2, state: "failed" })])].map(l => [l.need, l.rest]), [["2 need you", ""]]);
});

test("a download that waits for space says what it needs, and when another drive is the short one", () => {
  const r = o => { const x = downloadRow(dl({ waiting: "space", ...o })); return [x.word, x.text, x.group]; };
  const GB = 1024 ** 3;
  assert.deepEqual(r({ lane: "night" }), ["Waiting for space", "", "waiting"]); // the size isn't known yet
  assert.deepEqual(r({ total: 12 * GB }), ["Waiting for space", "needs 12.0 GB", "waiting"]);
  assert.deepEqual(r({ total: 12 * GB, done: 4 * GB, waiting: "space-also" }), ["Waiting for space", "needs 8.0 GB, another drive is short", "waiting"]);
  assert.deepEqual(r({ waiting: "" }), ["Waiting", "", "waiting"]);
  assert.equal(r({ state: "running" })[0], "Downloading");
});

test("a short drive needs you, first, and opens Status where there is an Admin", () => {
  const GB = 1024 ** 3, low = { limit: 5 * GB, held: 1, drives: [{ mount: "/mnt/c", free: 2 * GB, own: false }] };
  const st = { downloads: [dl({ state: "failed", finished_at: 5 }), dl({ id: 2, waiting: "space-also" })], download_low_space: low };
  const rows = activity(st, { download: true, admin: true });
  assert.deepEqual(rows.map(r => r.key), ["s/mnt/c", "d1", "d2"]);
  assert.deepEqual([rows[0].name, rows[0].text, rows[0].section], ["/mnt/c", "2.0 GB free, and 5.0 GB is kept free, so downloads wait", "status"]);
  assert.deepEqual(activity(st, { admin: true }).map(r => r.key), ["s/mnt/c"]); // someone without the Downloads tab
  assert.equal(lowSpaceRows(st, false)[0].section, "");
  const fits = free => lowSpaceRows({ download_low_space: { ...low, drives: [{ mount: "/d", free, own: true }] } }, true)[0].text;
  assert.equal(fits(8 * GB), "8.0 GB free: not enough for a waiting download with 5.0 GB kept free"); // short only for its size
  assert.equal(lowSpaceRows({ download_low_space: { ...low, drives: [{ mount: null, free: 0, own: true }] } }, true)[0].name, "A drive");
  for (const none of [null, {}, { download_low_space: null }, { download_low_space: { ...low, drives: [] } }]) assert.deepEqual(lowSpaceRows(none, true), []);
  assert.deepEqual(pausedQueues(st, rows), ["short of space"]);
  assert.deepEqual(pausedQueues({ ...st, downloads_paused: true }, rows), ["downloads paused", "short of space"]);
});
