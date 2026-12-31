// Small helpers every part of the page uses. They used to be the hand-written script's globals.
import { signIn } from "./dialogs.js";

export const $ = id => document.getElementById(id);

// This browser's own settings (the sidebar, the open tab and sections, and without accounts the
// download fields and presets). The "cbzwebp." prefix is kept so nothing remembered is lost.
export const store = {
  get(k, d = null) { try { const v = localStorage.getItem("cbzwebp." + k); return v === null ? d : v; } catch { return d; } },
  set(k, v) { try { v === null ? localStorage.removeItem("cbzwebp." + k) : localStorage.setItem("cbzwebp." + k, v); } catch {} },
};

// This visit only: kept when the page reloads, gone with the browser tab.
export const visit = {
  get(k) { try { return sessionStorage.getItem("cbzwebp." + k); } catch { return null; } },
  set(k, v) { try { sessionStorage.setItem("cbzwebp." + k, v); } catch {} },
};

export function fmt(n) {
  if (!n) return "–";
  const u = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return n.toFixed(i ? 1 : 0) + " " + u[i];
}
export function base(p) { return String(p || "").split("/").pop(); }

// GET with no body, POST JSON with one. A 401 opens the sign-in dialog.
export async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} :
    { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (r.status === 401) { signIn.open("Your session has ended. Sign in again to carry on."); throw new Error("signed out"); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || r.statusText);
  return data;
}

// A message line: a plain element no component renders content into.
export function say(el, text, err) { el.textContent = text; el.className = "msg" + (err ? " err" : ""); }
