<!-- The Downloads tab's add box: links and magnets together, a sentence about what will happen, and the
     options behind Change. Links go to dl-queue, magnets to Real-Debrid (with debrid.use), and links too when
     you tick it. What the lines are and the sentences: addbox.js. Lines leave the box only once added. -->
<script>
  import { expand, found, keyWords, plan, some, sortLines, without } from "./addbox.js";
  import { api, say, store } from "./core.js";
  import { picker } from "./dialogs.js";
  import { download as dl, downloadAfter } from "./download.svelte.js";
  import { refresh } from "./poll.js";
  import { savePref } from "./prefs.js";
  import { shell } from "./shell.svelte.js";

  let msg; // #dlMsg
  let urls = $state("");
  let options = $state(store.get("dlOptions") === "1");
  let viaRD = $state(false); // links go to Real-Debrid too: for file hosts, until the page reloads, never saved
  let busy = $state(false), showKey = $state(false), secret = $state("");

  const st = $derived(dl.st);
  const debrid = $derived(st?.debrid ?? null); // {site, key, items, watch, videos}, with debrid.use
  const lanes = $derived(st?.download_lanes ?? []);
  const laneNames = $derived(lanes.map(l => l.name));
  const lines = $derived(sortLines(urls));
  const rd = $derived(viaRD && !!debrid);
  const direct = $derived(rd ? [] : lines.links); // what dl-queue gets; the rest is for Real-Debrid
  const forRD = $derived(rd ? [...lines.magnets, ...lines.links] : lines.magnets);
  const needsKey = $derived(!!debrid && !debrid.key && (rd || lines.magnets.length > 0));
  const usesKey = $derived(!rd && (direct.length > 0 || !forRD.length)); // Real-Debrid's downloads never use the form's key

  // "Then: Convert" follows the Convert tab's settings (or the preset's) as they change.
  const after = $derived(downloadAfter());
  const games = $derived(dl.gamesRoots.find(r => r.id === after.games?.root)?.path);
  const sentence = $derived(plan({
    dest: dl.dest.trim(), after, games, preset: dl.preset?.name, lane: lanes.length ? dl.lane : null,
    key: usesKey ? keyWords({ mode: dl.authMode, typed: !!dl.apiKey, env: dl.envKey }) : null,
  }));
  const note = $derived.by(() => {
    if (after.games) return `Each game .zip is unpacked into a new folder in ${games || "the games folder"}; the .zip is kept.`;
    if (!after.convert) return "Files are only saved.";
    const from = dl.preset ? `preset “${dl.preset.name}”` : "the Convert tab's settings";
    return `Uses ${from}: quality ${after.quality || "–"}%, effort ${after.method}, ${after.delete_original ? "downloaded .zip deleted after verify" : "downloaded .zip kept"}.`;
  });

  $effect(() => {
    if (st && dl.lane && !laneNames.includes(dl.lane)) dl.lane = ""; // the lane was removed
  });

  function showOptions(open) { options = open; store.set("dlOptions", open ? "1" : null); }

  // Fields that are your defaults: with accounts they're saved with your account (savePref), without
  // it this browser remembers them. While a preset is chosen they hold its values, which are neither.
  function setDest(e) {
    const v = e.target.value.trim();
    if (!dl.preset) store.set("dest", v);
    savePref({ download_dir: v });
  }
  function setAuthMode(e) {
    dl.authMode = e.target.value;
    if (!dl.preset) store.set("authMode", dl.authMode);
    savePref({ auth_mode: dl.authMode });
  }
  function setAuthName(e) {
    dl.authName = e.target.value;
    const v = dl.authName.trim();
    if (!dl.preset) store.set("authName", v);
    savePref({ auth_name: v });
  }
  function keepKey() { store.set("apiKey", dl.rememberKey && dl.apiKey ? dl.apiKey : null); }
  function setThen(e) {
    dl.then = e.target.value; // Add to Games is chosen per download (or preset), never saved as your default
    if (dl.then !== "games") savePref({ convert_downloads: dl.then === "convert" });
  }

  function choosePreset(name) {
    const p = dl.presets.find(x => x.name === name) || null;
    dl.preset = p;
    if (!p) return;
    if ("download_dir" in p) dl.dest = p.download_dir;
    if ("auth_mode" in p) dl.authMode = p.auth_mode;
    if ("auth_name" in p) dl.authName = p.auth_name;
    if ("games" in p) {
      const ok = dl.gamesRoots.some(r => r.id === p.games);
      dl.then = ok ? "games" : "keep";
      if (ok) dl.gamesRoot = p.games;
      else say(msg, "The preset's games folder isn't available to you any more: files will only be saved.", true);
    } else if ("convert" in p) dl.then = p.convert && dl.canConvert ? "convert" : "keep";
    dl.lane = p.lane && laneNames.includes(p.lane) ? p.lane : "";
    if (p.lane && !laneNames.includes(p.lane)) say(msg, `The preset's lane “${p.lane}” no longer exists: downloads use the default lane.`, true);
  }
  async function savePresets(list, select) {
    try {
      if (shell.accountsOn) await api("/api/account/prefs", { changes: { download_presets: list.length ? list : null } });
      else store.set("presets", list.length ? JSON.stringify(list) : null);
      dl.setPresets(list);
      choosePreset(select);
      return true;
    } catch (e) { say(msg, "Couldn't save the presets: " + e.message, true); return false; }
  }
  async function savePreset() {
    const name = (prompt("Name for this preset (the API key is never saved in it):", dl.preset?.name ?? "") || "").trim();
    if (!name) return;
    if (name.length > 60) return say(msg, "A preset name can be at most 60 characters.", true);
    const same = dl.presets.find(x => x.name.toLowerCase() === name.toLowerCase());
    if (same && !confirm(`Replace the preset “${same.name}”?`)) return;
    if (!same && dl.presets.length >= 20) return say(msg, "You can keep up to 20 presets. Delete one first.", true);
    const a = downloadAfter();
    const p = { name, download_dir: dl.dest.trim(), auth_mode: dl.authMode, auth_name: dl.authName.trim(), convert: a.convert, method: a.method, delete_original: a.delete_original };
    if (a.games) p.games = a.games.root;
    if (dl.lane) p.lane = dl.lane;
    if (a.quality >= 1 && a.quality <= 100) p.quality = a.quality;
    const list = dl.presets.filter(x => x !== same).concat(p).sort((x, y) => x.name.localeCompare(y.name));
    if (await savePresets(list, name)) say(msg, `Saved the preset “${name}”.`);
  }
  async function deletePreset() {
    const name = dl.preset?.name;
    if (!name || !confirm(`Delete the preset “${name}”? Downloads already queued aren't affected.`)) return;
    if (await savePresets(dl.presets.filter(x => x.name !== name), "")) say(msg, `Deleted the preset “${name}”.`);
  }

  async function saveDebridKey() {
    if (!secret.trim()) return say(msg, "Paste your Real-Debrid key first.", true);
    try {
      await api("/api/account/site-key-set", { label: "Real-Debrid", host: debrid.site, mode: "bearer", secret: secret.trim() });
      secret = "";
      say(msg, "Saved your key. You can change it under Your account, Sites.");
      refresh();
    } catch (e) { say(msg, e.message, true); }
  }

  // What stops the ordinary links, or the whole add: a message about a field in the options, which opens them.
  function missing() {
    const mode = dl.authMode;
    if (!dl.dest.trim()) return "Choose a folder to save to.";
    if (!usesKey || mode === "none" || mode === "auto") return "";
    if (!dl.apiKey && !dl.envKey) return "Enter the API key, or choose “No API key”.";
    if ((mode === "header" || mode === "query") && !dl.authName.trim()) return `Enter the ${mode === "header" ? "header" : "parameter"} name.`;
    return "";
  }

  async function sendLinks(list, dest) {
    const r = await api("/api/download/add", {
      urls: list, dest,
      after: downloadAfter(),
      auth: { mode: dl.authMode, key: dl.apiKey, name: dl.authName.trim() },
      lane: dl.lane,
    });
    const have = r.in_library || [];
    return `Queued ${some(r.added, "download")}` + (r.duplicates ? `, ${r.duplicates} already in queue` : "") + "." +
      (have.length ? ` Already in the library: ${have.slice(0, 3).map(b => `${b.book} (${b.file})`).join(", ")}${have.length > 3 ? ` and ${have.length - 3} more` : ""}.` : "") +
      (r.key_note ? ` Note: ${r.key_note}.` : "");
  }
  async function sendRD(list, dest) {
    const r = await api("/api/debrid/add", { links: expand(list), dest, lane: dl.lane, after: downloadAfter() });
    const said = [r.waiting && `${r.waiting} sent to Real-Debrid`, r.queued && `${r.queued} added to the queue through Real-Debrid`, r.duplicates && `${r.duplicates} already there`];
    return said.filter(Boolean).join(", ") + ".";
  }

  // The two kinds are sent on their own: one that is refused stays in the box, and the other is still added.
  async function add() {
    if (!direct.length && !forRD.length) return say(msg, "Paste at least one link.", true);
    const stop = missing();
    if (stop) { options = true; return say(msg, stop, true); }
    const dest = dl.dest.trim(), good = [], bad = [];
    const send = async (list, work) => {
      if (!list.length) return;
      try { good.push(await work(list, dest)); urls = without(urls, list); } catch (e) { bad.push(e.message); }
    };
    const toRD = [...forRD], toQueue = [...direct];
    busy = true;
    say(msg, "Adding…");
    if (!toRD.length || debrid?.key) await send(toRD, sendRD);
    else bad.push(debrid ? "Save your Real-Debrid key first" : "Magnets need Real-Debrid, which isn't on for you");
    await send(toQueue, sendLinks);
    busy = false;
    if (good.length && !dl.preset) { // a preset's folder is for this download, not the new default
      store.set("dest", dest);
      savePref({ download_dir: dest });
    }
    const why = [...new Set(bad)].map(b => b.replace(/\.$/, "")).join(". ");
    say(msg, [...good, why && (good.length ? `Not added, still in the box: ${why}.` : `${why}.`)].filter(Boolean).join(" "), bad.length > 0);
    refresh();
  }

  // Plays them in the Video tab as they arrive (HARBOR_VIDEO_REMOTE); nothing is saved, so no folder is needed.
  async function watch() {
    const list = [...forRD], left = direct.length;
    if (!list.length) return say(msg, left ? "To watch these links, tick “Fetch links with Real-Debrid” under Change." : "Paste at least one link.", true);
    busy = true;
    try {
      const r = await api("/api/debrid/add", { links: expand(list), watch: true });
      urls = without(urls, list);
      say(msg, (r.waiting ? "Sent to Real-Debrid. Play appears below when a file is ready." : r.queued ? "Getting the start of the video." : "Already there.") +
        (left ? " The other links are still in the box." : ""));
      refresh();
    } catch (e) { say(msg, e.message, true); }
    busy = false;
  }
