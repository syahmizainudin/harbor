<!-- Search: one box over Library, Video, Games and harbor's own places. Ctrl+K opens it (also from inside a
     framed tab, tabs.js), so do "/" and the Search buttons; g and a letter jumps to a tab. There is no search
     API: it asks what the tabs ask, so what you may see is checked where it always is. The matching is
     searchrows.js. -->
<script>
  import { tick, untrack } from "svelte";
  import { admin } from "./admin.svelte.js";
  import { api } from "./core.js";
  import { account, search, signIn } from "./dialogs.js";
  import { home } from "./home.svelte.js";
  import { askable, gameRows, groups, isSearchKey, JUMP, libraryRows, MOST, placeRows, step, videoRows, words } from "./searchrows.js";
  import { can, shell } from "./shell.svelte.js";
  import { addLinks, mayOpen, openAt, openTab } from "./tabs.js";

  const NONE = { rows: [], more: 0 }, WAIT = 200; // ms after the last key before the library is asked
  let dlg, box, list;
  let open = $state(false), q = $state(""), chosen = $state(null); // the key of the row picked with the arrows
  let books = $state.raw(NONE), videos = $state.raw([]), errors = $state({ library: "", video: "" });
  let waiting = $state(false); // the library hasn't answered for what is typed
  let videosWaiting = $state(false);
  let enter = false; // Enter was pressed before the first row was known: open it when it is
  let pressed = null; // where the mouse went down: a drag out of the box isn't a click beside the dialog

  const ws = $derived(words(q));
  const hasLibrary = $derived(shell.on.library && can("library.read"));
  const hasVideo = $derived(shell.on.video && can("video.watch"));
  const pending = $derived(ws.length > 0 && (waiting || (videosWaiting && !books.rows.length))); // what is first may still change
  const places = $derived(placeRows({ tabs: shell.tabs, sections: admin.offered, account: shell.account, accountsOn: shell.accountsOn }, ws));
  const found = $derived(open ? groups([
    ["Library", ws.length && hasLibrary ? books : NONE],
    ["Video", ws.length && hasVideo ? videoRows(videos, ws) : NONE],
    ["Games", ws.length && mayOpen("games") ? gameRows(home.st?.games ?? [], ws) : NONE],
    ["Go to", places],
  ]) : []);
  const rows = $derived(found.flatMap(g => g.rows));
  const active = $derived(rows.find(r => r.key === chosen) ?? rows[0]);
  const keys = $derived(Object.entries(JUMP).map(([k, tab]) => [k, shell.tabs.find(t => t.name === tab)?.label]).filter(([, label]) => label));

  let turn = 0, timer = 0;
  search.open = async () => {
    if (!shell.tabs.length) return; // before the first answer says who this is
    if (dlg.open) { box.select(); return; }
    if (document.querySelector("dialog[open]")) return; // another dialog has the page
    q = ""; books = NONE; videos = []; chosen = null; errors = { library: "", video: "" }; waiting = enter = false;
    open = true;
    dlg.showModal();
    await tick();
    box.focus();
    const mine = ++turn;
    if (!hasVideo) return;
    videosWaiting = true;
    let got = [], err = "";
    try { got = (await api("/api/video/series")).series; }
    catch (e) { err = `Video couldn't be searched: ${e.message}`; }
    if (mine !== turn) return;
    videos = got;
    errors.video = err;
    videosWaiting = false;
    answered();
  };
  function closed() { open = videosWaiting = false; turn++; asked++; clearTimeout(timer); }
  // Someone else on this page, or other permissions: what was found may not be theirs to see.
  const who = $derived(JSON.stringify([shell.account?.name, shell.perms, shell.on]));
  let was = "";
  $effect(() => { if (who !== was) { was = who; if (untrack(() => open)) dlg.close(); } });

  async function answered() {
    await tick();
    if (!enter || pending) return;
    enter = false;
    if (active) go(active);
  }

  let asked = 0;
  function typed() {
    chosen = null;
    enter = false;
    list.scrollTop = 0; // the first row is the chosen one again
    const mine = ++asked, text = q.trim();
    clearTimeout(timer);
    waiting = hasLibrary && askable(text);
    if (!waiting) { books = NONE; errors.library = ""; return; }
    timer = setTimeout(async () => {
      const ask = kind => api(`/api/library/${kind}?limit=${MOST}&q=${encodeURIComponent(text)}`);
      let got = NONE, err = "";
      try { got = libraryRows(...(await Promise.all([ask("series"), ask("search")]))); }
      catch (e) { err = `The library couldn't be searched: ${e.message}`; }
      if (mine !== asked || !open) return;
      books = got;
      errors.library = err;
      waiting = false;
      answered();
    }, WAIT);
  }

  function go(r) {
    dlg.close();
    if (r.hash) openAt(r.tab, r.hash);
    else if (r.tab) openTab(r.tab);
    else if (r.section) { admin.choose(r.section); openTab("admin"); }
    else if (r.does === "links") addLinks();
    else (r.does === "account" ? account : signIn).open();
  }
  async function move(by) {
    enter = false;
    chosen = step(rows, active?.key, by);
    await tick();
    dlg.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: "nearest" });
  }
  function inBox(e) {
    if (e.isComposing) return; // choosing a word in an input method
    if (e.key === "ArrowDown") move(1);
    else if (e.key === "ArrowUp") move(-1);
    else if (e.key === "Enter") { if (pending && !chosen) enter = true; else if (active) go(active); }
    else return;
    e.preventDefault();
  }

  let g = 0; // when g was pressed
  function key(e) {
    if (isSearchKey(e)) { e.preventDefault(); search.open(); return; }
    const jump = Date.now() - g < 1500;
    g = 0;
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || e.repeat || document.querySelector("dialog[open]")
      || e.target.closest?.("input, textarea, select, [contenteditable]")) return;
    if (e.key === "/") { e.preventDefault(); search.open(); return; }
    const k = e.key.toLowerCase(), tab = JUMP[k];
    if (jump && tab && shell.tabs.some(t => t.name === tab)) { e.preventDefault(); openTab(tab); }
    else if (k === "g") g = Date.now();
  }
  const gone = e => (e.currentTarget.hidden = true); // a picture that isn't there leaves the letter
