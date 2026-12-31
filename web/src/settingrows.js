// The Admin page's server settings: what each row shows, and what Save changes has to send. Plain functions,
// no page; web/test/settingrows.test.js runs it. Drafts are what you typed or ticked and haven't saved:
// {setting name: text}. "" goes back to the default, as an emptied field always has.

// Speeds and sizes are in bytes; the forms take dl-queue's sizes ("500K", "5M").
export function rateText(n) {
  if (!n) return "";
  for (const [u, f] of [["G", 1024 ** 3], ["M", 1024 ** 2], ["K", 1024]]) if (n % f === 0) return n / f + u;
  return String(n);
}
const SIZES = ["download_rate", "min_free"];
const shown = (r, v) => (SIZES.includes(r.name) && /^\d+$/.test(v) ? rateText(+v) || "0" : v);

// Row: the server's, plus head (its group's name on the first of a group), isBool, field (what the input
// holds), checked, changed (Save would send it) and note.
export function settingRows(rows, drafts = {}) {
  let group = "";
  return (rows ?? []).map(r => {
    const head = r.group !== group ? (group = r.group) : null;
    const value = shown(r, r.value), running = shown(r, r.running), def = shown(r, r.default);
    const isBool = r.default === "true" || r.default === "false";
    const draft = r.locked ? undefined : drafts[r.name];
    const field = draft ?? value;
    const changed = draft !== undefined && (draft.trim() === "" ? r.saved !== null : draft.trim() !== value);
    return {
      ...r, head, value, running, default: def, isBool, field, changed,
      checked: (field === "" ? def : field) === "true",
      note: noteOf(r, { value, running, def, isBool, toDefault: changed && draft.trim() === "" }),
    };
  });
}

const words = (isBool, v) => (isBool ? (v === "true" ? "on" : "off") : v || "empty");
function noteOf(r, { value, running, def, isBool, toDefault }) {
  if (r.locked) return { text: r.applies === "env" ? `Only in .env${r.locked !== ".env only" ? ` (set in ${r.locked})` : ""}.` : `Set in ${r.locked}.` };
  const text = toDefault ? `Goes back to the default (${words(isBool, def)}) when you save.` : r.saved !== null ? "Saved here." : def ? `Default: ${words(isBool, def)}.` : "Empty by default.";
  if (r.applies !== "restart") return { text };
  // From the server's answer only: what is saved and what harbor runs with.
  return running !== value ? { text, restart: `Restart harbor to use it (running with ${words(isBool, running)}).` } : { text: text + " Applies after a restart." };
}

// Saves the changed rows one at a time with `send(name, value)`, so each is checked and audited on its own.
// A refusal doesn't stop the others; being signed out does. Answers {sent: {name: draft}, refused: {name: message}}.
export async function saveAll(rows, send) {
  const sent = {}, refused = {};
  for (const r of rows.filter(x => x.changed)) {
    try { await send(r.name, r.field.trim()); sent[r.name] = r.field; }
    catch (e) {
      refused[r.name] = e.message;
      if (e.message === "signed out") break;
    }
  }
  return { sent, refused };
}

// The drafts left after a save: without those sent, unless you typed on meanwhile.
export const left = (drafts, sent) => Object.fromEntries(Object.entries(drafts).filter(([k, v]) => sent[k] !== v));

const s = n => (n === 1 ? "" : "s");
export function outcome({ sent, refused }) {
  const ok = Object.keys(sent).length, no = Object.keys(refused).length;
  const out = Object.values(refused).includes("signed out");
  return [
    ok && `Saved ${ok} setting${s(ok)}.`,
    out ? "The rest wasn't saved: you are signed out." : no && `${no} wasn't accepted: see the message under ${no === 1 ? "it" : "each"}.`,
  ].filter(Boolean).join(" ");
}
