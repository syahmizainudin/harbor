// One kind of row for everything a queue shows: downloads, conversions, what Real-Debrid is fetching, videos
// being watched, and finished jobs from the history. Plain functions, no page; web/test/queuerows.test.js runs it.
//
// Row: {key, name, flag, word, text, tone, group, stages, now, pct, size, acts, more, links, facts, files, at}
//   flag    the signal flag, .f-<flag> in shell.html
//   tone    "bad" or "warn" colours the text
//   group   what the filters go by: need, running, waiting or finished
//   stages  names, only when there is more than one; now is the current one's index
//   pct     0-100, null when the size isn't known, undefined for no bar
//   acts    buttons on the row, more: those shown once it is open: {label, path, body, ask, do, tab, hash}
//   facts   [[label, value]], shown once it is open
import { base, fmt } from "./core.js";

export const FILTERS = [
  ["all", "All", "Nothing in the queue."], ["need", "Needs you", "Nothing needs you."], ["running", "Running", "Nothing is running."],
  ["waiting", "Waiting", "Nothing is waiting."], ["finished", "Finished", "Nothing has finished yet."],
];
const ORDER = ["need", "running", "waiting", "finished"];

// A queue job's state: its flag, word and group.
const JOB = {
  queued: ["wait", "Waiting", "waiting"], running: ["run", "Running", "running"], done: ["done", "Done", "finished"],
  skipped: ["skip", "Skipped", "finished"], failed: ["fail", "Failed", "need"], cancelled: ["cancel", "Cancelled", "finished"],
};
const known = (table, state) => table[state] ?? ["wait", state[0].toUpperCase() + state.slice(1), "waiting"];
// A job's message without what the word beside it says already.
const said = j => { const m = (j.message || "").replace(/^saved(; |$)/, ""); return m === j.state ? "" : m; };
const toneOf = flag => (flag === "fail" ? "bad" : "");
const percent = (done, total) => (total ? Math.min(100, Math.round((100 * done) / total)) : null);
const active = state => state === "queued" || state === "running";

// Cancel or Retry, on the queue the job is in.
function jobActs(api, j) {
  if (active(j.state)) return [{ label: "Cancel", path: api + "cancel", body: { id: j.id } }];
  if (j.state === "failed" || j.state === "cancelled") return [{ label: "Retry", path: api + "retry", body: { id: j.id } }];
  return [];
}
const images = j => (j.total ? `${j.done} of ${j.total} images` : "");
const settings = (q, method, del, what) => `WebP at ${q}%, effort ${method ?? 4}, ${what} ${del ? "deleted once the .cbz is checked" : "kept"}`;

// convert: the conversion that followed this download, when it's still in the Convert queue. mayConvert: this
// user has the Convert tab.
export function downloadRow(j, convert, mayConvert = true) {
  const [flag, word, group] = known(JOB, j.state), after = j.after || {};
  const row = {
    key: "d" + j.id, name: j.name, flag, word, group, tone: toneOf(flag), text: said(j), at: j.finished_at || 0,
    size: j.state === "running" ? `${fmt(j.done)}${j.total ? " of " + fmt(j.total) : ""}` : j.done ? fmt(j.done) : "",
    acts: jobActs("/api/download/", j), more: [], links: [],
  };
  if (j.state === "running") { row.word = "Downloading"; row.pct = percent(j.done, j.total); }
  if (j.state === "queued" && j.waiting) {
    row.word = "Waiting for space";
    row.text = [j.total > j.done && `needs ${fmt(j.total - j.done)}`, j.waiting === "space-also" && "another drive is short"].filter(Boolean).join(", ");
  } else if (j.state === "queued" && !row.text && j.lane) row.text = `lane “${j.lane}”`;
  if (j.state === "done" && /^(not |after-download step failed)/.test(row.text)) { row.word = "Saved"; row.tone = "warn"; }

  // A link without a file type (Real-Debrid's are codes) may still turn out to be an archive.
  const archive = /\.(zip|cbz)$/i.test(j.name) || !/\.\w{1,5}$/.test(j.name);
  const converts = j.linked_id ? true : !!after.convert && j.state !== "done" && archive;
  row.stages = [j.auth_ref === "debrid" && "Real-Debrid", "Download", converts && "Convert"].filter(Boolean);
  row.now = row.stages.indexOf(j.linked_id && convert ? "Convert" : "Download");
  if (row.stages.length < 2) row.stages = [];

  if (j.linked_id) {
    row.text = "";
    if (!convert) row.text = "its conversion is no longer in the Convert queue";
    else if (convert.state === "skipped") row.text = `not converted, ${convert.message}`;
    else if (convert.state !== "done") { // the file is here, and what it waits for now is its conversion
      const c = convertRow(convert);
      Object.assign(row, { flag: c.flag, group: c.group, tone: c.tone, text: c.text, pct: c.pct, acts: c.acts, at: c.at });
      if (active(convert.state)) row.size = c.size;
      row.word = { queued: "Waiting to convert", running: "Converting", failed: "Conversion failed", cancelled: "Conversion cancelled" }[convert.state] ?? c.word;
    }
    if (convert && mayConvert) row.links.push({ label: "Show in Convert", tab: "convert" });
  }
  row.facts = [
    ["From", j.url], ["Folder", j.dest_dir], ["Saved as", j.output], ["Lane", j.lane],
    ["API key", j.auth_ref === "auto" ? "your saved key for the site, if there is one" : j.auth_mode && j.auth_mode !== "none" ? `sent as ${j.auth_mode}` : ""],
    ["Then", after.games ? "add to Games" : after.convert ? "convert to " + settings(after.quality, after.method, after.delete_original, "the downloaded .zip") : ""],
  ].filter(([, v]) => v);
  return row;
}