</script>

<svelte:window onkeydown={key} />

<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions (Escape and Close do the same) -->
<dialog id="searchDlg" aria-label="Search" bind:this={dlg} onclose={closed} 
  onpointerdown={e => (pressed = e.target)} onclick={e => { if (e.target === dlg && pressed === dlg) dlg.close(); }}>
  <div class="dlg-head">
    <input type="text" role="combobox" aria-label="Search" aria-expanded={rows.length > 0} aria-controls="searchList" aria-autocomplete="list"
      aria-activedescendant={active ? "find-" + active.key : undefined} placeholder="A book, a video, a game or a page" autocomplete="off"
      autocapitalize="off" spellcheck="false" enterkeyhint="go" bind:this={box} bind:value={q} oninput={typed} onkeydown={inBox}>
    <button class="link" onclick={() => dlg.close()}>Close</button>
  </div>
  <div class="found" bind:this={list}>
    {#each Object.values(errors).filter(Boolean) as e (e)}<div class="msg err" role="alert">{e}</div>{/each}
    <div id="searchList" role="listbox" aria-label="Results" aria-busy={pending}>
      {#each found as group (group.name)}
        <div role="group" aria-label={group.more > 0 ? `${group.name}, ${group.more} more not shown` : group.name}>
          <div class="head" aria-hidden="true">{group.name}</div>
          {#each group.rows as r (r.key)}
            <button role="option" tabindex="-1" id="find-{r.key}" title={r.title} aria-selected={r === active} onclick={() => go(r)}>
              {#if r.hash}<span class="pic"><span aria-hidden="true">{r.title.slice(0, 1).toUpperCase()}</span>
                {#if r.pic}{#key r.pic}<img src={r.pic} alt="" loading="lazy" onerror={gone}>{/key}{/if}</span>{/if}
              <span class="what"><span class="t">{r.title}</span>{#if r.sub}<span class="note">{r.sub}</span>{/if}</span></button>
          {/each}
          {#if group.more > 0}<div class="note more" aria-hidden="true">and {group.more} more in {group.name}</div>{/if}
        </div>
      {/each}
    </div>
    {#if !rows.length}<div class="empty" role="status">{pending || (ws.length && videosWaiting) ? "Searching…" : "Nothing matches."}</div>{/if}
  </div>
  <div class="dlg-foot note"><span><kbd>g</kbd> then {#each keys as [k, label], i (k)}{i ? ", " : ""}<kbd>{k}</kbd> {label}{/each}</span></div>
</dialog>

<style>
  dialog { width: min(600px, calc(100vw - 32px)); margin-top: min(12vh, 100px); max-height: min(620px, calc(100dvh - 120px)); }
  dialog[open] { display: flex; flex-direction: column; }
  .dlg-head, .dlg-foot { flex: none; }
  .dlg-head { flex-wrap: nowrap; }
  .dlg-head input { flex: 1; min-width: 0; }
  .found { flex: 1; min-height: 0; overflow: auto; padding: 4px 8px 8px; }
  .head { padding: 10px 8px 4px; color: var(--muted); font-size: 12px; font-weight: 600; }
  [role="option"] { display: flex; align-items: center; gap: 10px; width: 100%; min-height: 36px; padding: 4px 8px; border: none; background: none; text-align: left; }
  [role="option"]:hover { background: var(--hover); filter: none; }
  [role="option"][aria-selected="true"] { background: var(--chip); box-shadow: inset 3px 0 0 var(--accent); }
  .pic { position: relative; flex: none; display: grid; place-items: center; width: 30px; height: 40px; border-radius: 4px; overflow: hidden;
         background: var(--bar); color: var(--muted); font-weight: 600; }
  .pic img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
  .what { flex: 1; min-width: 0; }
  /* Two lines, because the volume number comes last. */
  .t { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; line-clamp: 2; overflow: hidden; overflow-wrap: anywhere; line-height: 1.3; }
  .what .note { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .more { padding: 4px 8px; }
  kbd { padding: 0 5px; border: 1px solid var(--line); border-radius: 4px; font: 12px ui-monospace, Menlo, Consolas, monospace; }
  @media (max-width: 720px) {
    dialog { margin-top: 12px; max-height: calc(100dvh - 24px); }
    .dlg-foot { display: none; } /* no keyboard */
    [role="option"] { min-height: 48px; }
  }
</style>
