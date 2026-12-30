// The Admin tab's state, shared with the hand-written script as harborApp.admin (`adm` there). The shell
// writes `st` on every poll, the user's permissions and the sections they may use, the remembered
// section at load, and calls wake() when the tab is shown, so the audit log and series load again.
class Admin {
  st = $state.raw(null); // the latest /api/state; null until the first poll
  perms = $state.raw(null); // the user's permissions; null: accounts off, everything allowed
  allowed = $state({ users: false, roles: false, audit: false, series: false, lanes: false, settings: false });
  tab = $state(""); // the chosen section; the first one offered when it isn't
  wakes = $state(0);
  unsaved = $state(0); // settings changed on the page and not saved (Settings.svelte)

  wake() { this.wakes++; }
}

export const admin = new Admin();
