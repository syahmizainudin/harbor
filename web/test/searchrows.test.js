import assert from "node:assert/strict";
import { test } from "node:test";
import { askable, gameRows, groups, isSearchKey, libraryRows, MOST, placeRows, rank, step, videoRows, words } from "../src/searchrows.js";

test("words: any case and accents, and what the library can be asked", () => {
  assert.deepEqual(words("  Café  NOIR "), ["cafe", "noir"]);
  assert.deepEqual(["", " -!", "a", "ベル", "3"].map(askable), [false, false, true, true, true]);
});

test("rank: begins with it, begins a word, has it, doesn't", () => {
  const of = (name, q) => rank(name, words(q));
  assert.equal(of("Berserk (1997)", "ber"), 0);
  assert.equal(of("The Berserk Guide", "guide ber"), 1);
  assert.equal(of("Cucumber", "ber"), 2);
  assert.equal(of("Berserk", "ber zed"), -1);
  assert.equal(of("Pokémon", "pokemon"), 0);
});

test("library: series, then books, without what is gone, and how many more there are", () => {
  const series = { total: 8, items: [
    { id: 1, name: "Berserk", books: 42, missing: 0, cover_book: 9, cover_v: 5 },
    { id: 2, name: "Gone", books: 1, missing: 1, cover_book: null },
    { id: 3, name: "One", books: 1, missing: 0, cover_book: null },
  ] };
  const books = { total: 5, items: [{ id: 4, series_id: 1, title: "Berserk 1", missing: false, v: 7 }, { id: 6, series_id: 9, title: "Other", missing: false, v: 2 }, { id: 7, series_id: 1, title: "The Black Swordsman", missing: false, v: 3 }, { id: 5, title: "Old", missing: true, v: 1 }] };
  const got = libraryRows(series, books);
  assert.deepEqual(got.rows.map(r => [r.key, r.hash, r.sub, r.pic]), [
    ["s1", "#series/1", "42 books", "/api/library/thumb?book=9&v=5"],
    ["s3", "#series/3", "1 book", ""],
    ["b4", "#book/4", "book", "/api/library/thumb?book=4&v=7"],
    ["b6", "#book/6", "book", "/api/library/thumb?book=6&v=2"],
    ["b7", "#book/7", "Berserk", "/api/library/thumb?book=7&v=3"],
  ]);
  assert.equal(got.more, 6);
});

test("video: by title or original title, best first, the rest counted", () => {
  const list = [
    { id: 1, title: "Cucumber", episodes: 1, poster_v: "" },
    { id: 2, title: "Attack", original: "Berserk", episodes: 2, poster_v: "a b" },
    { id: 3, title: "Zed", episodes: 3 },
  ];
  const got = videoRows(list, words("ber"));
  assert.deepEqual(got.rows.map(r => [r.key, r.hash, r.sub, r.pic]), [
    ["v2", "#/series/2", "2 episodes", "/api/video/poster?id=2&v=a%20b"],
    ["v1", "#/series/1", "1 episode", "/api/video/poster?id=1"],
  ]);
  const many = videoRows(Array.from({ length: MOST + 3 }, (_, id) => ({ id, title: "x" + id, episodes: 1 })), ["x"]);
  assert.deepEqual([many.rows.length, many.more], [MOST, 3]);
});

test("games", () => {
  const got = gameRows([{ id: 1, title: "To the Moon", tags: ["short", "sad"], has_cover: true, updated_at: 4 }, { id: 2, title: "Other" }], words("moon"));
  assert.deepEqual(got.rows.map(r => [r.key, r.hash, r.sub, r.pic]), [["g1", "#game/1", "short, sad", "/api/games/cover?id=1&v=4"]]);
});

const tabs = [["home", "Home"], ["download", "Downloads"], ["admin", "Admin"]].map(([name, label]) => ({ name, label }));
const sections = [["settings", "Settings"], ["status", "Status"]];

test("places: only what is there for this person; Admin's sections once something is typed", () => {
  const titles = (who, q) => placeRows(who, words(q)).rows.map(r => r.title);
  const admin = { tabs, sections, account: { name: "Ann" }, accountsOn: true };
  assert.deepEqual(titles(admin, ""), ["Home", "Downloads", "Admin", "Add links", "Your account"]);
  assert.deepEqual(titles(admin, "sta"), ["Admin → Status"]);
  assert.deepEqual(titles(admin, "admin set"), ["Admin → Settings"]);
  const guest = { tabs: tabs.slice(0, 1), sections, account: null, accountsOn: true };
  assert.deepEqual(titles(guest, ""), ["Home", "Sign in"]);
  assert.deepEqual(titles(guest, "s"), ["Sign in"]);
  assert.deepEqual(titles({ ...guest, accountsOn: false }, ""), ["Home"]);
});

test("groups with nothing in them aren't shown", () => {
  assert.deepEqual(groups([["A", { rows: [], more: 0 }], ["B", { rows: [1], more: 2 }]]), [{ name: "B", rows: [1], more: 2 }]);
});

test("arrows: around both ends, and from the top when the row is gone", () => {
  const rows = ["a", "b", "c"].map(key => ({ key }));
  assert.deepEqual([step(rows, "a", 1), step(rows, "c", 1), step(rows, "a", -1), step(rows, "gone", 1), step([], "a", 1)], ["b", "a", "c", "b", null]);
});

test("Ctrl+K or Cmd+K, and no other mix", () => {
  const k = (key, ...held) => isSearchKey({ key, ctrlKey: false, metaKey: false, altKey: false, shiftKey: false, ...Object.fromEntries(held.map(h => [h, true])) });
  assert.deepEqual([k("k", "ctrlKey"), k("K", "metaKey"), k("k"), k("k", "ctrlKey", "shiftKey"), k("j", "ctrlKey")], [true, true, false, false, false]);
});
