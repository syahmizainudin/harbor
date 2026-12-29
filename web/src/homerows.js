// What the Home tab shows, worked out from the answers of the tabs' own APIs. No Svelte and no page here,
// so web/test/homerows.test.js can run it.
const DAY = 86400;
export const CONTINUE = 12, NEW = 12, RUNNING = 5, FINISHED = 8;

const s = n => (n === 1 ? "" : "s");

// Card: {key, tab, hash, title, sub, pic, pct, shape}. `hash` is the address inside the tab's own page.
export function readingCards(books) {
  return books.map(b => {
    const p = b.progress, text = b.kind === "epub-text";
    const done = p.page + (text ? p.pos || 0 : 1);
    return {
      key: "b" + b.id, tab: "library", hash: "#book/" + b.id, title: b.title,
      sub: `${text ? "chapter" : "page"} ${p.page + 1} of ${b.pages}`,
      pic: `/api/library/thumb?book=${b.id}&v=${b.v}`, pct: b.pages ? Math.min(100, Math.round((100 * done) / b.pages)) : 0,
    };
  });
}

export function epNumber(e) {
  const two = n => String(n).padStart(2, "0");
  if (e.season !== null && e.episode !== null) return `S${two(e.season)}E${two(e.episode)}${e.episode_end ? "–E" + two(e.episode_end) : ""}`;
  return e.episode !== null ? `Episode ${e.episode}` : e.air_date || "";
}

export function watchingCards(list) {
  return list.map(({ series_id, series_title, episode: e }) => ({
    key: "v" + series_id, tab: "video", hash: "#/play/" + e.id, title: series_title,
    sub: [epNumber(e), e.title].filter(Boolean).join(" · "), pic: `/api/video/thumb?id=${e.id}`,
    pct: e.position && e.duration ? Math.min(100, Math.round((100 * e.position) / e.duration)) : 0, shape: "wide",
  }));
}

export function playingCards(games, now) {
  return games.filter(g => g.last_played_at).sort((a, b) => b.last_played_at - a.last_played_at).slice(0, CONTINUE).map(g => ({
    key: "g" + g.id, tab: "games", hash: "#game/" + g.id, title: g.title, sub: "played " + ago(g.last_played_at, now),
    pic: g.has_cover ? `/api/games/cover?id=${g.id}&v=${g.updated_at}` : "", pct: 0, shape: "game",
  }));
}

// The newest series of both shelves. A library series whose books are all gone from disk is left out.
export function newCards(librarySeries, videoSeries) {
  const books = librarySeries.filter(x => x.books > x.missing).map(x => ({
    at: x.added, key: "s" + x.id, tab: "library", hash: "#series/" + x.id, title: x.name,
    sub: `${x.books} book${s(x.books)}`, pic: x.cover_book ? `/api/library/thumb?book=${x.cover_book}&v=${x.cover_v}` : "", pct: 0,
  }));
  const videos = videoSeries.map(x => ({
    at: x.last_added, key: "w" + x.id, tab: "video", hash: "#/series/" + x.id, title: x.title,
    sub: `${x.episodes} episode${s(x.episodes)}`,
    pic: `/api/video/poster?id=${x.id}${x.poster_v ? "&v=" + encodeURIComponent(x.poster_v) : ""}`, pct: 0,
  }));
  return [...books, ...videos].sort((a, b) => (b.at || 0) - (a.at || 0)).slice(0, NEW);
}

// Finished jobs, newest first, with the last three days' failures on top: those need someone. A failure
// whose file worked later, and jobs that were cancelled, are left out.
export function finishedJobs(items, now) {
  const fixed = new Set(), out = [];
  for (const j of items) { // newest first
    const file = j.kind + "\n" + j.source;
    if (j.state === "done") fixed.add(file);
    if (j.state === "cancelled" || (j.state === "failed" && fixed.has(file))) continue;
    out.push(j);
  }
  const urgent = j => j.state === "failed" && now - j.finished_at < 3 * DAY;
  return [...out.filter(urgent), ...out.filter(j => !urgent(j))].slice(0, FINISHED);
}

// Both queues' jobs: how many run and wait, and the first few running.
export function nowJobs(converts, downloads) {
  const all = [
    ...downloads.map(j => ({ ...j, tab: "download", name: j.filename || j.url })),
    ...converts.map(j => ({ ...j, tab: "convert", name: String(j.path || "").split("/").pop() })),
  ];
  const n = (tab, state) => all.filter(j => j.tab === tab && j.state === state).length;
  return {
    downloading: n("download", "running"), converting: n("convert", "running"),
    waiting: n("download", "queued") + n("convert", "queued"),
    running: all.filter(j => j.state === "running").slice(0, RUNNING)
      .map(j => ({ key: j.tab + j.id, tab: j.tab, name: j.name, pct: j.total ? Math.round((100 * j.done) / j.total) : null })),
  };
}

// Which jobs have finished, as text that changes when another one does.
export const finishedKey = (converts, downloads) =>
  [...converts, ...downloads].filter(j => !["queued", "running"].includes(j.state)).map(j => `${j.id}:${j.finished_at}`).join(",");

export function ago(t, now) {
  const d = Math.max(0, now - t);
  if (d < 90) return "just now";
  for (const [size, name] of [[DAY, "day"], [3600, "hour"], [60, "minute"]])
    if (d >= size) { const n = Math.floor(d / size); return `${n} ${name}${s(n)} ago`; }
}
