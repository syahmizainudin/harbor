// What the Search dialog shows and which keys it answers, worked out from the answers of the tabs' own APIs.
// No Svelte and no page here, so web/test/searchrows.test.js can run it.
export const MOST = 6; // rows of one kind; the rest are counted

// The keys that jump to a tab, after g.
export const JUMP = { h: "home", l: "library", v: "video", p: "games", d: "download", c: "convert", a: "admin" };
export const isSearchKey = e => (e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "k";

const s = n => (n === 1 ? "" : "s");
const plain = text => String(text ?? "").normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();
export const words = q => plain(q).split(/\s+/).filter(Boolean);
// The library's search needs a letter or a number.
export const askable = q => /[\p{L}\p{N}_]/u.test(q);

// How well a name answers the words: 0 begins with them, 1 every word begins one of its words, 2 it has them
// all, -1 it doesn't.
export function rank(name, ws) {
  const text = plain(name);
  if (!ws.every(w => text.includes(w))) return -1;
  if (text.startsWith(ws.join(" "))) return 0;
  const parts = text.split(/[^\p{L}\p{N}]+/u);
  return ws.every(w => parts.some(p => p.startsWith(w))) ? 1 : 2;
}

// The items whose names (`names(item)`) answer the words, best first, then in the order they came.
function best(items, ws, names) {
  const found = [];
  for (const item of items) {
    const ranks = names(item).filter(Boolean).map(n => rank(n, ws)).filter(r => r >= 0);
    if (ranks.length) found.push([Math.min(...ranks), item]);
  }
  return found.sort((a, b) => a[0] - b[0]).map(([, item]) => item);
}

// The library has searched already; its answers are `{items, total}`. What is gone from disk is left out.
export function libraryRows(series, books) {
  // A book says which series it is in, when that was found too and the title doesn't say it already.
  const names = new Map(series.items.map(x => [x.id, x.name]));
  const of = b => { const name = names.get(b.series_id); return name && !plain(b.title).startsWith(plain(name)) ? name : "book"; };
  const rows = [
    ...series.items.filter(x => x.books > x.missing).map(x => ({
      key: "s" + x.id, tab: "library", hash: "#series/" + x.id, title: x.name, sub: `${x.books} book${s(x.books)}`,
      pic: x.cover_book ? `/api/library/thumb?book=${x.cover_book}&v=${x.cover_v}` : "",
    })),
    ...books.items.filter(b => !b.missing).map(b => ({
      key: "b" + b.id, tab: "library", hash: "#book/" + b.id, title: b.title, sub: of(b), pic: `/api/library/thumb?book=${b.id}&v=${b.v}`,
    })),
  ];
  return { rows, more: series.total - series.items.length + (books.total - books.items.length) };
}

export function videoRows(list, ws) {
  const found = best(list, ws, x => [x.title, x.original]);
  return {
    rows: found.slice(0, MOST).map(x => ({
      key: "v" + x.id, tab: "video", hash: "#/series/" + x.id, title: x.title, sub: `${x.episodes} episode${s(x.episodes)}`,
      pic: `/api/video/poster?id=${x.id}${x.poster_v ? "&v=" + encodeURIComponent(x.poster_v) : ""}`,
    })),
    more: Math.max(0, found.length - MOST),
  };
}

export function gameRows(games, ws) {
  const found = best(games, ws, g => [g.title]);
  return {
    rows: found.slice(0, MOST).map(g => ({
      key: "g" + g.id, tab: "games", hash: "#game/" + g.id, title: g.title, sub: (g.tags ?? []).join(", "),
      pic: g.has_cover ? `/api/games/cover?id=${g.id}&v=${g.updated_at}` : "",
    })),
    more: Math.max(0, found.length - MOST),
  };
}

// Harbor's own places. With nothing typed, all but Admin's sections, which would bury the rest.
export function placeRows({ tabs, sections, account, accountsOn }, ws) {
  const has = name => tabs.some(t => t.name === name);
  const all = [
    ...tabs.map(t => ({ key: "t-" + t.name, title: t.label, tab: t.name })),
    ...(has("download") ? [{ key: "links", title: "Add links", does: "links" }] : []),
    ...(accountsOn ? [{ key: "account", title: account ? "Your account" : "Sign in", does: account ? "account" : "signin" }] : []),
  ];
  if (!ws.length) return { rows: all, more: 0 };
  const inAdmin = has("admin") ? sections.map(([key, label]) => ({ key: "a-" + key, title: `Admin → ${label}`, section: key })) : [];
  return { rows: best([...all, ...inAdmin], ws, r => [r.title, r.title.split(" → ")[1]]), more: 0 };
}

// The groups with something in them, in the order they are shown.
export const groups = list => list.filter(([, g]) => g.rows.length).map(([name, g]) => ({ name, ...g }));

// The row chosen after an arrow key: `by` places on from `key` (the first row when it is gone), around the ends.
export function step(rows, key, by) {
  if (!rows.length) return null;
  const at = Math.max(0, rows.findIndex(r => r.key === key));
  return rows[(at + by + rows.length) % rows.length].key;
}
