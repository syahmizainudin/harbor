// Talking to the local Harbor server. Shared by the background worker and the popup.
//
// Harbor accepts these requests because they come from this extension's fixed origin
// (chrome-extension://<id>, set by Chrome) and carry the user's extension token (made in Harbor's
// Account window), which says who is sending. The API key is never handled here: Harbor uses the
// key from its .env file when a download arrives without one.

export const DEFAULT_URL = "http://localhost:8765";
export const ARCHIVE_RE = /\.(zip|cbz|cbr|rar|7z|cb7|pdf|epub)(?:$|[?#])/i;

export async function settings() {
  const s = await chrome.storage.local.get({ harborUrl: DEFAULT_URL, dest: "", convert: true, token: "", preset: "" });
  s.harborUrl = s.harborUrl.replace(/\/+$/, "") || DEFAULT_URL;
  return s;
}

async function call(path, body) {
  const { harborUrl, token } = await settings();
  const headers = token ? { "X-Harbor-Token": token } : {};
  let r;
  try {
    r = await fetch(harborUrl + path, body === undefined ? { headers } : {
      method: "POST",
      headers: { ...headers, "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error(`Harbor isn't running at ${harborUrl}`);
  }
  const data = await r.json().catch(() => ({}));
  if (r.status === 401) {
    const err = new Error(token ? "Harbor didn't accept the token: make a new one in Harbor → Account" : "Sign in: paste a token from Harbor → Account into Settings below");
    err.signedOut = true;
    throw err;
  }
  if (r.status === 403) throw new Error("Harbor refused this extension (check HARBOR_EXTENSION_ORIGINS)");
  if (!r.ok) throw new Error(data.error || `Harbor answered ${r.status}`);
  return data;
}

export const state = () => call("/api/state");

/** Whether one of Harbor's modules is on (HARBOR_CONVERT, _DOWNLOAD, _LIBRARY, _GAMES). A Harbor
 * from before modules sends no list: everything is on. */
export const moduleOn = (st, name) => !Array.isArray(st.harbor?.modules) || st.harbor.modules.includes(name);

/** Queue URLs in Harbor's download queue, with the chosen preset (made in Harbor's Downloads tab)
 * or Harbor's own defaults. Returns {added, duplicates}. */
export async function send(urls) {
  urls = [...new Set(urls.filter(u => /^https?:\/\//i.test(u)))];
  if (!urls.length) throw new Error("No http(s) links to send");
  const [st, s] = await Promise.all([state(), settings()]);
  if (!moduleOn(st, "download")) throw new Error("Downloads are off on this Harbor (HARBOR_DOWNLOAD)");
  const h = st.harbor || {};
  let p = {};
  if (s.preset) {
    p = (h.download_presets || []).find(x => x.name === s.preset);
    if (!p) throw new Error(`Harbor has no preset “${s.preset}” any more: choose another in the Harbor popup`);
  }
  const dest = p.download_dir || s.dest || h.download_dir;
  if (!dest) throw new Error("Choose a save-to folder in the Harbor popup, or set HARBOR_DOWNLOAD_DIR");
  const mode = p.auth_mode || h.auth_mode || "none";
  if (mode !== "none" && mode !== "auto" && !h.has_key) {  // "auto": harbor picks a saved site key
    throw new Error("Harbor has no API key in its .env (HARBOR_API_KEY), or set HARBOR_AUTH_MODE=none");
  }
  return call("/api/download/add", {
    urls,
    dest,
    auth: { mode, name: (p.auth_mode ? p.auth_name : h.auth_name) || "", key: "" },
    lane: p.lane || "",
    after: afterFor(p, s, st),
  });
}

/** What happens after each download, the same shape as the Downloads tab's downloadAfter(): the
 * preset's settings, else the popup's convert box and Harbor's defaults. A preset made with "Add to
 * Games" carries a games folder id: the .zip is unpacked there instead (never converted). */
export function afterFor(p, s, st) {
  const h = st.harbor || {};
  const a = {
    convert: (p.convert ?? s.convert) && moduleOn(st, "convert"),  // never asked for while Convert is off
    quality: p.quality ?? st.defaults?.quality ?? 80,
    method: p.method ?? st.defaults?.method ?? 4,
    delete_original: p.delete_original ?? h.delete_original ?? true,
  };
  if (p.games) Object.assign(a, { convert: false, delete_original: false, games: { root: p.games } });
  return a;
}

/** Active (queued or running) counts. */
export function activeCounts(st) {
  const active = j => j.state === "queued" || j.state === "running";
  return { downloads: (st.downloads || []).filter(active).length, conversions: (st.jobs || []).filter(active).length };
}
