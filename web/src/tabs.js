// The sidebar: the tabs (static buttons in harbor/ui/<name>.html, plus third-party modules' tabs added
// here), what each user may see, the groups, and collapsing. The panes are static too; this shows one at a
// time. It also lists the tabs for the phone's bottom bar (PhoneBar.svelte).
import { admin as adm } from "./admin.svelte.js";
import { convert as cv } from "./convert.svelte.js";
import { $, store, visit } from "./core.js";
import { download as dl } from "./download.svelte.js";
import { search } from "./dialogs.js";
import { home } from "./home.svelte.js";
import { groupStarts } from "./nav.js";
import { isSearchKey } from "./searchrows.js";
import { can, shell } from "./shell.svelte.js";

// Reloading keeps the open tab; a new visit starts on Home.
const startTab = visit.get("tab"); // a third-party module's tab is only known after the first state

const FRAMES = { library: "libFrame", games: "gamesFrame", video: "videoFrame" }; // each frames the page at /<tab>

// While a book is open, the reader has the whole window. Search can leave it for another tab and come back.
// The reader then keeps its size, out of sight: with none (hidden), an EPUB's page would scroll to its end
// and save that as your place.
let reading = false;
function setReading(open, tab = shell.tab) {
  const here = tab === "library", away = open && !here;
  reading = open;
  document.body.classList.toggle("reading", open && here);
  $("pane-library").classList.toggle("away", away);
  $("pane-library").hidden = !here && !away;
}
// The reader calls focus() when a book, and then its chapter, has loaded, also when you left before that or
// opened a dialog over it. What you type would then turn the pages of a book you can't see, so its focus()
// does nothing until the library is in front again.
const inFront = () => shell.tab === "library" && !document.querySelector("dialog[open]");
const quieted = new WeakSet(); // a page loaded later is another document
function quiet(frame) {
  const page = frame.contentDocument, win = page?.defaultView; // null for a page of another site
  if (!win || quieted.has(page)) return;
  quieted.add(page);
  for (const it of [win, win.HTMLElement.prototype]) {
    const focus = it.focus;
    it.focus = function (...how) { if (inFront()) focus.apply(this, how); };
  }
  page.addEventListener("load", e => { if (e.target.tagName === "IFRAME") quiet(e.target); }, true); // a chapter, before the reader's own load handler
}

export function showTab(name) {
  quiet($("libFrame"));
  for (const t of document.querySelectorAll(".tab")) {
    const on = t.dataset.tab === name;
    t.setAttribute("aria-selected", on);
    if (t.dataset.tab !== "library") $("pane-" + t.dataset.tab).hidden = !on;
  }
  setReading(reading, name);
  const full = document.fullscreenElement; // a video or a book left by Search
  if (full && !$("pane-" + name)?.contains(full)) document.exitFullscreen().catch(() => {});
  // The library loads the first time its tab opens, not with every harbor page view.
  if (FRAMES[name] && !$(FRAMES[name]).src) $(FRAMES[name]).src = "/" + name;
  const frame = $("pane-" + name)?.querySelector("iframe[data-src]"); // a third-party module's tab
  if (frame && !frame.src) frame.src = frame.dataset.src;
  if (name === "admin") adm.wake(); // the audit log and series load again
  shell.tab = name;
  home.active = name === "home";
  visit.set("tab", name);
  if (reading && name === "library") $("libFrame").focus(); // the reader's keys work at once
}

// Opens a framed tab at an address of its page ("#series/3"), or as it was left without one.
export function openAt(name, hash) {
  if (hash) {
    const frame = $(FRAMES[name]);
    // Until the page is there (never opened, still loading, or signed out), it is loaded at the address.
    if (frame.contentWindow?.location.pathname === "/" + name) {
      frame.contentWindow.location.hash = hash;
      // The library's page changes what is under an open book, not the book itself; loaded again, it saves
      // the place and shows the address. It opens another book by itself.
      if (name === "library" && reading && !hash.startsWith("#book/")) {
        setReading(false);
        frame.contentWindow.location.reload();
      }
    } else frame.src = "/" + name + hash;
  }
  showTab(name);
}
export const currentTab = () => shell.tab;

// A click on a tab, in the sidebar or the phone's bar. The tabs with live queues poll at once.
let clicked = () => {};
export function openTab(name) { showTab(name); clicked(name); }

export function addLinks() {
  openTab("download");
  $("urls").focus();
}

// A tab's queued and running jobs, on its sidebar button and in the phone's bar.
export function setBadge(name, n) {
  const badge = $("badge-" + name);
  if (badge.textContent !== String(n || "")) badge.textContent = n || "";
  shell.counts[name] = n;
}

// The tabs now shown: the gap before each group, and the list for the phone's bar.
function listTabs() {
  const shown = [...document.querySelectorAll(".tab")].filter(t => !t.hidden);
  const starts = groupStarts(shown.map(t => t.dataset.tab));
  for (const t of shown) t.toggleAttribute("data-group", starts.includes(t.dataset.tab));
  shell.tabs = shown.map(t => ({ name: t.dataset.tab, label: t.querySelector(".txt").textContent, icon: t.querySelector("svg").outerHTML }));
}

const on = () => shell.on;
const TAB_NEEDS = {
  home: () => true,
  convert: () => on().convert && can("convert"),
  download: () => on().download && can("download"),
  library: () => on().library && can("library.read"),
  games: () => on().games && (can("games.play") || can("games.manage")),
  video: () => on().video && (can("video.watch") || can("video.manage")),
  admin: () => shell.perms !== null && (can("users.manage") || can("roles.manage") || (on().library && can("library.edit"))
    || (on().download && can("download.lanes")) || can("settings.manage")),
};

