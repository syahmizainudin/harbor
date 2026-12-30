<!-- The Admin page's Settings: harbor's server settings, with one Save changes for everything you changed.
     What you typed or ticked is kept here as drafts until it is saved, so polls don't touch it. What a row
     shows and what is sent is settingrows.js. -->
<script>
  import { admin as adm } from "./admin.svelte.js";
  import { api } from "./core.js";
  import { refresh } from "./poll.js";
  import { left, outcome, saveAll, settingRows } from "./settingrows.js";

  let drafts = $state.raw({}), refused = $state.raw({}), busy = $state(false), text = $state(""), form;
  const rows = $derived(settingRows(adm.st?.admin_settings, drafts));
  const changed = $derived(rows.filter(r => r.changed).length);
  $effect(() => { adm.unsaved = changed; });

  // Another person signing in on this page doesn't get the last one's unsaved changes.
  let who = null;
  $effect(() => {
    const name = adm.st?.account?.name;
    if (!name || name === who) return;
    if (who) discard();
    who = name;
  });

  function edit(name, value) {
    drafts = { ...drafts, [name]: value };
    const { [name]: _, ...rest } = refused;
    refused = rest;
    text = "";
  }
  function discard() { drafts = {}; refused = {}; text = ""; }

  async function save(e) {
    e.preventDefault();
    if (busy || !changed) return;
    busy = true;
    refused = {};
    text = "";
    const got = await saveAll(rows, (name, value) => api("/api/admin/setting-set", { name, value }));
    await refresh(); // the saved values are in the state before their drafts go
    drafts = left(drafts, got.sent);
    refused = got.refused;
    text = outcome(got);
    busy = false;
    const bad = Object.keys(got.refused)[0];
    if (bad) requestAnimationFrame(() => form.querySelector(`#set-${bad}`)?.focus());
  }
</script>

<form autocomplete="off" onsubmit={save} bind:this={form}>
  {#each rows as r (r.name)}
    {#if r.head !== null}<h3>{r.head}</h3>{/if}
    <div class="set-row">
      <div><label for="set-{r.name}">{r.label}</label><span class="env mono">{r.env}</span></div>
      <div class="value">
        {#if r.isBool}
          <input type="checkbox" id="set-{r.name}" checked={r.checked} disabled={!!r.locked} aria-describedby="note-{r.name}" onchange={e => edit(r.name, String(e.target.checked))}>
        {:else}
          <input type="text" id="set-{r.name}" value={r.field} placeholder={r.default ? "default: " + r.default : "empty"} disabled={!!r.locked}
            aria-invalid={refused[r.name] ? "true" : undefined} aria-describedby="note-{r.name}" oninput={e => edit(r.name, e.target.value)}>
        {/if}
        {#if !r.locked && r.saved !== null && r.field !== ""}<button type="button" class="link" aria-label="Default: {r.label}" onclick={() => edit(r.name, "")}>Default</button>{/if}
      </div>
      <div class="set-note" id="note-{r.name}">
        {#if refused[r.name]}<span class="bad" role="alert">Not saved: {refused[r.name]}</span>
        {:else}{#if r.changed}<b class="new">Not saved yet.</b>{" "}{/if}{r.note.text}{#if r.note.restart}{" "}<b>{r.note.restart}</b>{/if}{/if}
      </div>
    </div>
  {/each}
  <div class="save" class:stay={changed > 0 || text}>
    <button class="primary" disabled={!changed || busy}>Save changes</button>
    {#if changed}<button type="button" disabled={busy} onclick={discard}>Discard</button>{/if}
    <span class="said" class:bad={Object.keys(refused).length > 0} role="status">{text || (changed ? `${changed} change${changed === 1 ? "" : "s"} not saved` : "")}</span>
  </div>
</form>

<style>
  h3 { margin: 22px 0 6px; font-size: 14px; }
  .set-row { display: grid; grid-template-columns: minmax(200px, 1fr) minmax(200px, 340px); gap: 2px 16px; align-items: center;
             padding: 10px 0; border-top: 1px solid var(--line); }
  .set-row label { margin: 0; }
  .env { display: block; color: var(--muted); font-size: 12px; overflow-wrap: anywhere; }
  .value { display: flex; align-items: center; gap: 10px; min-height: 34px; }
  .value input[type="text"] { flex: 1; min-width: 0; }
  .value input[type="checkbox"] { width: 18px; height: 18px; margin: 0; }
  .value input[aria-invalid] { border-color: var(--bad); }
  .set-note { grid-column: 1 / -1; min-width: 0; font-size: 12px; color: var(--muted); overflow-wrap: anywhere; }
  .set-note b { color: var(--warn); font-weight: 600; }
  .set-note .new { color: var(--text); }
  .bad { color: var(--bad); }
  .save { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; margin: 0 -16px -16px; padding: 12px 16px; background: var(--panel);
          border-top: 1px solid var(--line); border-radius: 0 0 10px 10px; }
  .stay { position: sticky; bottom: 0; }
  .said { flex: 1 1 160px; color: var(--muted); font-size: 13px; }
  .said.bad { color: var(--bad); }
  button:disabled { opacity: .55; cursor: default; }
  @container admin (max-width: 560px) { .set-row { grid-template-columns: minmax(0, 1fr); } }
</style>
