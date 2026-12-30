import assert from "node:assert/strict";
import { test } from "node:test";
import { countOf, expand, found, keyWords, plan, sortLines, total, without } from "../src/addbox.js";

const M = "magnet:?xt=urn:btih:abc", L = "https://x.test/a.zip";

test("magnets apart from links, in any case; blank lines dropped, anything else kept as a link", () => {
  assert.deepEqual(sortLines(` ${M}\n\n${L} \nMAGNET:?xt=1\nnot a link`), { magnets: [M, "MAGNET:?xt=1"], links: [L, "not a link"] });
  assert.deepEqual(sortLines(" \n"), { magnets: [], links: [] });
  assert.deepEqual(sortLines("https://x.test/magnet:1").magnets, []);
});

test("a range counts as its links, and one the server refuses as one line", () => {
  assert.equal(countOf("x{1..20}"), 20);
  assert.equal(countOf("x{01..03}y"), 3);
  for (const bad of ["x{5..1}", "x{1..2}{1..2}", "x{1..501}", "x{1..}", L]) assert.equal(countOf(bad), 1, bad);
  assert.equal(total(["x{1..3}", L]), 4);
});

test("ranges written out as dl-queue does", () => {
  assert.deepEqual(expand(["a{08..10}b", L]), ["a08b", "a09b", "a10b", L]);
  assert.deepEqual(expand(["a{0..1}"]), ["a0", "a1"]);
  assert.throws(() => expand(["a{5..1}"]), /counts up/);
  assert.throws(() => expand(["a{1..2}{1..2}"]), /one \{a\.\.b\}/);
  assert.throws(() => expand(["a{1..900}"]), /more than 500/);
});

test("only the lines that were added leave the box", () => {
  assert.equal(without(`${M}\n ${L}\nlater`, [L]), `${M}\nlater`);
  assert.equal(without(`${L}\n${L}`, [L]), L); // typed again meanwhile
  assert.equal(without(`${L}\n`, [L]), "");
});

test("what the box holds", () => {
  const both = { magnets: [M], links: ["x{1..3}", L] };
  assert.equal(found(both, false), "4 downloads and 1 magnet for your Real-Debrid account.");
  assert.equal(found(both, true), "4 links and 1 magnet for your Real-Debrid account.");
  assert.equal(found({ magnets: [], links: [L] }, false), "1 download.");
  assert.equal(found({ magnets: [M, M], links: [] }, false), "2 magnets for your Real-Debrid account.");
  assert.equal(found({ magnets: [], links: [] }, false), "");
});

test("what will happen", () => {
  const conv = { convert: true, quality: 80, delete_original: false }, o = { dest: "/d", after: conv, preset: "", lane: null, key: "no API key" };
  assert.equal(plan(o), "Save to /d, then convert to WebP at 80%. No API key.");
  assert.equal(plan({ ...o, after: { ...conv, delete_original: true }, lane: "" }), "Save to /d, then convert to WebP at 80% and delete the downloaded .zip. No API key, default lane.");
  assert.equal(plan({ ...o, after: { convert: false }, lane: "night", key: null }), "Save to /d. Lane “night”.");
  assert.equal(plan({ ...o, after: { convert: false, games: { root: 1 } }, games: "/g", key: null }), "Save to /d, then unpack each game .zip into /g.");
  assert.equal(plan({ ...o, preset: "Weekly" }), "Preset “Weekly”: save to /d, then convert to WebP at 80%. No API key.");
  assert.equal(plan({ ...o, dest: "" }), "Choose a folder to save to.");
});

test("the key in words, never the key", () => {
  assert.equal(keyWords({ mode: "none" }), "no API key");
  assert.equal(keyWords({ mode: "auto" }), "your saved key for each site");
  assert.equal(keyWords({ mode: "bearer", typed: true, env: true }), "the API key you typed");
  assert.equal(keyWords({ mode: "header", typed: false, env: true }), "harbor's API key");
  assert.equal(keyWords({ mode: "query", typed: false, env: false }), "no API key entered yet");
});
