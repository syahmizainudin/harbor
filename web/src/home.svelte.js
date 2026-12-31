import { activity } from "./queuerows.js";
import { can, shell } from "./shell.svelte.js";

// The Home tab's state. showTab() says when it is the open tab, and the poll hands it the state.
class Home {
  st = $state.raw(null); // the latest /api/state; null until the first poll
  active = $state(false); // Home is the open tab
  // What needs you, runs or waits in the queues this user has, for Home and the activity strip.
  activity = $derived(activity(this.st, { download: shell.on.download && can("download"), convert: shell.on.convert && can("convert"), admin: shell.perms !== null && can("settings.manage") }));
  busy = $derived([...(this.st?.jobs ?? []), ...(this.st?.downloads ?? [])].some(j => j.state === "running"));
}

export const home = new Home();
