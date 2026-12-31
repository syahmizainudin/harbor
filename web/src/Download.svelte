<!-- The Downloads tab (dl-queue's queue): the add box (AddBox.svelte), lanes, the queue and its history. What
     Real-Debrid is fetching for you is in the same list (queuerows.js). Mounted into #downloadApp in
     harbor/ui/download.html. Write a leading space as {" "}: Svelte drops it otherwise. -->
<script>
  import AddBox from "./AddBox.svelte";
  import { api, fmt } from "./core.js";
  import { download as dl } from "./download.svelte.js";
  import History from "./History.svelte";
  import Menu from "./Menu.svelte";
  import PageHead from "./PageHead.svelte";
  import { refresh } from "./poll.js";
  import Queue from "./Queue.svelte";
  import { downloadRows } from "./queuerows.js";
  import { mayOpen, setBadge } from "./tabs.js";

  let err = $state("");

  const st = $derived(dl.st);
  const jobs = $derived(st?.downloads ?? []);
  const lanes = $derived(st?.download_lanes ?? []);
  const low = $derived(st?.download_low_space);
  const paused = $derived(!!st?.downloads_paused);
  const rows = $derived(downloadRows(st, mayOpen("convert")));
  const got = $derived(jobs.filter(j => j.state === "done").reduce((s, j) => s + j.done, 0));

  $effect(() => setBadge("download", jobs.filter(j => j.state === "queued" || j.state === "running").length));
  const laneTitle = l => `Lane: ${l.workers} at once${l.rate ? ", " + fmt(l.rate) + "/s" : ""}${l.hours ? ", hours " + l.hours : ""}`;

  async function post(path, body) {
    try { await api(path, body); err = ""; refresh(); } catch (e) { err = e.message; }
  }
  function cancelAll() {
    if (confirm("Cancel every queued and running download?")) post("/api/download/cancel-all", {});
  }
</script>

<PageHead title="Downloads" note="Fetches files from links into a folder." />

<AddBox />

<Queue tab="download" {rows} empty="No downloads yet.">
  <div class="bar-head">
    <div class="stats">
      {#if st}
        <span class="chip">{st.download_workers} at a time{#if paused}{" · "}<b>paused</b>{/if}</span>
        {#if st.download_rate}<span class="chip">limit <b>{fmt(st.download_rate)}/s</b></span>{/if}
        {#if st.download_hours}
          <span class="chip" title="New downloads start only in these hours">{#if st.download_waiting}<b>waiting until {st.download_hours.split("-")[0]}</b>{:else}hours {st.download_hours}{/if}</span>
        {/if}
        {#if low}<span class="chip" title="Downloads wait while a drive has less free than this">{#if low.held}<b>{low.held} waiting for space</b>{" · "}{/if}keeps {fmt(low.limit)} free</span>{/if}
        {#if st.download_fair}<span class="chip" title="The next download comes from the site with the fewest running">taking turns between sites</span>{/if}
        {#each lanes as l (l.name)}
          <span class="chip" title={laneTitle(l)}>{l.name} <b>{l.running}/{l.workers}</b>{#if l.queued}{` +${l.queued}`}{/if}{#if l.paused}{" · "}<b>paused</b>{:else if l.waiting}{" · waiting"}{/if}{#if dl.lanePause}<button class="link" onclick={() => post("/api/download/lane-pause", { name: l.name, paused: !l.paused })}>{l.paused ? "Resume" : "Pause"}</button>{/if}</span>
        {/each}
        {#if got}<span class="chip">downloaded <b>{fmt(got)}</b></span>{/if}
      {/if}
    </div>
    <div class="actions" hidden={!dl.seeAll}>
      <button onclick={() => post("/api/download/pause", { paused: !paused })}>{paused ? "Resume" : "Pause"}</button>
      <Menu items={[["Clear finished", () => post("/api/download/clear", {})], ["Cancel all…", cancelAll]]} />
    </div>
  </div>
  {#if err}<div class="msg err" role="alert">{err}</div>{/if}
</Queue>

<History kind="download" id="dlHist" what="finished downloads, kept after Clear finished and restarts" jobs={jobs} />
