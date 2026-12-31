// What Admin's Status section shows, worked out from GET /api/admin/status. No Svelte and no page here, so
// web/test/statusrows.test.js can run it.
import { fmt } from "./core.js";
import { ago } from "./homerows.js";

const s = n => (n === 1 ? "" : "s");
const size = n => (n ? fmt(n) : "0 B"); // fmt shows an unknown size for 0

const WORST = ["fail", "warn"];
// The checks: what needs someone first (problems, then warnings), the ones that passed apart, and one line
// about them all.
export function checkRows(checks) {
  const bad = WORST.flatMap(level => checks.filter(c => c.level === level));
  const count = level => bad.filter(c => c.level === level).length;
  const found = [count("fail") && `${count("fail")} problem${s(count("fail"))}`, count("warn") && `${count("warn")} warning${s(count("warn"))}`];
  const passed = checks.filter(c => c.level === "ok");
  return { bad, passed, summary: found.filter(Boolean).join(", ") || `All ${passed.length} checks passed.` };
}

// One row per drive: how full it is and the folders on it, each folder once with everything it is for. The
// folders of a library someone doesn't manage come without a path: one row says how many. keep: the space
// downloads leave free (0: off); a drive with less is low.
export function driveRows(drives, keep = 0) {
  return drives.map(d => {
    const folders = [];
    for (const { label, path } of d.folders) {
      if (path === null) {
        const same = folders.find(f => f.unnamed && f.labels[0] === label);
        if (same) same.unnamed++;
        else folders.push({ path, labels: [label], unnamed: 1 });
        continue;
      }
      const same = folders.find(f => f.path === path);
      if (same) { if (!same.labels.includes(label)) same.labels.push(label); }
      else folders.push({ path, labels: [label] });
    }
    const pct = d.total ? Math.min(100, Math.round((100 * (d.total - d.free)) / d.total)) : 0;
    for (const f of folders) if (f.unnamed) f.path = `${f.unnamed} folder${s(f.unnamed)}`;
    const low = d.free < keep;
    return { mount: d.mount ?? "A drive", pct, low, text: `${size(d.free)} free of ${size(d.total)}${low ? `, under the ${fmt(keep)} to keep free` : ""}`, folders };
  });
}

export function backupText({ count, last }, now) {
  if (!count) return "No backup yet.";
  const when = last ? `The newest was made ${ago(last, now)} (${new Date(last * 1000).toLocaleString()}). ` : "";
  return `${when}${count} backup${s(count)} kept.`;
}

// Rows with a note say what to do: restart after an update, or install what is pinned.
export function versionRows(versions) {
  return versions.map(v => {
    let note = "", bad = false;
    if (!v.running) [note, bad] = ["not installed", true];
    else if (v.disk && v.disk !== v.running) note = `${v.disk} is installed: restart harbor to use it`;
    else if (v.pinned && v.pinned !== v.running) [note, bad] = [`harbor needs ${v.pinned}`, true];
    return { name: v.name, running: v.running ?? "–", note, bad };
  });
}
