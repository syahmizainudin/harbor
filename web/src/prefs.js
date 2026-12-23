// Your defaults. With accounts, the Convert and Download fields are saved with your account as you
// change them ("harbor" and "defaults" in the state carry them back). Without accounts, this browser
// remembers the download ones.
import { convert as cv } from "./convert.svelte.js";
import { $, api, say, store } from "./core.js";
import { download as dl } from "./download.svelte.js";
import { can, shell } from "./shell.svelte.js";

let prefTimer = null, pendingPrefs = {};
// While a preset is chosen, the download fields hold the preset's values: they aren't your defaults.
const DOWNLOAD_PREFS = ["download_dir", "auth_mode", "auth_name", "convert_downloads"];

export function savePref(changes) {
  if (dl.preset) changes = Object.fromEntries(Object.entries(changes).filter(([k]) => !DOWNLOAD_PREFS.includes(k)));
  if (!shell.accountsOn || !Object.keys(changes).length) return;
  Object.assign(pendingPrefs, changes);
  clearTimeout(prefTimer);
  prefTimer = setTimeout(() => {
    const body = { changes: pendingPrefs };
    pendingPrefs = {};
    api("/api/account/prefs", body).catch(e => say($("msg"), "Couldn't save your defaults: " + e.message, true));
  }, 600);
}

// At load: what this browser remembers.
export function loadStored() {
  dl.dest = store.get("dest", "");
  dl.authMode = store.get("authMode", "bearer");
  dl.authName = store.get("authName", "");
  if (store.get("apiKey")) { dl.apiKey = store.get("apiKey"); dl.rememberKey = true; }
}

export function storedPresets() { try { return JSON.parse(store.get("presets", "[]")) || []; } catch { return []; } }

// On the first poll, and after "Go back to harbor's defaults": the account's (or .env's) values.
export function applyHarborDefaults(st) {
  if (st.defaults) {
    cv.quality = st.defaults.quality;
    cv.method = st.defaults.method ?? 4;
  }
  const h = st.harbor;
  if (!h) return;
  if (shell.accountsOn) {
    dl.dest = h.download_dir || "";
    dl.authMode = h.auth_mode || "bearer";
    dl.authName = h.auth_name || "";
    dl.then = h.convert_downloads !== false && can("convert") && shell.on.convert ? "convert" : "keep";
  } else {
    // .env values fill fields this browser hasn't remembered its own value for.
    if (store.get("dest") === null && h.download_dir) dl.dest = h.download_dir;
    if (store.get("authMode") === null && h.auth_mode) dl.authMode = h.auth_mode;
    if (store.get("authName") === null && h.auth_name) dl.authName = h.auth_name;
  }
  cv.deleteOriginal = !!h.delete_original && can("delete_original");
  dl.envKey = !!h.has_key;
  if (h.notes && h.notes.length) say($("msg"), h.notes.join(" · "), h.notes.some(n => n.startsWith("not restored")));
}
