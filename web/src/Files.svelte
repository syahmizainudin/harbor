<!-- Choosing which of a magnet's files Real-Debrid should fetch, inside its open row. The list is asked for
     once, when the row opens; what is ticked stays through polls, filters and closing the row. -->
<script module>
  const ticked = new Map(); // by the magnet's id
</script>

<script>
  import { untrack } from "svelte";
  import { api, fmt } from "./core.js";
  import { refresh } from "./poll.js";

  const { item, done } = $props(); // {id, watch}
  let files = $state.raw(null), picked = $state(untrack(() => ticked.get(item.id) ?? [])), busy = $state(false), err = $state("");
  const total = $derived((files ?? []).filter(f => picked.includes(f.id)).reduce((s, f) => s + f.bytes, 0));

  $effect(() => { load(item.id); });
  $effect(() => { ticked.set(item.id, [...picked]); });
  let asked = null;
  async function load(id) {
    if (asked === id) return;
    asked = id;
    try { files = (await api(`/api/debrid/files?id=${id}`)).files; } catch (e) { err = e.message; }
  }
  async function pick() {
    busy = true;
    try { await api("/api/debrid/pick", { id: item.id, files: [...picked] }); done(); refresh(); }
    catch (e) { err = e.message; }
    busy = false;
  }
</script>

{#if err}<div class="msg err" role="alert">{err}</div>{/if}
{#if files}
  <div class="files">
    {#each files as f (f.id)}
      <label class="check"><input type="checkbox" value={f.id} bind:group={picked}> <span class="path">{f.path}</span> <span class="note">{fmt(f.bytes)}</span></label>
    {/each}
  </div>
  <div class="row">
    <button class="primary" disabled={!picked.length || busy} onclick={pick}>{item.watch ? "Watch" : "Fetch"} chosen files</button>
    <button class="link" onclick={() => (picked = picked.length === files.length ? [] : files.map(f => f.id))}>{picked.length === files.length ? "Choose none" : "Choose all"}</button>
    <span class="note">{picked.length} chosen{#if total}{`, ${fmt(total)}`}{/if}</span>
  </div>
{/if}

<style>
  .msg { margin: 0 0 6px; }
  .files { max-height: 18em; overflow: auto; }
  .files .check { gap: 8px; align-items: baseline; padding: 4px 0; }
  .path { flex: 1; min-width: 0; overflow-wrap: anywhere; }
  .row { gap: 8px 14px; margin: 8px 0 12px; }
</style>
