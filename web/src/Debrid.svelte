<!-- The Download tab's Real-Debrid section (harbor/modules/debrid.py): magnet and file-host links fetched by your
     own account there. Magnets wait in this list until their files are ready, then become downloads. The folder,
     lane and "Then" are the form's above. Only there with the debrid.use permission (st.debrid). -->
<script>
  import { api, fmt, say } from "./core.js";
  import { download as dl, downloadAfter } from "./download.svelte.js";
  import { refresh } from "./poll.js";

  const { debrid } = $props(); // {site, key, items} from /api/state
  const WORDS = { new: "sending", preparing: "reading", choose: "choose files", picked: "starting", fetching: "fetching", failed: "failed" };
  let msg;
  let links = $state(""), secret = $state("");
  let open = $state.raw(null); // the item whose files are being chosen: {id, files}
  let picked = $state([]);

  const items = $derived(debrid.items);
  $effect(() => { if (open && !items.some(i => i.id === open.id && i.state === "choose")) open = null; });
  const total = $derived(open ? open.files.filter(f => picked.includes(f.id)).reduce((s, f) => s + f.bytes, 0) : 0);

  async function run(work) {
    try { await work(); refresh(); } catch (e) { say(msg, e.message, true); }
  }
  const saveKey = () => run(async () => {
    if (!secret.trim()) throw new Error("Paste your key first.");
    await api("/api/account/site-key-set", { label: "Real-Debrid", host: debrid.site, mode: "bearer", secret: secret.trim() });
    secret = "";
    say(msg, "Saved your key. You can change it under Account, Sites.");
  });
  const add = () => run(async () => {
    const list = links.split("\n").map(s => s.trim()).filter(Boolean), dest = dl.dest.trim();
    if (!list.length) throw new Error("Paste at least one link.");
    if (!dest) throw new Error("Choose a folder to save to, in the form above.");
    const r = await api("/api/debrid/add", { links: list, dest, lane: dl.lane, after: downloadAfter() });
    links = "";
    const said = [r.waiting && `${r.waiting} sent to Real-Debrid`, r.queued && `${r.queued} added to the queue`, r.duplicates && `${r.duplicates} already there`];
    say(msg, said.filter(Boolean).join(", ") + ".");
  });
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
  const post = (action, i) => run(async () => { await api("/api/debrid/" + action, { id: i.id }); say(msg, ""); });
  function remove(i) {
    if (confirm(`Take “${i.name}” off this list? It stays in your Real-Debrid account.`)) post("remove", i);
  }
</script>

<section class="panel" id="debrid">
  {#if debrid.key}
    <label for="debridLinks">Links for Real-Debrid (magnet or file-host links, one per line)</label>
    <textarea id="debridLinks" class="mono" placeholder="magnet:?xt=urn:btih:…" bind:value={links}></textarea>
    <div class="row">
      <span class="note grow">Your Real-Debrid account fetches them, then harbor downloads the files. The folder, lane and “Then” above apply.</span>
      <button class="primary" onclick={add}>Fetch</button>
    </div>
  {:else}
    <label for="debridKey">Your Real-Debrid key</label>
    <div class="field">
      <input type="password" id="debridKey" class="mono" autocomplete="off" spellcheck="false" bind:value={secret}>
      <button onclick={saveKey}>Save key</button>
    </div>
    <div class="note">The private API token from your Real-Debrid account page. It's stored encrypted, sent only to Real-Debrid and never shown again.</div>
  {/if}
  <div class="msg" bind:this={msg}></div>

  {#if items.length}
    <ul>
      {#each items as i (i.id)}
        <li>
          <span class="state s-{i.state === 'failed' ? 'failed' : i.state === 'choose' ? 'queued' : 'running'}">{WORDS[i.state]}</span>
          <span class="what"><span class="t">{i.name}</span><span class="note">{i.message || `→ ${i.dest_dir}`}</span></span>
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
              <button class="primary" disabled={!picked.length} onclick={pick}>Fetch chosen files</button>
            </div>
          {/if}
        </li>
      {/each}
    </ul>
  {/if}
</section>

<style>
  .grow { flex: 1 1 14em; }
  textarea { min-height: 4.5em; }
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
