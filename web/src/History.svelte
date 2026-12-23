<!-- A queue's History section: finished jobs from /api/history/, kept after Clear finished and restarts.
     It loads when opened, and again when one of the queue's jobs finishes while it's open. -->
<script>
  import { untrack } from "svelte";
  import { api, fmt, say } from "./core.js";
  import { can, shell } from "./shell.svelte.js";

  let { kind, id, what, jobs = [] } = $props(); // kind: "convert" or "download"; what: the subtitle
  const PAGE = 50;
  const conv = $derived(kind === "convert");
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
      items = more ? items.concat(r.items) : r.items;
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
  const size = j => (conv ? (j.bytes_out ? `${fmt(j.bytes_in)} → ${fmt(j.bytes_out)}` : fmt(j.bytes_in)) : fmt(j.bytes_in));
  const where = j => (conv ? j.source.slice(0, j.source.length - j.name.length) : j.source);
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
    <table>
      <thead><tr><th>{conv ? "Archive" : "File"}</th><th>Result</th><th>Size</th><th>Finished</th></tr></thead>
      <tbody>
        {#each items as j, i (i)}
          <tr>
            <td class="name">{j.name}<div class="dir">{where(j)}</div>{#if j.output && j.output !== j.source}<div class="dir">→ {j.output}</div>{/if}</td>
            <td><span class="state s-{j.state}">{j.state}</span><div class="note">{j.message ?? ""}</div></td>
            <td class="size">{size(j)}</td><td class="note">{when(j.finished_at)}</td>
          </tr>
        {:else}
          {#if loaded}<tr><td colspan="4" class="empty">Nothing here yet.</td></tr>{/if}
        {/each}
      </tbody>
    </table>
    <div class="msg" bind:this={msg}></div>
    <div class="more">{#if items.length < total}<button onclick={() => load(true)}>Show more ({total - items.length} left)</button>{/if}</div>
  </details>
</section>