export const mayOpen = tab => TAB_NEEDS[tab]();

// What the user may use, from their permissions and the modules that are on: the tabs, the queue-wide
// buttons, the "Then" choice and the Admin sections.
export function applyAccess() {
  for (const [tab, ok] of Object.entries(TAB_NEEDS)) $("tab-" + tab).hidden = !ok();
  $("addLinks").hidden = !mayOpen("download");
  $("searchBtn").hidden = false;
  listTabs();
  const current = currentTab();
  if (!current || !TAB_NEEDS[current]()) {
    const first = Object.keys(TAB_NEEDS).find(t => TAB_NEEDS[t]());
    if (first) showTab(first);
  }
  const perms = shell.perms;
  cv.seeAll = dl.seeAll = can("jobs.see_all");
  dl.lanePause = can("download.lanes");
  cv.canDelete = can("delete_original");
  if (!cv.canDelete) cv.deleteOriginal = false;
  dl.convertOn = on().convert;
  dl.canConvert = can("convert") && on().convert;
  if (!dl.canConvert && dl.then === "convert") dl.then = "keep";
  adm.perms = perms;
  Object.assign(adm.allowed, { // Library access is offered when the state has admin_libraries
    users: can("users.manage") && perms !== null,
    roles: (can("users.manage") || can("roles.manage")) && perms !== null,
    series: on().library && can("library.edit") && perms !== null,
    audit: can("users.manage") && perms !== null,
    lanes: on().download && can("download.lanes") && perms !== null,
    settings: can("settings.manage") && perms !== null,
    status: can("settings.manage") && perms !== null,
  });
  adm.wake();
}

// harbor.tabs: modules from HARBOR_MODULES_EXTRA that frame one of their pages in a tab of their own,
// shown to those with its permission (any signed-in user when it names none).
export function renderExtraTabs(list) {
  let added = false;
  for (const t of list || []) {
    if (TAB_NEEDS[t.name] || $("tab-" + t.name)) continue;
    const b = document.createElement("button");
    Object.assign(b, { className: "tab", id: "tab-" + t.name, title: t.label, hidden: true });
    b.setAttribute("role", "tab");
    b.setAttribute("aria-controls", "pane-" + t.name);
    b.dataset.tab = t.name;
    b.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="4" width="16" height="16" rx="2"/><path d="M4 10h16M10 10v10"/></svg><span class="txt"></span>';
    b.querySelector(".txt").textContent = t.label;
    b.onclick = () => openTab(t.name);
    $("tab-admin").before(b);
    const pane = document.createElement("div");
    Object.assign(pane, { id: "pane-" + t.name, className: "pane-frame", hidden: true });
    pane.setAttribute("role", "tabpanel");
    const frame = document.createElement("iframe");
    frame.title = t.label;
    frame.dataset.src = t.page;
    pane.append(frame);
    $("pane-admin").before(pane);
    TAB_NEEDS[t.name] = t.perm ? () => can(t.perm) : () => !shell.accountsOn || shell.account !== null;
    added = true;
  }
  if (!added) return;
  applyAccess();
  const t = (list || []).find(x => x.name === startTab);
  if (t && TAB_NEEDS[t.name]()) showTab(t.name);
}

function setNarrow(narrow) {
  document.body.classList.toggle("narrow", narrow);
  $("collapse").firstElementChild.textContent = narrow ? "»" : "«";
  $("collapse").title = narrow ? "Expand the sidebar" : "Collapse the sidebar";
  store.set("narrow", narrow ? "1" : "");
}

// Once, at load: the tab buttons, the remembered tab and sidebar width, and the library reader's messages.
export function startTabs(onTabClick) {
  for (const t of document.querySelectorAll(".tab")) t.onclick = () => openTab(t.dataset.tab);
  clicked = onTabClick;
  $("addLinks").onclick = addLinks;
  $("searchBtn").onclick = () => search.open();
  showTab(TAB_NEEDS[startTab] ? startTab : "home");
  if (startTab === "admin") $("tab-admin").hidden = false;
  $("collapse").onclick = () => setNarrow(!document.body.classList.contains("narrow"));
  setNarrow(store.get("narrow") === "1");
  // The library's reader says when a book opens or closes; the sidebar steps aside while it's open.
  window.addEventListener("message", e => {
    if (e.origin !== location.origin || e.source !== $("libFrame").contentWindow) return;
    quiet($("libFrame"));
    if (e.data?.type === "shelf-reader") setReading(!!e.data.open);
  });
  // A book can open before the library's page has loaded in full, so a key pressed here does this too.
  $("libFrame").addEventListener("load", e => quiet(e.target));
  document.addEventListener("keydown", () => quiet($("libFrame")), true);
  // A dialog closed over an open book: the reader's keys work again.
  document.addEventListener("close", () => {
    if (reading && shell.tab === "library" && !document.querySelector("dialog[open]")) $("libFrame").focus();
  }, true);
  // Keys pressed inside a framed tab go to its page, so each page it loads is listened to as well.
  for (const id of Object.values(FRAMES))
    $(id).addEventListener("load", e => e.target.contentWindow.addEventListener("keydown", k => {
      if (isSearchKey(k)) { k.preventDefault(); search.open(); }
    }));
}