export function convertRow(j) {
  const [flag, word, group] = known(JOB, j.state), kept = j.kept || [];
  const row = {
    key: "c" + j.id, name: j.name, flag, word, group, tone: toneOf(flag), text: said(j), at: j.finished_at || 0, stages: [], now: 0,
    size: j.state === "running" ? images(j) : j.bytes_out ? `${fmt(j.bytes_in)} → ${fmt(j.bytes_out)}` : j.bytes_in ? fmt(j.bytes_in) : "",
    acts: jobActs("/api/", j), more: [], links: [],
  };
  if (j.state === "running") { row.word = "Converting"; row.pct = percent(j.done, j.total); }
  row.facts = [
    ["From", j.path], ["Saved as", j.output], ["Settings", settings(j.quality, j.method, j.delete_original, "the original")],
    ["Deleted", j.deleted && base(j.deleted)],
    ["Kept as they were", kept.slice(0, 20).join(", ") + (kept.length > 20 ? ` and ${kept.length - 20} more` : "")],
  ].filter(([, v]) => v);
  return row;
}

const DEBRID = {
  new: ["run", "Sending", "running"], preparing: ["run", "Reading", "running"], choose: ["you", "Choose files", "need"],
  picked: ["run", "Starting", "running"], fetching: ["run", "Fetching", "running"], failed: ["fail", "Failed", "need"],
};
// A magnet your Real-Debrid account is fetching. Its files become downloads, or videos to watch.
export function debridRow(i) {
  const [flag, word, group] = known(DEBRID, i.state), body = { id: i.id };
  const remove = { label: "Remove", path: "/api/debrid/remove", body, ask: `Take “${i.name}” off this list? It stays in your Real-Debrid account.` };
  const main = i.state === "choose" ? { label: "Choose files", do: "open", primary: true } : i.state === "failed" ? { label: "Retry", path: "/api/debrid/retry", body } : null;
  return {
    key: "r" + i.id, name: i.name, flag, word, group, tone: toneOf(flag), at: 0,
    text: i.message || (i.state === "choose" ? `${i.files} files inside` : ""),
    stages: ["Real-Debrid", i.watch ? "Watch" : "Download"], now: 0, pct: i.state === "fetching" ? i.progress : undefined,
    size: i.state === "fetching" ? i.progress + "%" : "", acts: [main ?? remove], more: main ? [remove] : [], links: [],
    files: i.state === "choose" ? { id: i.id, watch: i.watch } : null,
    facts: [["Folder", i.watch ? "none: it's played, not saved" : i.dest_dir], ["Lane", i.lane]].filter(([, v]) => v),
  };
}

const VIDEO = { preparing: ["run", "Getting ready", "running"], playable: ["done", "Ready to play", "running"], failed: ["fail", "Failed", "need"] };
// A video watched while it arrives (HARBOR_VIDEO_REMOTE). It stays Running until all of it is here.
export function videoRow(v) {
  const [flag, word, group] = known(VIDEO, v.state), all = v.size > 0 && v.arrived === v.size, name = v.name || "Video", going = v.size > 0 && !all && v.state !== "failed";
  const remove = { label: "Remove", path: "/api/debrid/unwatch", body: { id: v.id }, ask: v.state === "failed" ? "" : `Remove “${v.name || "this video"}”? What has arrived is deleted; it stays in your Real-Debrid account.` };
  const play = v.state === "playable" ? { label: "Play", do: "play", tab: "video", hash: `#/play/${v.id}`, primary: true } : null;
  return {
    key: "v" + v.id, name, flag, word, group: play && all ? "finished" : group, tone: toneOf(flag), at: 0,
    text: v.message || (v.size ? "" : "finding the file"), stages: ["Real-Debrid", "Watch"], now: 1,
    pct: going ? Math.floor((100 * v.arrived) / v.size) : undefined, size: going ? `${fmt(v.arrived)} of ${fmt(v.size)}` : v.size ? fmt(v.size) : "",
    acts: [play ?? remove], more: play ? [remove] : [], links: [], facts: [["Folder", "none: it's kept in a cache until harbor restarts"]],
  };
}

