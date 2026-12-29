import assert from "node:assert/strict";
import { test } from "node:test";
import { ago, epNumber, FINISHED, finishedJobs, finishedKey, NEW, newCards, nowJobs, playingCards, readingCards, watchingCards } from "../src/homerows.js";

const NOW = 1_800_000_000, HOUR = 3600, DAY = 86400;
const job = (id, state, age, source = "f" + id, kind = "download") => ({ id, state, kind, source, finished_at: NOW - age });
const ids = list => list.map(j => j.id);

test("failures of the last three days come first, then the rest, newest first", () => {
  const got = finishedJobs([job(5, "done", 60), job(4, "failed", HOUR), job(3, "skipped", 2 * HOUR), job(2, "failed", 2 * DAY), job(1, "failed", 9 * DAY)], NOW);
  assert.deepEqual(ids(got), [4, 2, 5, 3, 1]);
});

test("a failure that worked later is left out, and so is a cancelled job", () => {
  const got = finishedJobs([job(4, "done", 60, "a"), job(3, "failed", 90, "a"), job(2, "cancelled", 99), job(1, "failed", 100, "a", "convert")], NOW);
  assert.deepEqual(ids(got), [4, 1].reverse()); // the same path in the other queue is another job
});

test("a file that failed after it once worked stays", () => {
  assert.deepEqual(ids(finishedJobs([job(2, "failed", 60, "a"), job(1, "done", HOUR, "a")], NOW)), [2, 1]);
});

test("the list has a limit", () => {
  assert.equal(finishedJobs(Array.from({ length: 30 }, (_, i) => job(i, "done", i)), NOW).length, FINISHED);
});

test("new: both shelves by time, without a series whose books are all gone", () => {
  const lib = [{ id: 1, name: "Old", books: 2, missing: 0, added: 10, cover_book: 7, cover_v: 3 }, { id: 2, name: "Gone", books: 1, missing: 1, added: 99, cover_book: null }];
  const vid = [{ id: 1, title: "Show", episodes: 1, last_added: 50, poster_v: "a b" }];
  const got = newCards(lib, vid);
  assert.deepEqual(got.map(c => [c.title, c.sub, c.tab, c.hash]), [["Show", "1 episode", "video", "#/series/1"], ["Old", "2 books", "library", "#series/1"]]);
  assert.match(got[0].pic, /v=a%20b$/);
  assert.equal(new Set(got.map(c => c.key)).size, 2); // the same id in both shelves
  assert.equal(newCards(Array.from({ length: 40 }, (_, i) => ({ ...lib[0], id: i })), []).length, NEW);
});

test("reading: pages for comics, chapters for text", () => {
  const b = { id: 1, series_id: 4, title: "T", pages: 10, v: 1, kind: "zip", progress: { page: 4, pos: 0 } };
  const [comic, text] = readingCards([b, { ...b, id: 2, kind: "epub-text", progress: { page: 1, pos: 0.5 } }]);
  assert.deepEqual([comic.sub, comic.pct, comic.hash], ["page 5 of 10", 50, "#book/1"]);
  assert.deepEqual([text.sub, text.pct], ["chapter 2 of 10", 15]);
});

test("watching: the next episode, and how far in", () => {
  const e = { id: 9, season: 1, episode: 2, episode_end: null, title: "Pilot", position: 30, duration: 120 };
  const [c] = watchingCards([{ series_id: 3, series_title: "Show", episode: e }]);
  assert.deepEqual([c.title, c.sub, c.pct, c.hash], ["Show", "S01E02 · Pilot", 25, "#/play/9"]);
  assert.equal(watchingCards([{ series_id: 3, series_title: "S", episode: { ...e, position: 0, title: "" } }])[0].pct, 0);
  assert.equal(epNumber({ season: null, episode: 7 }), "Episode 7");
  assert.equal(epNumber({ season: null, episode: null, air_date: "2026-01-02" }), "2026-01-02");
});

test("playing: only games that were played, the last one first", () => {
  const g = (id, t) => ({ id, title: "G" + id, last_played_at: t, has_cover: id === 1, updated_at: 5 });
  const got = playingCards([g(1, NOW - DAY), g(2, null), g(3, NOW - 2 * HOUR)], NOW);
  assert.deepEqual(got.map(c => [c.title, c.sub, c.pic, c.hash]), [["G3", "played 2 hours ago", "", "#game/3"], ["G1", "played 1 day ago", "/api/games/cover?id=1&v=5", "#game/1"]]);
});

test("now: counts, names and progress from both queues", () => {
  const n = nowJobs([{ id: 1, state: "running", path: "/a/b.zip", done: 3, total: 4 }, { id: 2, state: "queued", path: "/c" }],
    [{ id: 1, state: "running", url: "https://x/y", filename: "", done: 5, total: 0 }, { id: 3, state: "done", url: "u" }]);
  assert.deepEqual([n.downloading, n.converting, n.waiting], [1, 1, 1]);
  assert.deepEqual(n.running.map(j => [j.key, j.name, j.pct]), [["download1", "https://x/y", null], ["convert1", "b.zip", 75]]);
});

test("the finished key changes only when a job finishes", () => {
  const run = { id: 1, state: "running", finished_at: null };
  assert.equal(finishedKey([run], []), finishedKey([{ ...run, done: 9 }], []));
  assert.notEqual(finishedKey([run], []), finishedKey([{ ...run, state: "done", finished_at: 5 }], []));
});

test("ago", () => {
  assert.deepEqual([5, 120, HOUR, 3 * DAY, -10].map(x => ago(NOW - x, NOW)), ["just now", "2 minutes ago", "1 hour ago", "3 days ago", "just now"]);
});
