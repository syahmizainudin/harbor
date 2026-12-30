// Who is using the page and what is on: the account, the permissions and the modules, from each poll.
class Shell {
  accountsOn = $state(false); // the state has an "account" key
  account = $state.raw(null); // the signed-in user; null signed out or without accounts
  perms = $state.raw(null); // null: accounts off, everything allowed
  on = $state({ convert: true, download: true, library: true, games: false, video: false }); // the modules that are on
  tab = $state(""); // the open tab
  tabs = $state.raw([]); // the tabs this user may open, in order: {name, label, icon} (tabs.js)
  counts = $state({}); // tab name -> its queued and running jobs, the number on its badge
}

export const shell = new Shell();
export const can = p => shell.perms === null || shell.perms.includes(p);
