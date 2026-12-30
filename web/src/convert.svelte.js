// The Convert tab's state, shared with the hand-written script as harborApp.convert (`cv` there).
// The shell writes `st` on every poll, the defaults on first load and after a reset, and the access
// flags; the Downloads tab reads quality, method and deleteOriginal for "Then: Convert". Writes from
// either side update the tab, because these are Svelte state, not the inputs' DOM values.
class Convert {
  st = $state.raw(null); // the latest /api/state; null until the first poll
  quality = $state(null);
  method = $state(4);
  deleteOriginal = $state(true);
  paths = $state("");
  seeAll = $state(true); // jobs.see_all: pause, cancel all, clear finished
  canDelete = $state(true); // delete_original
}

export const convert = new Convert();
