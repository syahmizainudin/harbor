// The Home tab's state. showTab() says when it is the open tab, and the poll hands it the state.
class Home {
  st = $state.raw(null); // the latest /api/state; null until the first poll
  active = $state(false); // Home is the open tab
  busy = $derived([...(this.st?.jobs ?? []), ...(this.st?.downloads ?? [])].some(j => j.state === "running"));
}

export const home = new Home();