</script>

<section class="panel" id="addBox">
  <label for="urls">{debrid ? "Links or magnets" : "Links"}, one per line</label>
  <textarea id="urls" placeholder={debrid ? "https://… or magnet:?xt=…" : "https://example.com/files/Chapter%2001.zip"} bind:value={urls}></textarea>
  <div class="note" id="dlFound">
    {#if needsKey}Real-Debrid fetches {rd ? "these links" : "magnets"} with your own account. Save its key once:
    {:else if lines.magnets.length && !debrid}{found({ magnets: [], links: lines.links }, false)} Magnets need Real-Debrid, which isn't on for you.
    {:else}{found(lines, rd) || "{1..20} in a link makes one link per number."}{/if}
  </div>
  {#if needsKey}
    <div class="keyset">
      <label for="debridKey">Your Real-Debrid key</label>
      <div class="field">
        <input type="password" id="debridKey" class="mono" autocomplete="off" spellcheck="false" bind:value={secret}>
        <button type="button" onclick={saveDebridKey}>Save key</button>
      </div>
      <div class="note">The private API token from your Real-Debrid account page. It's stored encrypted, sent only to Real-Debrid and never shown again.</div>
    </div>
  {/if}

  <div class="plan"><span id="dlPlan" class:warn={!!missing()}>{sentence}</span>
    <button class="link" type="button" aria-expanded={options} aria-controls="dlOptions" onclick={() => showOptions(!options)}>{options ? "Close options" : "Change"}</button></div>

  <div id="dlOptions" hidden={!options}>
    <div class="row" id="presetRow">
      <label for="preset" style="margin:0">Preset</label>
      <select id="preset" title="Fill in the folder, API key mode and convert settings from a saved set" value={dl.preset?.name ?? ""} onchange={e => choosePreset(e.target.value)}>
        <option value="">None</option>
        {#each dl.presets as p (p.name)}<option value={p.name}>{p.name}</option>{/each}
      </select>
      <button class="small" type="button" onclick={savePreset}>Save as preset…</button>
      <button class="small" type="button" hidden={!dl.preset} onclick={deletePreset}>Delete</button>
      <span hidden={!lanes.length}><label for="dlLane" style="margin:0 6px 0 0;display:inline">Lane</label><select id="dlLane" title="Download lanes have their own downloads at once, speed limit and hours (set on the Admin page)" value={dl.lane} onchange={e => (dl.lane = e.target.value)}>
        <option value="">Default</option>
        {#each lanes as l (l.name)}<option value={l.name}>{l.name}</option>{/each}
      </select></span>
    </div>

    <div class="grid">
      <div>
        <label for="dest">Save to folder</label>
        <div class="field">
          <input type="text" id="dest" class="mono" placeholder="/mnt/d/Downloads/Comics" value={dl.dest} oninput={e => (dl.dest = e.target.value)} onchange={setDest}>
          <button class="small" type="button" onclick={() => picker.open("download", dl.dest.trim())}>Open folder…</button>
        </div>
      </div>
      <div>
        <label for="authMode">API key sent as</label>
        <div class="field">
          <select id="authMode" value={dl.authMode} onchange={setAuthMode}>
            <option value="bearer">Authorization: Bearer &lt;key&gt;</option>
            <option value="header">Custom header</option>
            <option value="query">Query parameter</option>
            <option value="none">No API key</option>
            <option value="auto" hidden={!dl.autoKeys}>Saved site key (automatic)</option>
          </select>
          <input type="text" id="authName" class="mono" aria-label="Header or parameter name"
            placeholder={dl.authMode === "query" ? "api_key" : "X-API-Key"} hidden={!(dl.authMode === "header" || dl.authMode === "query")}
            value={dl.authName} oninput={setAuthName}>
        </div>
      </div>
    </div>

    <div class="grid" hidden={dl.authMode === "none" || dl.authMode === "auto"}>
      <div>
        <label for="apiKey">API key</label>
        <div class="field">
          <input type={showKey ? "text" : "password"} id="apiKey" class="mono" autocomplete="off" spellcheck="false"
            placeholder={dl.envKey ? "Using the key from .env" : ""} value={dl.apiKey} oninput={e => { dl.apiKey = e.target.value; keepKey(); }}>
          <button class="small" type="button" onclick={() => (showKey = !showKey)}>{showKey ? "Hide" : "Show"}</button>
        </div>
        <label class="check" style="margin-top:6px"><input type="checkbox" checked={dl.rememberKey} onchange={e => { dl.rememberKey = e.target.checked; keepKey(); }}> Remember the key in this browser</label>
        <div class="note" hidden={!dl.envKey} style="margin-top:6px">Harbor has an API key from its .env file. Leave the field empty to use it, or type a key to use that one instead.</div>
      </div>
    </div>

    <div class="row">
      <!-- The field keeps its natural width and the note takes the rest; on a narrow screen the selects shrink
           with the field instead of spilling over the note or out of the panel. -->
      <span class="field then">
        <label for="dlThen" style="margin:0">Then</label>
        <select id="dlThen" class="shrink" title="What happens to each file once it's downloaded" value={dl.then} onchange={setThen}>
          <option value="convert" disabled={!dl.canConvert} hidden={!dl.convertOn}>Convert .zip / .cbz to WebP .cbz</option>
          <option value="games" hidden={!dl.gamesRoots.length} disabled={!dl.gamesRoots.length}>Add to Games (unpack the game .zip)</option>
          <option value="keep">Keep the file</option>
        </select>
        <select aria-label="Games folder to unpack into" class="games-root" hidden={dl.then !== "games"}
          value={dl.gamesRoot} onchange={e => (dl.gamesRoot = +e.target.value)}>
          {#each dl.gamesRoots as r (r.id)}<option value={r.id}>{r.path}</option>{/each}
        </select>
      </span>
      <span class="note then-note" id="dlConvertNote">{note}</span>
    </div>
    {#if debrid}
      <label class="check rd"><input type="checkbox" bind:checked={viaRD}> Fetch links with Real-Debrid <span class="note">for file-host links; magnets always go there</span></label>
    {/if}
  </div>

  <div class="row">
    <button class="primary" disabled={busy} onclick={add}>Add to queue</button>
    {#if debrid?.watch && debrid.key}<button disabled={busy} onclick={watch} title="Play in the Video tab while it arrives, kept in a cache and not in a folder">Watch without saving</button>{/if}
  </div>
  <div class="msg" id="dlMsg" role="status" bind:this={msg}></div>
</section>

<style>
  #dlFound { margin-top: 6px; }
  .keyset { margin-top: 10px; max-width: 560px; }
  .keyset .note { margin-top: 6px; }
  .plan { margin-top: 12px; overflow-wrap: anywhere; }
  .warn { color: var(--warn); }
  #dlOptions { margin-top: 10px; padding: 2px 14px 14px; border: 1px solid var(--line); border-radius: 8px; }
  .then { flex: 0 1 auto; min-width: 0; flex-wrap: wrap; align-items: center; }
  .games-root { flex: 1 1 12em; min-width: 0; max-width: 32em; }
  .shrink { min-width: 0; max-width: 100%; }
  .then-note { flex: 1 1 16em; }
  .rd { margin-top: 12px; flex-wrap: wrap; }
</style>
