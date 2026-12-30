<!-- A queue's list: the filters with their counts, and a Row for everything in it. Which rows are open is kept
     here by key, so it survives polls and filters. The host gives the rows (queuerows.js) and what stands above. -->
<script>
  import { api } from "./core.js";
  import Files from "./Files.svelte";
  import { counts, FILTERS, shown } from "./queuerows.js";
  import { refresh } from "./poll.js";
  import Row from "./Row.svelte";
  import { openAt, showTab } from "./tabs.js";

  const { rows, empty, children } = $props(); // empty: what an empty queue says
  let filter = $state("all"), open = $state.raw(new Set()), err = $state("");
  let stay = $state.raw(new Set()); // rows opened under this filter: they stay in it when their state changes
  const n = $derived(counts(rows));
  const list = $derived(shown(rows, filter, stay));

  function toggle(key, on = !open.has(key)) {
    const next = new Set(open);
    if (on) next.add(key); else next.delete(key);
    open = next;
    stay = new Set([...next].filter(k => stay.has(k) || k === key));
  }
  function choose(key) {
    filter = key;
    stay = new Set(shown(rows, key, new Set()).map(r => r.key).filter(k => open.has(k)));
  }
  async function act(row, a) {
    if (a.do === "open") return toggle(row.key);
    if (a.do === "play") return openAt(a.tab, a.hash);
    if (a.tab) return showTab(a.tab);
    if (a.ask && !confirm(a.ask)) return;
    try { await api(a.path, a.body); err = ""; refresh(); } catch (e) { err = `${row.name}: ${e.message}`; }
  }
</script>

<section class="panel queue">
  {@render children?.()}
  <div class="filters" role="group" aria-label="Show">
    {#each FILTERS as [key, label] (key)}
      <button aria-pressed={filter === key} class:need={key === "need" && n.need > 0} onclick={() => choose(key)}>{label} <b>{n[key]}</b></button>
    {/each}
  </div>
  {#if err}<div class="msg err" role="alert">{err}</div>{/if}
  <ul>
    {#each list as r (r.key)}
      <Row row={r} open={open.has(r.key)} ontoggle={() => toggle(r.key)} onact={act}>
        {#if r.files}<Files item={r.files} done={() => toggle(r.key, false)} />{/if}
      </Row>
    {:else}
      <li class="empty">{filter === "all" ? empty : FILTERS.find(([k]) => k === filter)[2]}</li>
    {/each}
  </ul>
</section>

<style>
  .filters { display: flex; flex-wrap: wrap; gap: 4px; }
  .filters button { padding: 4px 11px; border-color: transparent; border-radius: 999px; background: none; color: var(--muted); font-size: 13px; }
  .filters button:hover { background: var(--hover); filter: none; }
  .filters button[aria-pressed="true"] { background: var(--chip); color: var(--text); font-weight: 600; }
  .filters .need b { color: var(--bad); }
  .msg { margin: 6px 0 0; }
  ul { list-style: none; margin: 8px 0 0; padding: 0; }
</style>
