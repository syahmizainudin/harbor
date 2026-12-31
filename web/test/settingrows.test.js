import assert from "node:assert/strict";
import { test } from "node:test";
import { left, outcome, rateText, saveAll, settingRows } from "../src/settingrows.js";

const row = o => ({ name: "quality", env: "HARBOR_QUALITY", group: "Convert", label: "Quality", applies: "now", value: "80", running: "80", saved: null, default: "80", locked: undefined, ...o });
const one = (o, draft) => settingRows([row(o)], draft === undefined ? {} : { [row(o).name]: draft })[0];

test("a field shows its draft, else the server's value; changed is by what would be sent", () => {
  assert.deepEqual([one({}).field, one({}).changed], ["80", false]);
  assert.deepEqual([one({}, "70").field, one({}, "70").changed], ["70", true]);
  assert.equal(one({}, " 80 ").changed, false);
  assert.equal(one({ value: "70", saved: "70" }, "70").changed, false); // saved meanwhile
  assert.equal(one({ value: "60", saved: "60" }, "70").field, "70"); // someone else saved another value: yours stays
});

test("back to the default: only when something is saved, and it is not the same as a tick", () => {
  assert.equal(one({}, "").changed, false);
  const r = one({ value: "70", saved: "70" }, "");
  assert.deepEqual([r.changed, r.field, r.note.text], [true, "", "Goes back to the default (80) when you save."]);
  const b = { name: "x", value: "true", running: "true", saved: "true", default: "false" };
  assert.deepEqual([one(b).checked, one(b, "").checked, one(b, "false").checked], [true, false, false]);
  assert.deepEqual([one(b, "").changed, one(b, "").field, one(b, "false").field], [true, "", "false"]);
  assert.equal(one({ ...b, value: "false", saved: "false" }, "").changed, true); // saved as the default's value
});

test("true and false are tick boxes, other values aren't", () => {
  assert.deepEqual([one({ default: "false", value: "false" }).isBool, one({}).isBool, one({ default: "" }).isBool], [true, false, false]);
  assert.equal(one({ default: "true", value: "true" }).note.text, "Default: on.");
});

test("speeds as sizes", () => {
  const r = { name: "download_rate", value: String(5 * 1024 ** 2), running: "0", default: "0", saved: "5242880" };
  assert.deepEqual([one(r).field, one(r, "5M").changed, one(r).default], ["5M", false, "0"]);
  assert.deepEqual([rateText(0), rateText(1500), rateText(500 * 1024)], ["", "1500", "500K"]);
  assert.equal(one({ ...r, name: "min_free", value: String(5 * 1024 ** 3) }).field, "5G");
});

test("a locked row shows the server's value, whatever was typed before", () => {
  const r = one({ locked: "/x/.env" }, "70");
  assert.deepEqual([r.field, r.changed, r.note.text], ["80", false, "Set in /x/.env."]);
  assert.equal(one({ applies: "env", locked: ".env only" }).note.text, "Only in .env.");
});

test("the restart note comes from the server, not from a draft", () => {
  assert.equal(one({ applies: "restart" }, "70").note.restart, undefined);
  assert.equal(one({ applies: "restart", value: "70", saved: "70" }).note.restart, "Restart harbor to use it (running with 80).");
  assert.equal(one({ applies: "restart" }).note.text, "Default: 80. Applies after a restart.");
});

test("each group is named once; no rows is no list", () => {
  assert.deepEqual(settingRows([row(), row({ name: "b" }), row({ name: "c", group: "Download" })]).map(r => r.head), ["Convert", null, "Download"]);
  assert.deepEqual(settingRows(undefined, { quality: "1" }), []); // drafts of rows that are gone
});

test("saving: in order, a refusal doesn't stop the rest, its text stays", async () => {
  const drafts = { quality: "500", jobs: " 3 ", retries: "2", same: "80" }, calls = [];
  const rows = settingRows([row(), row({ name: "jobs" }), row({ name: "retries" }), row({ name: "same" })], drafts);
  const got = await saveAll(rows, async (n, v) => { calls.push([n, v]); if (n === "quality") throw new Error("must be 1-100"); });
  assert.deepEqual(calls, [["quality", "500"], ["jobs", "3"], ["retries", "2"]]);
  assert.deepEqual(got.refused, { quality: "must be 1-100" });
  assert.deepEqual(left({ ...drafts, retries: "4" }, got.sent), { quality: "500", retries: "4", same: "80" }); // typed on while saving
  assert.equal(outcome(got), "Saved 2 settings. 1 wasn't accepted: see the message under it.");
});

test("saving stops when signed out", async () => {
  const rows = settingRows([row(), row({ name: "jobs" })], { quality: "1", jobs: "2" });
  let n = 0;
  const got = await saveAll(rows, async () => { n++; throw new Error("signed out"); });
  assert.equal(n, 1);
  assert.equal(outcome(got), "The rest wasn't saved: you are signed out.");
});
