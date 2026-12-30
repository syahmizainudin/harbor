<!-- The Convert tab (cbz-webp's queue): the form, the queue and its history. Mounted into #convertApp in
     harbor/ui/convert.html. The Downloads tab's "Then: Convert" note follows quality, method and
     deleteOriginal by itself. -->
<script>
  import { convert as cv } from "./convert.svelte.js";
  import { api, fmt, say } from "./core.js";
  import { picker } from "./dialogs.js";
  import History from "./History.svelte";
  import Menu from "./Menu.svelte";
  import PageHead from "./PageHead.svelte";
  import { refresh } from "./poll.js";
  import { savePref } from "./prefs.js";
  import Queue from "./Queue.svelte";
  import { convertRows } from "./queuerows.js";
  import { setBadge } from "./tabs.js";

  let msg; // #msg is also the page's message line: the hand-written script writes to it with say()
  let overwrite = $state(false), err = $state("");

  const st = $derived(cv.st);
  const jobs = $derived(st?.jobs ?? []);
  const paused = $derived(!!st?.paused);
  const rows = $derived(convertRows(st));
  const saved = $derived.by(() => {
    let bin = 0, bout = 0;
    for (const j of jobs) if (j.state === "done") { bin += j.bytes_in; bout += j.bytes_out; }
    return { bin, bout };
  });

  $effect(() => setBadge("convert", jobs.filter(j => j.state === "queued" || j.state === "running").length));

  const lines = () => cv.paths.split("\n").map(s => s.trim()).filter(Boolean);
  // Under the title: how many at once, the watch folders, and what conversions have saved (from the history).
  const facts = $derived.by(() => {
    if (!st) return "";
    const h = st.history_saved, w = st.harbor?.watching;
    return [
      `${st.workers} archive${st.workers === 1 ? "" : "s"} at a time, ${st.image_threads} image threads.`,
      w && `Watching ${w} folder${w === 1 ? "" : "s"}: archives that appear there are converted on their own.`,
      h?.all > 0 && `${h.conversions} conversion${h.conversions === 1 ? "" : "s"} saved ${fmt(h.all)} in total${h.last_30_days > 0 ? `, ${fmt(h.last_30_days)} in the last 30 days` : ""}.`,
    ].filter(Boolean).join(" ");
  });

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
  async function post(path, body) {
    try { await api(path, body); err = ""; refresh(); } catch (e) { err = e.message; }
  }
  function cancelAll() {
    if (confirm("Cancel every queued and running conversion?")) post("/api/cancel-all", {});
  }
</script>

<PageHead title="Convert" note="Makes .zip and .cbz archives smaller, as WebP .cbz files." {facts} />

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

<Queue tab="convert" {rows} empty="Queue is empty.">
  <div class="bar-head">
    <div class="stats">
      {#if paused}<span class="chip"><b>paused</b></span>{/if}
      {#if saved.bin}<span class="chip">this queue saved <b>{fmt(saved.bin - saved.bout)}</b> ({Math.round(100 * (1 - saved.bout / saved.bin))}%)</span>{/if}
    </div>
    <div class="actions" hidden={!cv.seeAll}>
      <button onclick={() => post("/api/pause", { paused: !paused })}>{paused ? "Resume" : "Pause"}</button>
      <Menu items={[["Clear finished", () => post("/api/clear", {})], ["Cancel all…", cancelAll]]} />
    </div>
  </div>
  {#if err}<div class="msg err" role="alert">{err}</div>{/if}
</Queue>

<History kind="convert" id="cvHist" what="finished conversions, kept after Clear finished and restarts" jobs={jobs} />

<style>
  .q { display: flex; align-items: center; gap: 10px; max-width: 100%; }
  .q input[type="range"] { width: 180px; min-width: 0; }
  .q input[type="number"] { width: 64px; padding: 4px 6px; }
</style>
