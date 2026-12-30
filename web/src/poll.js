// Polling /api/state and handing it to every part of the page. One timer, one request at a time:
// every second while the Convert or Downloads tab is in view, or Home with a job running, every 5 seconds on the other tabs (their
// actions refresh at once) or in a hidden browser tab. refresh() during a request (an action handler)
// asks for one more poll right after it, and its promise settles once that poll is drawn, so
// "await refresh()" sees the action's result.
import { admin as adm } from "./admin.svelte.js";
import { convert as cv } from "./convert.svelte.js";
import { $, api, say } from "./core.js";
import { download as dl } from "./download.svelte.js";
import { home } from "./home.svelte.js";
import { applyHarborDefaults, storedPresets } from "./prefs.js";
import { can, shell } from "./shell.svelte.js";
import { applyAccess, currentTab, renderExtraTabs } from "./tabs.js";

const GUEST_PERMS = ["library.read", "video.watch"]; // signed out with accounts on: read the library, watch videos
let defaultsSet = false;
let pollTimer = 0, polling = null, pollAgain = null;

// The next poll fills the fields from harbor's defaults again ("Go back to harbor's defaults").
export function refillDefaults() { defaultsSet = false; }

function render(st) {
  shell.accountsOn = "account" in st;
  shell.account = st.account ?? null;
  // Which modules are on, from their state keys (guests get these too). A module that is off has no
  // tab, and nothing offers what it does. Without accounts there is no account in the state and
  // everything is allowed; signed out (account: null), only the library and videos.
  const mods = { convert: "jobs" in st, download: "downloads" in st, library: "library_can" in st, games: "games_can" in st, video: "video_can" in st };
  const perms = st.account ? st.account.perms : shell.accountsOn ? GUEST_PERMS : null;
  const accessChanged = !shell.tabs.length /* the first poll */ || JSON.stringify([mods, perms]) !== JSON.stringify([shell.on, shell.perms]);
  if (accessChanged) {
    Object.assign(shell.on, mods);
    shell.perms = perms;
    applyAccess();
  }
  renderExtraTabs(st.harbor?.tabs);
  if (!defaultsSet) {
    applyHarborDefaults(st);
    defaultsSet = true;
  }
  dl.setPresets(shell.accountsOn ? st.harbor?.download_presets || [] : storedPresets());
  if (shell.on.convert) cv.st = st;
  if (shell.on.download) dl.st = st;
  // "Add to Games" is for users with games.manage, with Games on and at least one games folder.
  dl.setGamesRoots((shell.on.games && can("games.manage") && st.games_roots) || []);
  const sites = st.account?.site_keys ?? null;
  dl.autoKeys = sites !== null;
  if (sites === null && dl.authMode === "auto") dl.authMode = "bearer";
  adm.st = st;
  home.st = st;
  document.body.classList.remove("loading");
}

function pollDelay() {
  const tab = currentTab();
  return !document.hidden && (tab === "convert" || tab === "download" || (tab === "home" && home.busy)) ? 1000 : 5000;
}

export function refresh() {
  if (polling) return (pollAgain ||= polling.then(() => { pollAgain = null; return refresh(); }));
  clearTimeout(pollTimer);
  polling = (async () => {
    try { render(await api("/api/state")); } // a 401 opens the sign-in dialog (api())
    catch (e) { say($("msg"), "Lost connection to the server: " + e.message, true); }
  })().finally(() => {
    polling = null;
    if (!pollAgain) { clearTimeout(pollTimer); pollTimer = setTimeout(refresh, pollDelay()); }
  });
  return polling;
}

export function startPolling() {
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
  refresh();
}
