import assert from "node:assert/strict";
import { test } from "node:test";
import { groupStarts, phoneBar } from "../src/nav.js";

const names = r => [r.bar.join(" "), r.rest.join(" "), r.last];
const IN = { accountsOn: true, signedIn: true }, OUT = { accountsOn: true, signedIn: false }, NONE = { accountsOn: false, signedIn: false };
const ALL = ["home", "library", "video", "games", "download", "convert", "notes", "admin"]; // "notes": a third-party tab

test("an admin with everything on: four tabs, the rest behind More", () => {
  assert.deepEqual(names(phoneBar(ALL, IN)), ["home library video games", "download convert notes admin", "more"]);
});

test("a Reader: few tabs, and More still holds the account", () => {
  assert.deepEqual(names(phoneBar(["home", "library", "video"], IN)), ["home library video", "", "more"]);
});

test("signed out: Sign in is in the bar", () => {
  assert.deepEqual(names(phoneBar(["home", "library", "video"], OUT)), ["home library video", "", "signin"]);
});

test("modules off: the later tabs move up into the bar", () => {
  assert.deepEqual(names(phoneBar(["home", "library", "download", "convert", "admin"], IN)), ["home library download convert", "admin", "more"]);
});

test("without accounts: More only when a tab doesn't fit", () => {
  assert.deepEqual(names(phoneBar(["home", "library", "download", "convert"], NONE)), ["home library download convert", "", null]);
  assert.deepEqual(names(phoneBar(["home", "library", "video", "download", "convert"], NONE)), ["home library video download", "convert", "more"]);
});

test("sidebar groups: a gap before each group that has a tab", () => {
  assert.deepEqual(groupStarts(ALL), ["download", "notes"]);
  assert.deepEqual(groupStarts(["home", "convert", "admin"]), ["convert", "admin"]);
  assert.deepEqual(groupStarts(["home", "library"]), []);
  assert.deepEqual(groupStarts(["home", "admin"]), ["admin"]); // nothing in the middle group: one gap
});
