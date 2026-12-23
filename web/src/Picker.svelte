<!-- The folder picker: a folder to convert, or where to save downloads. Browses /api/dirs. -->
<script>
  import { convert as cv } from "./convert.svelte.js";
  import { api, store } from "./core.js";
  import { picker } from "./dialogs.js";
  import { download as dl } from "./download.svelte.js";
  import { savePref } from "./prefs.js";

  let dlg, target = $state(null), cur = $state.raw(null), path = $state(""), error = $state("");

  async function load(p) {
    try {
      cur = await api("/api/dirs?path=" + encodeURIComponent(p || ""));
      path = cur.path;
      error = "";
    } catch (e) { error = e.message; }
  }
  picker.open = (t, start) => {
    target = t;
    dlg.showModal();
    load(start || store.get("lastDir", ""));
  };
  function use() {
    if (!cur) return;
    const p = cur.path;
    store.set("lastDir", p);
    if (target === "convert") {
      const lines = cv.paths.split("\n").map(s => s.trim()).filter(Boolean);
      if (!lines.includes(p)) lines.push(p);
      cv.paths = lines.join("\n");
    } else {
      dl.dest = p;
      if (!dl.preset) store.set("dest", p);
      savePref({ download_dir: p });
    }
    dlg.close();
  }
</script>

<dialog id="picker" aria-labelledby="pickerTitle" bind:this={dlg}>
  <form method="dialog" class="dlg-head" onsubmit={e => { e.preventDefault(); load(path); }}>
    <strong id="pickerTitle" style="width:100%">{target === "convert" ? "Choose a folder to convert" : "Choose where to save downloads"}</strong>
    <button type="button" class="small" title="Parent folder" disabled={!cur?.parent} onclick={() => cur?.parent && load(cur.parent)}>↑ Up</button>
    <input type="text" id="pickerPath" class="mono" style="flex:1;min-width:0" aria-label="Folder path" bind:value={path}>
    <button type="submit" class="small" value="go">Go</button>
  </form>
  <div class="dlg-body">
    <div class="shortcuts">
      {#each cur?.shortcuts ?? [] as s (s.path)}<button type="button" class="small" onclick={() => load(s.path)}>{s.label}</button>{/each}
    </div>
    <ul class="dirlist">
      {#each cur?.dirs ?? [] as d (d)}
        <li><button type="button" onclick={() => load(cur.path.replace(/\/$/, "") + "/" + d)}>📁 {d}</button></li>
      {:else}
        {#if cur}<li class="empty">No subfolders.</li>{/if}
      {/each}
    </ul>
    <div class="msg" class:err={error}>{error}</div>
  </div>
  <div class="dlg-foot">
    <span class="note">{#if cur}{cur.files ? `${cur.files} .zip/.cbz file(s) in this folder` : "No .zip/.cbz files directly in this folder"}{/if}</span>
    <div class="actions">
      <button type="button" onclick={() => dlg.close()}>Cancel</button>
      <button type="button" class="primary" id="pickerUse" onclick={use}>Use this folder</button>
    </div>
  </div>
</dialog>
