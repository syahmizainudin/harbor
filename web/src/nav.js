// Where the tabs go: the sidebar's groups, and what a phone's bottom bar holds. Plain functions, no page.

// Sidebar groups, in order. Third-party modules' tabs and Admin come after them, as the last group.
const GROUPS = [["home", "library", "video", "games"], ["download", "convert"]];
const groupOf = name => { const i = GROUPS.findIndex(g => g.includes(name)); return i < 0 ? GROUPS.length : i; };

// The tabs that start a new group, given the names of the tabs shown, in order. The first tab doesn't.
export const groupStarts = names => names.filter((n, i) => i > 0 && groupOf(n) !== groupOf(names[i - 1]));

export const BAR = 4; // tabs in the bottom bar; "More" or "Sign in" takes the last place

// The bottom bar: its tabs, the ones behind More, and what the last place is ("more", "signin" or null).
export function phoneBar(tabs, { accountsOn, signedIn }) {
  const rest = tabs.slice(BAR);
  const last = rest.length || signedIn ? "more" : accountsOn ? "signin" : null;
  return { bar: tabs.slice(0, BAR), rest, last };
}
