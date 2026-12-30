<!-- The Downloads tab (dl-queue's queue): the add box (AddBox.svelte), lanes, the queue and its history. Mounted into
     #downloadApp in harbor/ui/download.html. Write a leading space as {" "}: Svelte drops it otherwise. -->
<script>
  import AddBox from "./AddBox.svelte";
  import { api, fmt } from "./core.js";
  import Debrid from "./Debrid.svelte";
  import History from "./History.svelte";
  import PageHead from "./PageHead.svelte";
  import { refresh } from "./poll.js";
  import { setBadge, showTab } from "./tabs.js";
  import { download as dl } from "./download.svelte.js";

  const STATES = ["queued", "running", "done", "skipped", "failed", "cancelled"];
  let laneErr = $state("");

  const st = $derived(dl.st);
  const jobs = $derived(st?.downloads ?? []);
  const lanes = $derived(st?.download_lanes ?? []);
  const paused = $derived(!!st?.downloads_paused);
  const convById = $derived(Object.fromEntries((st?.jobs ?? []).map(j => [j.id, j])));
  const count = $derived.by(() => {
    const c = {};
    for (const j of jobs) c[j.state] = (c[j.state] || 0) + 1;
    return c;
  });
  const got = $derived(jobs.filter(j => j.state === "done").reduce((s, j) => s + j.done, 0));

  $effect(() => setBadge("download", (count.queued || 0) + (count.running || 0)));
  const pct = j => Math.round(100 * j.done / j.total);
  const size = j => (j.state === "running" ? `${fmt(j.done)}${j.total ? " / " + fmt(j.total) : ""}` : j.done ? fmt(j.done) : "–");
  const laneTitle = l => `Lane: ${l.workers} at once${l.rate ? ", " + fmt(l.rate) + "/s" : ""}${l.hours ? ", hours " + l.hours : ""}`;

  async function post(path, body) { await api(path, body); refresh(); }
  function cancelAll() {
    if (confirm("Cancel every queued and running download?")) post("/api/download/cancel-all", {});
  }
  async function pauseLane(l) {
    try { await post("/api/download/lane-pause", { name: l.name, paused: !l.paused }); laneErr = ""; }
    catch (e) { laneErr = e.message; }
  }
</script>

<PageHead title="Downloads" note="Fetches files from links into a folder." />

<AddBox />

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
  <div class="msg err" hidden={!laneErr}>{laneErr}</div>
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
