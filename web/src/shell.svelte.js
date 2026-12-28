// Who is using the page and what is on: the account, the permissions and the modules, from each poll.
class Shell {
  accountsOn = $state(false); // the state has an "account" key
  account = $state.raw(null); // the signed-in user; null signed out or without accounts
  perms = $state.raw(null); // null: accounts off, everything allowed
  on = $state({ convert: true, download: true, library: true, games: false, video: false }); // the modules that are on
}

export const shell = new Shell();
export const can = p => shell.perms === null || shell.perms.includes(p);
