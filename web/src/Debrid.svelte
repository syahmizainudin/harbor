<!-- The Downloads tab's Real-Debrid list (harbor/modules/debrid.py): what your own account there is fetching.
     Magnets wait here until their files are ready, then become downloads. They are added in AddBox.svelte. Only
     there with the debrid.use permission (st.debrid), and hidden while empty.
     Watch (with HARBOR_VIDEO_REMOTE) plays a file in the Video tab while it arrives; it's kept in a cache, not a folder. -->
<script>
  import { api, fmt, say } from "./core.js";
  import { refresh } from "./poll.js";
  import { openAt } from "./tabs.js";

  const { debrid } = $props(); // {site, key, items, watch, videos} from /api/state
  const WORDS = { new: "sending", preparing: "reading", choose: "choose files", picked: "starting", fetching: "fetching", failed: "failed" };
  let msg;
  let open = $state.raw(null); // the item whose files are being chosen: {id, files}
  let picked = $state([]);

  const items = $derived(debrid.items);
  $effect(() => { if (open && !items.some(i => i.id === open.id && i.state === "choose")) open = null; });
  const total = $derived(open ? open.files.filter(f => picked.includes(f.id)).reduce((s, f) => s + f.bytes, 0) : 0);

  async function run(work) {
    try { await work(); refresh(); } catch (e) { say(msg, e.message, true); }
  }
  const how = v => v.message || (v.size ? `${fmt(v.size)}, ${v.arrived === v.size ? "all of it here" : `${Math.floor(v.arrived / v.size * 100)}% here`}` : "finding the file");
  const choose = i => run(async () => {
    if (open?.id === i.id) { open = null; return; }
    const r = await api(`/api/debrid/files?id=${i.id}`);
    picked = [];
    open = { id: i.id, files: r.files };
  });
  const pick = () => run(async () => {
    await api("/api/debrid/pick", { id: open.id, files: [...picked] });
    open = null;
    say(msg, "");
  });
  function forget(v) {
    if (v.state === "failed" || confirm(`Remove “${v.name || "this video"}”? What has arrived is deleted; it stays in your Real-Debrid account.`)) post("unwatch", v);
  }
  const post = (action, i) => run(async () => { await api("/api/debrid/" + action, { id: i.id }); say(msg, ""); });
  function remove(i) {
    if (confirm(`Take “${i.name}” off this list? It stays in your Real-Debrid account.`)) post("remove", i);
  }
</script>

<section class="panel" id="debrid" hidden={!items.length && !debrid.videos.length}>
  <strong>Real-Debrid</strong> <span class="note">fetched by your account there; each file joins the queue below when it is ready</span>
  {#if debrid.videos.length}
    <ul id="debridVideos">
      {#each debrid.videos as v (v.id)}
        <li>
          <span class="state s-{v.state === 'failed' ? 'failed' : v.state === 'playable' ? 'done' : 'running'}">{v.state === "playable" ? "ready" : v.state}</span>
          <span class="what"><span class="t">{v.name || "Video"}</span><span class="note">{how(v)}</span></span>
          {#if v.state === "playable"}<button class="primary small" onclick={() => openAt("video", `#/play/${v.id}`)}>Play</button>{/if}
          <button class="link" onclick={() => forget(v)}>Remove</button>
        </li>
      {/each}
    </ul>
  {/if}
  {#if items.length}
    <ul>
      {#each items as i (i.id)}
        <li>
          <span class="state s-{i.state === 'failed' ? 'failed' : i.state === 'choose' ? 'queued' : 'running'}">{WORDS[i.state]}</span>
          <span class="what"><span class="t">{i.name}</span><span class="note">{i.message || (i.watch ? "to watch" : `→ ${i.dest_dir}`)}</span></span>
          {#if i.state === "fetching"}<span class="prog"><i style:width="{i.progress}%"></i></span><span class="note">{i.progress}%</span>{/if}
          {#if i.state === "choose"}<button class="link" aria-expanded={open?.id === i.id} onclick={() => choose(i)}>Choose from {i.files} files</button>{/if}
          {#if i.state === "failed"}<button class="link" onclick={() => post("retry", i)}>Retry</button>{/if}
          <button class="link" onclick={() => remove(i)}>Remove</button>
          {#if open?.id === i.id}
            <div class="files">
              {#each open.files as f (f.id)}
                <label class="check"><input type="checkbox" value={f.id} bind:group={picked}> <span class="path mono">{f.path}</span> <span class="note">{fmt(f.bytes)}</span></label>
              {/each}
            </div>
            <div class="row foot">
              <button class="small" onclick={() => (picked = picked.length === open.files.length ? [] : open.files.map(f => f.id))}>{picked.length === open.files.length ? "Choose none" : "Choose all"}</button>
              <span class="note grow">{picked.length} chosen{#if total}{`, ${fmt(total)}`}{/if}</span>
              <button class="primary" disabled={!picked.length} onclick={pick}>{i.watch ? "Watch" : "Fetch"} chosen files</button>
            </div>
          {/if}
        </li>
      {/each}
    </ul>
  {/if}
  <div class="msg" bind:this={msg}></div>
</section>

<style>
  .grow { flex: 1 1 14em; }
  ul { list-style: none; margin: 10px 0 0; padding: 0; }
  li { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; padding: 10px 0; border-top: 1px solid var(--line); }
  .what { flex: 1 1 12em; min-width: 0; }
  .what > * { display: block; overflow-wrap: anywhere; }
  .prog { width: 120px; }
  .files { flex: 1 1 100%; max-height: 18em; overflow: auto; }
  .files .check { display: flex; gap: 8px; align-items: baseline; padding: 3px 0; }
  .path { flex: 1; min-width: 0; overflow-wrap: anywhere; }
  .foot { flex: 1 1 100%; margin: 0; }
</style>
