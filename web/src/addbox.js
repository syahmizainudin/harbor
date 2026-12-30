// The Downloads tab's add box: what its lines are, where each goes, and the sentences about them. Plain
// functions, no page. dl-queue (expand_ranges) and modules/debrid.py (check_link) decide in the end.

const RANGE = /\{(\d+)\.\.(\d+)\}/g; // as dl-queue's RANGE_RE
export const RANGE_MAX = 500; // dl-queue's MAX_EXPANDED

const trimmed = text => text.split("\n").map(s => s.trim()).filter(Boolean);

// The box's lines: magnets, which only Real-Debrid can fetch, and everything else, which is a link (or
// something the server refuses, with its reason).
export function sortLines(text) {
  const magnets = [], links = [];
  for (const line of trimmed(text)) (/^magnet:/i.test(line) ? magnets : links).push(line);
  return { magnets, links };
}

// How many links a line makes; a range the server refuses counts as the one line it is.
export function countOf(line) {
  const found = [...line.matchAll(RANGE)];
  if (found.length !== 1) return 1;
  const n = found[0][2] - found[0][1] + 1;
  return n >= 1 && n <= RANGE_MAX ? n : 1;
}
export const total = lines => lines.reduce((n, l) => n + countOf(l), 0);

// {01..20} written out, for Real-Debrid's list, which doesn't know ranges. Refused as dl-queue refuses it.
export function expand(lines) {
  return lines.flatMap(line => {
    const found = [...line.matchAll(RANGE)];
    if (!found.length) return [line];
    if (found.length > 1) throw new Error(`only one {a..b} range per link: ${line}`);
    const [all, a, b] = found[0], lo = +a, hi = +b;
    if (lo > hi) throw new Error(`a range counts up, like {1..20}: ${line}`);
    if (hi - lo + 1 > RANGE_MAX) throw new Error(`that's more than ${RANGE_MAX} links at once`);
    const width = a.startsWith("0") ? a.length : 0;
    return Array.from({ length: hi - lo + 1 }, (_, i) => line.replace(all, () => String(lo + i).padStart(width, "0")));
  });
}

// The box without the lines that were added, as it is now: what was typed meanwhile, or refused, stays.
export function without(text, lines) {
  const left = [...lines];
  return text.split("\n").filter(l => {
    const i = left.indexOf(l.trim());
    if (i >= 0) left.splice(i, 1);
    return i < 0;
  }).join("\n").replace(/^\n+/, "");
}

export const some = (n, one) => `${n} ${one}${n === 1 ? "" : "s"}`;

// What the box holds. rd: links go to Real-Debrid too.
export function found({ magnets, links }, rd) {
  const n = total(links), m = magnets.length;
  if (!n && !m) return "";
  if (rd) return [n && some(n, "link"), m && some(m, "magnet")].filter(Boolean).join(" and ") + " for your Real-Debrid account.";
  return [n && some(n, "download"), m && `${some(m, "magnet")} for your Real-Debrid account`].filter(Boolean).join(" and ") + ".";
}

// What will happen, in a sentence or two. after: downloadAfter(); games: the games folder's path;
// key: how the key is sent, null when nothing here uses one; lane: null when there are no lanes.
export function plan({ dest, after, games, preset, lane, key }) {
  if (!dest) return "Choose a folder to save to.";
  let s = `Save to ${dest}`;
  if (after.games) s += `, then unpack each game .zip into ${games || "the games folder"}`;
  else if (after.convert) s += `, then convert to WebP at ${after.quality || "–"}%${after.delete_original ? " and delete the downloaded .zip" : ""}`;
  s += ".";
  const rest = [key, lane === null ? "" : lane ? `lane “${lane}”` : "default lane"].filter(Boolean).join(", ");
  if (rest) s += ` ${rest[0].toUpperCase()}${rest.slice(1)}.`;
  return preset ? `Preset “${preset}”: ${s[0].toLowerCase()}${s.slice(1)}` : s;
}

// How the API key is sent, in words, never the key itself.
export function keyWords({ mode, typed, env }) {
  if (mode === "none") return "no API key";
  if (mode === "auto") return "your saved key for each site";
  return typed ? "the API key you typed" : env ? "harbor's API key" : "no API key entered yet";
}
