// What the two queues' lists show, kept outside them so the activity strip and Home can open a row there, and
// what a row's button does, the same wherever the row is.
import { tick } from "svelte";
import { admin } from "./admin.svelte.js";
import { $ as el, api } from "./core.js";
import { refresh } from "./poll.js";
import { openAt, openTab } from "./tabs.js";

class View {
  filter = $state("all");
  open = $state.raw(new Set()); // the keys of the open rows
}
export const views = { download: new View(), convert: new View() };

// Opens the row's queue with that row open, or the Admin section it is about. Its details, and choosing files, are only there.
export async function showRow(row) {
  if (row.section) { admin.choose(row.section); openTab("admin"); return; }
  const view = views[row.tab];
  view.filter = "all";
  view.open = new Set(view.open).add(row.key);
  openTab(row.tab);
  await tick();
  const li = el("pane-" + row.tab).querySelector(`.queue [data-key="${row.key}"]`);
  li?.scrollIntoView({ block: "center" });
  li?.querySelector(".name").focus({ preventScroll: true });
}

// Does what a button says; answers with an error to show, or "".
export async function act(row, a) {
  if (a.do === "open") showRow(row);
  else if (a.do === "play") openAt(a.tab, a.hash);
  else if (a.tab) openTab(a.tab);
  else if (!a.ask || confirm(a.ask)) {
    try { await api(a.path, a.body); refresh(); } catch (e) { return `${row.name}: ${e.message}`; }
  }
  return "";
}
