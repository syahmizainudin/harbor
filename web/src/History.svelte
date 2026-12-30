<!-- A queue's History section: finished jobs from /api/history/, kept after Clear finished and restarts.
     It loads when opened, and again when one of the queue's jobs finishes while it's open. -->
<script>
  import { untrack } from "svelte";
  import { api, say } from "./core.js";
  import { historyRow } from "./queuerows.js";
  import Row from "./Row.svelte";
  import { can, shell } from "./shell.svelte.js";

  let { kind, id, what, jobs = [] } = $props(); // kind: "convert" or "download"; what: the subtitle
  const PAGE = 50;
  let open = $state(false), items = $state.raw([]), total = $state(0), loaded = $state(false);
  let state = $state(""), all = $state(false);
  let msg;

  async function load(more = false) {
    if (!open) return;
    const q = new URLSearchParams({ kind, limit: PAGE, offset: more ? items.length : 0 });
    if (state) q.set("state", state);
    if (all) q.set("all", "1");
    try {
      const r = await api("/api/history/list?" + q);
      items = more ? items.concat(r.items.filter(j => !items.some(i => i.id === j.id))) /* a job that finished meanwhile moves the pages */ : r.items;
      total = r.total;
      loaded = true;
      say(msg, "");
    } catch (e) { say(msg, e.message, true); }
  }

  let seen = null;
  $effect(() => {
    const done = jobs.filter(j => !["queued", "running"].includes(j.state)).map(j => `${j.id}:${j.finished_at}`).join(",");
    untrack(() => {
      if (seen !== null && done !== seen) load();
      seen = done;
    });
  });

  const when = t => (t ? new Date(t * 1000).toLocaleString() : "–");
  let shown = $state.raw(new Set()); // the open rows
  function toggle(id) {
    const next = new Set(shown);
    if (!next.delete(id)) next.add(id);
    shown = next;
  }
</script>

<section class="panel">
  <details class="hist" {id} ontoggle={e => { open = e.currentTarget.open; load(); }}>
    <summary><strong>History</strong> <span class="note">{what}</span></summary>
    <div class="bar-head" style="margin-top:8px">
      <div class="stats">{#if loaded}<span class="chip">{total} job{total === 1 ? "" : "s"}</span>{/if}</div>
      <div class="actions">
        <select aria-label="Show" bind:value={state} onchange={() => load()}>
          <option value="">Everything</option><option value="done">Done</option><option value="failed">Failed</option>
          <option value="skipped">Skipped</option><option value="cancelled">Cancelled</option>
        </select>
        <label class="check seeall" hidden={shell.perms === null || !can("jobs.see_all")}><input type="checkbox" bind:checked={all} onchange={() => load()}> Everyone's</label>
        <button onclick={() => load()}>Refresh</button>
      </div>
    </div>
    <ul>
      {#each items as j (j.id)}
        <Row row={{ ...historyRow(j), stages: [when(j.finished_at)], now: -1 }} open={shown.has(j.id)} ontoggle={() => toggle(j.id)} />
      {:else}
        {#if loaded}<li class="empty">Nothing here yet.</li>{/if}
      {/each}
    </ul>
    <div class="msg" bind:this={msg}></div>
    <div class="more">{#if items.length < total}<button onclick={() => load(true)}>Show more ({total - items.length} left)</button>{/if}</div>
  </details>
</section>

<style>
  ul { list-style: none; margin: 0; padding: 0; container-type: inline-size; }
</style>
