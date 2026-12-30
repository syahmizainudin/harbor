// The Downloads tab's state, shared with the hand-written script as harborApp.download (`dl` there).
// The shell writes `st` on every poll, fills the fields from this browser or the account's defaults,
// sets the access flags, the presets and the games folders; the folder picker sets `dest`. Writes from
// either side update the tab, because these are Svelte state, not the inputs' DOM values.
import { convert as cv } from "./convert.svelte.js";

class Download {
  st = $state.raw(null); // the latest /api/state; null until the first poll
  dest = $state("");
  authMode = $state("bearer");
  authName = $state("");
  apiKey = $state("");
  rememberKey = $state(false);
  then = $state("convert"); // "convert", "games" or "keep"
  gamesRoot = $state(null); // a games folder id, for "games"
  lane = $state("");
  presets = $state.raw([]);
  preset = $state.raw(null); // the chosen preset: the fields hold its values for this download only
  gamesRoots = $state.raw([]); // the games folders Add to Games may use (games.manage, Games on)
  envKey = $state(false); // harbor has a key in .env
  autoKeys = $state(false); // the account can use saved site keys
  seeAll = $state(true); // jobs.see_all: pause, cancel all, clear finished
  canConvert = $state(true); // the convert permission, with Convert on
  convertOn = $state(true);
  lanePause = $state(false); // download.lanes

  #presetsJson = "[]";
  #rootsJson = "[]";

  setPresets(list) {
    const json = JSON.stringify(list);
    if (json === this.#presetsJson) return;
    this.#presetsJson = json;
    this.presets = list;
    if (this.preset && !list.some(p => p.name === this.preset.name)) this.preset = null;
  }

  setGamesRoots(list) {
    const json = JSON.stringify(list);
    if (json === this.#rootsJson) return;
    this.#rootsJson = json;
    this.gamesRoots = list;
    if (!list.some(r => r.id === this.gamesRoot)) this.gamesRoot = list[0]?.id ?? null;
    if (!list.length && this.then === "games") this.then = this.canConvert ? "convert" : "keep";
  }
}

export const download = new Download();

// What happens after a download: the chosen preset's convert settings, else the Convert tab's. The Chrome
// extension's afterFor (extension/harbor.js) sends the same shape.
export function downloadAfter() {
  const p = download.preset || {};
  const a = {
    convert: download.then === "convert",
    quality: p.quality ?? cv.quality,
    method: p.method ?? cv.method,
    delete_original: (p.delete_original ?? cv.deleteOriginal) && cv.canDelete,
  };
  if (download.then === "games" && download.gamesRoot != null)
    Object.assign(a, { convert: false, delete_original: false, games: { root: download.gamesRoot } });
  return a;
}
