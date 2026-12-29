<!-- The Download tab (dl-queue's queue): the form, presets, lanes, the queue and its history. Mounted into
     #downloadApp in harbor/ui/download.html. Write a leading space as {" "}: Svelte drops it otherwise. -->
<script>
  import { api, fmt, say, store } from "./core.js";
  import Debrid from "./Debrid.svelte";
  import { picker } from "./dialogs.js";
  import History from "./History.svelte";
  import { refresh } from "./poll.js";
  import { savePref } from "./prefs.js";
  import { shell } from "./shell.svelte.js";
  import { showTab } from "./tabs.js";
  import { download as dl, downloadAfter } from "./download.svelte.js";

  const STATES = ["queued", "running", "done", "skipped", "failed", "cancelled"];
  let msg; // #dlMsg
  let urls = $state("");
  let showKey = $state(false);

  const st = $derived(dl.st);
  const jobs = $derived(st?.downloads ?? []);
  const lanes = $derived(st?.download_lanes ?? []);
  const laneNames = $derived(lanes.map(l => l.name));
  const paused = $derived(!!st?.downloads_paused);
  const convById = $derived(Object.fromEntries((st?.jobs ?? []).map(j => [j.id, j])));
  const count = $derived.by(() => {
    const c = {};
    for (const j of jobs) c[j.state] = (c[j.state] || 0) + 1;
    return c;
  });
  const got = $derived(jobs.filter(j => j.state === "done").reduce((s, j) => s + j.done, 0));

  // "Then: Convert" follows the Convert tab's settings (or the preset's) as they change.
  const after = $derived(downloadAfter());
  const note = $derived.by(() => {
    if (after.games) {
      const root = dl.gamesRoots.find(r => r.id === after.games.root);
      return `Each game .zip is unpacked into a new folder in ${root ? root.path : "the games folder"}; the .zip is kept.`;
    }
    if (!after.convert) return "Files are only saved.";
    const from = dl.preset ? `preset “${dl.preset.name}”` : "the Convert tab's settings";
    return `Uses ${from}: quality ${after.quality || "–"}%, effort ${after.method}, ${after.delete_original ? "downloaded .zip deleted after verify" : "downloaded .zip kept"}.`;
  });

  $effect(() => {
    const n = (count.queued || 0) + (count.running || 0);
    const badge = document.getElementById("badge-download");
    if (badge.textContent !== String(n || "")) badge.textContent = n || "";
  });
  $effect(() => {
    if (st && dl.lane && !laneNames.includes(dl.lane)) dl.lane = ""; // the lane was removed
  });

  const pct = j => Math.round(100 * j.done / j.total);
  const size = j => (j.state === "running" ? `${fmt(j.done)}${j.total ? " / " + fmt(j.total) : ""}` : j.done ? fmt(j.done) : "–");
  const laneTitle = l => `Lane: ${l.workers} at once${l.rate ? ", " + fmt(l.rate) + "/s" : ""}${l.hours ? ", hours " + l.hours : ""}`;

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
  function saveKey() { store.set("apiKey", dl.rememberKey && dl.apiKey ? dl.apiKey : null); }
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

  async function add() {
    const list = urls.split("\n").map(s => s.trim()).filter(Boolean);
    const dest = dl.dest.trim(), mode = dl.authMode;
    if (!list.length) return say(msg, "Enter at least one URL.", true);
    if (!dest) return say(msg, "Choose a folder to save to.", true);
    if (mode !== "none" && mode !== "auto" && !dl.apiKey && !dl.envKey) return say(msg, "Enter the API key, or choose “No API key”.", true);
    if ((mode === "header" || mode === "query") && !dl.authName.trim())
      return say(msg, `Enter the ${mode === "header" ? "header" : "parameter"} name.`, true);
    try {
      const r = await api("/api/download/add", {
        urls: list, dest,
        after: downloadAfter(),
        auth: { mode, key: dl.apiKey, name: dl.authName.trim() },
        lane: dl.lane,
      });
      if (!dl.preset) { // a preset's folder is for this download, not the new default
        store.set("dest", dest);
        savePref({ download_dir: dest });
      }
      const have = r.in_library || [];
      say(msg, `Queued ${r.added} download(s)` + (r.duplicates ? `, ${r.duplicates} already in queue` : "") + "." +
        (have.length ? ` Already in the library: ${have.slice(0, 3).map(b => `${b.book} (${b.file})`).join(", ")}${have.length > 3 ? ` and ${have.length - 3} more` : ""}.` : "") +
        (r.key_note ? ` Note: ${r.key_note}.` : ""));
      urls = "";
      refresh();
    } catch (e) { say(msg, e.message, true); }
  }
  async function post(path, body) { await api(path, body); refresh(); }
  function cancelAll() {
    if (confirm("Cancel every queued and running download?")) post("/api/download/cancel-all", {});
  }
  async function pauseLane(l) {
    try { await post("/api/download/lane-pause", { name: l.name, paused: !l.paused }); }
    catch (e) { say(msg, e.message, true); }
  }
</script>

<section class="panel">
  <label for="urls">File URLs (one per line; <span class="mono">{"{1..20}"}</span> in a URL makes one URL per number)</label>
  <textarea id="urls" placeholder="https://example.com/files/Chapter%2001.zip" bind:value={urls}></textarea>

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
          placeholder={dl.envKey ? "Using the key from .env" : ""} value={dl.apiKey} oninput={e => { dl.apiKey = e.target.value; saveKey(); }}>
        <button class="small" type="button" onclick={() => (showKey = !showKey)}>{showKey ? "Hide" : "Show"}</button>
      </div>
      <label class="check" style="margin-top:6px"><input type="checkbox" checked={dl.rememberKey} onchange={e => { dl.rememberKey = e.target.checked; saveKey(); }}> Remember the key in this browser</label>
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
    <button class="primary" onclick={add}>Add to queue</button>
  </div>
  <div class="msg" id="dlMsg" bind:this={msg}></div>
</section>

{#if st?.debrid}<Debrid debrid={st.debrid} />{/if}

<section class="panel">
  <div class="bar-head">
    <div class="stats">
      {#if st}
        {#each STATES.filter(k => count[k]) as k (k)}<span class="chip">{k} <b>{count[k]}</b></span>{/each}
        {#if got}<span class="chip">downloaded <b>{fmt(got)}</b></span>{/if}
        <span class="chip">{st.download_workers} download(s) at a time{#if paused}{" · "}<b>paused</b>{/if}</span>
        {#if st.download_rate}<span class="chip">limit <b>{fmt(st.download_rate)}/s</b></span>{/if}
        {#if st.download_hours}
          <span class="chip" title="New downloads start only in these hours">{#if st.download_waiting}<b>waiting until {st.download_hours.split("-")[0]}</b>{:else}hours {st.download_hours}{/if}</span>
        {/if}
        {#if st.download_fair}<span class="chip" title="The next download comes from the site with the fewest running">taking turns between sites</span>{/if}
        {#each lanes as l (l.name)}
          <span class="chip" title={laneTitle(l)}>{l.name} <b>{l.running}/{l.workers}</b>{#if l.queued}{` +${l.queued}`}{/if}{#if l.paused}{" · "}<b>paused</b>{:else if l.waiting}{" · waiting"}{/if}{#if dl.lanePause}<button class="link" onclick={() => pauseLane(l)}>{l.paused ? "Resume" : "Pause"}</button>{/if}</span>
        {/each}
      {/if}
    </div>
    <div class="actions" hidden={!dl.seeAll}>
      <button onclick={() => post("/api/download/pause", { paused: !paused })}>{paused ? "Resume" : "Pause"}</button>
      <button onclick={cancelAll}>Cancel all</button>
      <button onclick={() => post("/api/download/clear", {})}>Clear finished</button>
    </div>
  </div>
  <table>
    <thead><tr><th>File</th><th>State</th><th>Size</th><th>Details</th><th></th></tr></thead>
    <tbody>
      {#each jobs as j (j.id)}
        <tr>
          <td class="name">
            {j.name}<div class="dir">{j.url}</div>
            <div class="dir">→ {j.dest_dir}{#if j.auth_mode !== "none"}{" "}<span class="note">· key: {j.auth_mode}</span>{/if}{#if j.lane}{" "}<span class="note">· lane: {j.lane}</span>{/if}</div>
          </td>
          <td>
            <span class="state s-{j.state}">{j.state}</span>
            {#if j.state === "running"}
              {#if j.total}<div class="prog"><i style:width="{pct(j)}%"></i></div><span class="note">{pct(j)}%</span>
              {:else}<div class="prog indet"><i></i></div>{/if}
            {/if}
          </td>
          <td class="size">{size(j)}</td>
          <td>
            {j.message ?? ""}
            {#if j.output}<div class="note">{j.output}</div>{/if}
            {#if j.linked_id}
              {@const cj = convById[j.linked_id]}
              {#if cj}
                <div class="note">convert: <span class="state s-{cj.state}">{cj.state}</span>{" "}{cj.state === "running" ? `${cj.done}/${cj.total}` : cj.message ?? ""}{" "}<button class="link" onclick={() => showTab("convert")}>view</button></div>
              {:else}<div class="note">convert job cleared</div>{/if}
            {/if}
          </td>
          <td>
            {#if j.state === "queued" || j.state === "running"}<button class="link" onclick={() => post("/api/download/cancel", { id: j.id })}>Cancel</button>
            {:else if j.state === "failed" || j.state === "cancelled"}<button class="link" onclick={() => post("/api/download/retry", { id: j.id })}>Retry</button>{/if}
          </td>
        </tr>
      {:else}
        <tr><td colspan="5" class="empty">No downloads yet.</td></tr>
      {/each}
    </tbody>
  </table>
</section>

<History kind="download" id="dlHist" what="finished downloads, kept after Clear finished and restarts" jobs={jobs} />

<style>
  .then { flex: 0 1 auto; min-width: 0; flex-wrap: wrap; align-items: center; }
  .games-root { flex: 1 1 12em; min-width: 0; max-width: 32em; }
  .shrink { min-width: 0; }
  .then-note { flex: 1 1 16em; }
</style>