// A finished job from /api/history/.
export function historyRow(j) {
  const [flag, word] = known(JOB, j.state), conv = j.kind === "convert";
  return {
    key: "h" + j.id, name: j.name, flag, word, tone: toneOf(flag), text: said(j).replace(/^queued for conversion$/, "sent to Convert"), stages: [], now: 0, acts: [], more: [], links: [],
    size: conv && j.bytes_out ? `${fmt(j.bytes_in)} → ${fmt(j.bytes_out)}` : j.bytes_in ? fmt(j.bytes_in) : "", at: j.finished_at || 0,
    facts: [["From", j.source], ["Saved as", j.output !== j.source && j.output]].filter(([, v]) => v),
  };
}

export function downloadRows(st, mayConvert = true) {
  const convert = new Map((st?.jobs ?? []).map(j => [j.id, j]));
  return arrange([
    ...(st?.debrid?.items ?? []).map(debridRow), ...(st?.debrid?.videos ?? []).map(videoRow),
    ...(st?.downloads ?? []).map(j => downloadRow(j, convert.get(j.linked_id), mayConvert)),
  ]);
}
export const convertRows = st => arrange((st?.jobs ?? []).map(convertRow));

// What needs you first, then running, then waiting in the queue's own order, then finished, newest first.
function arrange(rows) {
  const by = Object.fromEntries(ORDER.map(g => [g, rows.filter(r => r.group === g)]));
  for (const g of ["need", "finished"]) by[g].sort((a, b) => !!a.at - !!b.at || b.at - a.at);
  return ORDER.flatMap(g => by[g]);
}

// What is going on in both queues, for the activity strip and Home: everything that needs you, runs or waits,
// each with its tab, and the drives downloads wait for. A conversion that follows a listed download is that download's row, so it counts once.
// may: which of the two tabs this user has, and Admin.
export function activity(st, may) {
  const linked = new Set(may.download ? (st?.downloads ?? []).map(j => j.linked_id).filter(Boolean) : []);
  const rows = [
    ...lowSpaceRows(st, may.admin),
    ...(may.download ? downloadRows(st, !!may.convert) : []).map(r => ({ ...r, tab: "download" })),
    ...(may.convert ? convertRows({ jobs: (st?.jobs ?? []).filter(j => !linked.has(j.id)) }) : []).map(r => ({ ...r, tab: "convert" })),
  ];
  return arrange(rows).filter(r => r.group !== "finished");
}
// The drives with too little room for the downloads that wait. The server names them only to people who can
// change the settings, so nobody else gets a row. Its name opens Admin's Status, where there is an Admin.
export function lowSpaceRows(st, mayAdmin) {
  const low = st?.download_low_space;
  return (low?.drives ?? []).map((d, i) => ({
    key: `s${d.mount ?? i}`, name: d.mount ?? "A drive", flag: "you", word: "Short of space", group: "need", tone: "warn", at: 0,
    text: d.free < low.limit ? `${d.free ? fmt(d.free) : "0 B"} free, and ${fmt(low.limit)} is kept free, so downloads wait`
      : `${fmt(d.free)} free: not enough for a waiting download with ${fmt(low.limit)} kept free`,
    tab: "download", section: mayAdmin ? "status" : "", size: "", stages: [], now: 0, acts: [], more: [], links: [], facts: [],
  }));
}
// The queues that are paused while something waits in them, and whether downloads wait for space.
export const pausedQueues = (st, rows) =>
  [["download", st?.downloads_paused, "downloads paused"], ["convert", st?.paused, "conversions paused"]]
    .filter(([tab, paused]) => paused && rows.some(r => r.tab === tab && r.group === "waiting")).map(([, , words]) => words)
    .concat(rows.some(r => r.word === "Waiting for space") ? "short of space" : []);

// The strip's one line: {flag, name, pct, rest, need}. Null when there is nothing to say.
export function stripLine(rows, paused = []) {
  if (!rows.length) return null;
  const n = counts(rows), [run] = rows.filter(r => r.group === "running"), first = rows[0];
  const rest = [n.running > 1 && `${n.running - 1} more running`, n.waiting && `${n.waiting} waiting`, ...paused].filter(Boolean).join(", ");
  const need = n.need ? `${n.need} need${n.need === 1 ? "s" : ""} you` : "";
  if (run) return { flag: run.flag, name: run.name, pct: run.pct, rest, need };
  return { flag: n.waiting ? "wait" : first.flag, name: n.waiting ? "" : first.name, pct: undefined, rest: rest || (n.need === 1 ? first.word : ""), need };
}

export function counts(rows) {
  const n = { all: rows.length, need: 0, running: 0, waiting: 0, finished: 0 };
  for (const r of rows) n[r.group]++;
  return n;
}
// stay: keys that are kept even though they belong to another filter by now, because you are reading them.
export const shown = (rows, filter, stay) => (filter === "all" ? rows : rows.filter(r => r.group === filter || stay.has(r.key)));
