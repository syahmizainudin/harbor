<!-- The Convert tab (cbz-webp's queue): the form, the queue and its history. Mounted into #convertApp in
     harbor/ui/convert.html. The Downloads tab's "Then: Convert" note follows quality, method and
     deleteOriginal by itself. -->
<script>
  import { convert as cv } from "./convert.svelte.js";
  import { api, base, fmt, say } from "./core.js";
  import { picker } from "./dialogs.js";
  import History from "./History.svelte";
  import PageHead from "./PageHead.svelte";
  import { refresh } from "./poll.js";
  import { savePref } from "./prefs.js";
  import { setBadge } from "./tabs.js";

  const STATES = ["queued", "running", "done", "skipped", "failed", "cancelled"];
  let msg; // #msg is also the page's message line: the hand-written script writes to it with say()
  let overwrite = $state(false);

  const st = $derived(cv.st);
  const jobs = $derived(st?.jobs ?? []);
  const paused = $derived(!!st?.paused);
  const count = $derived.by(() => {
    const c = {};
    for (const j of jobs) c[j.state] = (c[j.state] || 0) + 1;
    return c;
  });
  const saved = $derived.by(() => {
    let bin = 0, bout = 0;
    for (const j of jobs) if (j.state === "done") { bin += j.bytes_in; bout += j.bytes_out; }
    return { bin, bout };
  });

  $effect(() => setBadge("convert", (count.queued || 0) + (count.running || 0)));

  const lines = () => cv.paths.split("\n").map(s => s.trim()).filter(Boolean);
  const pct = j => (j.total ? Math.round(100 * j.done / j.total) : 0);
  const size = j => (j.bytes_out ? `${fmt(j.bytes_in)} → ${fmt(j.bytes_out)}` : j.bytes_in ? fmt(j.bytes_in) : "–");

  function setQuality(e) {
    cv.quality = e.target.value === "" ? null : +e.target.value;
    if (cv.quality >= 1 && cv.quality <= 100) savePref({ quality: cv.quality });
  }
  function setMethod(e) {
    cv.method = +e.target.value;
    savePref({ method: cv.method });
  }
  function setDelete(e) {
    cv.deleteOriginal = e.target.checked;
    savePref({ delete_original: cv.deleteOriginal });
  }

  async function add() {
    const paths = lines(), quality = cv.quality;
    if (!paths.length) return say(msg, "Enter at least one folder.", true);
    if (!(quality >= 1 && quality <= 100)) return say(msg, "Quality must be 1–100.", true);
    try {
      const r = await api("/api/add", { paths, quality, delete_original: cv.deleteOriginal, overwrite, method: cv.method });
      say(msg, `Queued ${r.added} archive(s)` + (r.duplicates ? `, ${r.duplicates} already in queue` : "") + ".");
      refresh();
    } catch (e) { say(msg, e.message, true); }
  }
  async function post(path, body) { await api(path, body); refresh(); }
  function cancelAll() {
    if (confirm("Cancel every queued and running conversion?")) post("/api/cancel-all", {});
  }
</script>

<PageHead title="Convert" note="Makes .zip and .cbz archives smaller, as WebP .cbz files." />

<section class="panel">
  <div class="label-row">
    <label for="paths">Folders or archive files (one per line)</label>
    <button class="small" type="button" onclick={() => picker.open("convert", lines().at(-1))}>Open folder…</button>
  </div>
  <textarea id="paths" placeholder={"/mnt/d/Comics\nC:\\Comics\\Series A"} bind:value={cv.paths}></textarea>
  <div class="row">
    <div class="q">
      <label for="qr" style="margin:0">WebP quality</label>
      <input type="range" id="qr" min="1" max="100" value={cv.quality ?? 50} oninput={setQuality}>
      <input type="number" id="qn" min="1" max="100" value={cv.quality} oninput={setQuality}><span class="note">%</span>
    </div>
    <label class="check" for="method">Encoder effort
      <select id="method" title="Lower is faster; higher gives smaller files" value={cv.method} onchange={setMethod}>
        {#each [0, 1, 2, 3, 4, 5, 6] as n}
          <option value={n}>{n}{n === 0 ? " · fastest" : n === 4 ? " · default" : n === 6 ? " · smallest" : ""}</option>
        {/each}
      </select>
    </label>
    <label class="check"><input type="checkbox" id="del" checked={cv.deleteOriginal} disabled={!cv.canDelete} onchange={setDelete}> Delete original .zip after the .cbz is verified</label>
    <label class="check"><input type="checkbox" id="ovw" bind:checked={overwrite}> Overwrite an existing .cbz</label>
    <button class="primary" onclick={add}>Add to queue</button>
  </div>
  <div class="msg" id="msg" bind:this={msg}></div>
</section>

<section class="panel">
  <div class="bar-head">
    <div class="stats">
      {#if st}
        {#each STATES.filter(k => count[k]) as k (k)}<span class="chip">{k} <b>{count[k]}</b></span>{/each}
        {#if saved.bin}<span class="chip">saved <b>{fmt(saved.bin - saved.bout)}</b> ({Math.round(100 * (1 - saved.bout / saved.bin))}%)</span>{/if}
        {#if st.history_saved?.all > 0}
          <span class="chip" title="From the conversion history: {st.history_saved.conversions} conversion(s)">saved in total <b>{fmt(st.history_saved.all)}</b>{#if st.history_saved.last_30_days > 0}{" · last 30 days "}<b>{fmt(st.history_saved.last_30_days)}</b>{/if}</span>
        {/if}
        {#if st.harbor?.watching}
          <span class="chip" title="Archives that appear in harbor's watch folders (HARBOR_WATCH_DIRS) are converted on their own">watching <b>{st.harbor.watching}</b> folder{st.harbor.watching === 1 ? "" : "s"}</span>
        {/if}
        <span class="chip">{st.workers} archive worker(s) · {st.image_threads} image threads{#if paused}{" · "}<b>paused</b>{/if}</span>
      {/if}
    </div>
    <div class="actions" hidden={!cv.seeAll}>
      <button onclick={() => post("/api/pause", { paused: !paused })}>{paused ? "Resume" : "Pause"}</button>
      <button onclick={cancelAll}>Cancel all</button>
      <button onclick={() => post("/api/clear", {})}>Clear finished</button>
    </div>
  </div>
  <table>
    <thead><tr><th>Archive</th><th>State</th><th>Quality</th><th>Size</th><th>Details</th><th></th></tr></thead>
    <tbody>
      {#each jobs as j (j.id)}
        <tr>
          <td class="name">{j.name}<div class="dir">{j.path.slice(0, j.path.length - j.name.length)}</div></td>
          <td>
            <span class="state s-{j.state}">{j.state}</span>
            {#if j.state === "running"}<div class="prog"><i style:width="{pct(j)}%"></i></div><span class="note">{j.done}/{j.total}</span>{/if}
          </td>
          <td>{j.quality}%<span class="note" title="encoder effort">{` · e${j.method ?? 4}`}</span>{#if !j.delete_original}{" "}<span class="note">keep</span>{/if}</td>
          <td class="size">{size(j)}</td>
          <td>
            {j.message ?? ""}
            {#if j.deleted}<div class="note">deleted {base(j.deleted)}</div>{/if}
            {#if j.kept?.length}<div class="note" title={j.kept.join("\n")}>kept as-is: {j.kept.slice(0, 3).join(", ")}{j.kept.length > 3 ? "…" : ""}</div>{/if}
          </td>
          <td>
            {#if j.state === "queued" || j.state === "running"}<button class="link" onclick={() => post("/api/cancel", { id: j.id })}>Cancel</button>
            {:else if j.state === "failed" || j.state === "cancelled"}<button class="link" onclick={() => post("/api/retry", { id: j.id })}>Retry</button>{/if}
          </td>
        </tr>
      {:else}
        <tr><td colspan="6" class="empty">Queue is empty.</td></tr>
      {/each}
    </tbody>
  </table>
</section>

<History kind="convert" id="cvHist" what="finished conversions, kept after Clear finished and restarts" jobs={jobs} />

<style>
  .q { display: flex; align-items: center; gap: 10px; max-width: 100%; }
  .q input[type="range"] { width: 180px; min-width: 0; }
  .q input[type="number"] { width: 64px; padding: 4px 6px; }
</style>
