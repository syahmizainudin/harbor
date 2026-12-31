<!-- Admin's Status: what `harbor doctor` checks, the drives, the backups and the versions of the running
     harbor. Asked for when the section opens and with Check again, never on a poll. It changes nothing.
     What each part says is statusrows.js. -->
<script>
  import { untrack } from "svelte";
  import { admin as adm } from "./admin.svelte.js";
  import { api } from "./core.js";
  import { backupText, checkRows, driveRows, versionRows } from "./statusrows.js";

  let { shown } = $props(); // the section is the open one
  let got = $state.raw(null), busy = $state(false), err = $state("");
  const checks = $derived(got && checkRows(got.checks));
  const WORD = { fail: "problem", warn: "warning", ok: "ok" }, STATE = { fail: "failed", warn: "skipped", ok: "done" };

  let turn = 0;
  async function load() {
    if (busy) return;
    const mine = ++turn;
    let now = got, bad = "";
    busy = true;
    try { now = await api("/api/admin/status"); }
    catch (e) { bad = "The checks couldn't be made: " + e.message; }
    if (mine !== turn) return; // it was asked for someone else
    got = now;
    err = bad;
    busy = false;
  }
  // When the section is chosen, each time the Admin tab opens on it, and when another person signs in on this
  // page, who must not see what the last one could.
  const name = $derived(adm.st?.account?.name);
  let who = null;
  $effect(() => {
    adm.wakes;
    const now = name, open = shown;
    untrack(() => {
      if (now && now !== who) {
        if (who) { turn++; got = null; err = ""; busy = false; }
        who = now;
      }
      if (open && !document.getElementById("pane-admin").hidden) load();
    });
  });
</script>

<div class="bar-head"><strong>Status</strong>
  <span class="actions"><span class="note" role="status">{busy ? "Checking…" : got ? `Checked at ${new Date(got.at * 1000).toLocaleTimeString()}` : ""}</span>
    <button class="small" disabled={busy} onclick={load}>Check again</button></span></div>
{#if err}<div class="msg err" role="alert">{err}</div>{/if}

{#snippet check(c)}
  <li><span class="state s-{STATE[c.level]}">{WORD[c.level]}</span><span class="what">{c.text}</span></li>
{/snippet}

{#if got}
  {#if got.env_changed}<p class="say"><b>The .env file changed after harbor started.</b> Restart harbor to use it.</p>{/if}

  <h3>Checks</h3>
  <p class="note">{checks.summary}</p>
  {#if checks.bad.length}<ul class="checks">{#each checks.bad as c, i (i)}{@render check(c)}{/each}</ul>{/if}
  {#if checks.passed.length}
    <details><summary>{checks.passed.length} passed</summary><ul class="checks">{#each checks.passed as c, i (i)}{@render check(c)}{/each}</ul></details>
  {/if}

  <h3>Drives</h3>
  {#each driveRows(got.drives, got.min_free) as d, i (i)}
    <div class="drive" class:low={d.low}>
      <div class="top"><b class="mono">{d.mount}</b><span class:bad={d.low}>{d.text}</span></div>
      <div class="prog" role="img" aria-label="{d.pct} % used"><i style="width:{d.pct}%"></i></div>
      <ul>{#each d.folders as f, i (i)}<li><span class="note">{f.labels.join(", ")}</span><span class={f.unnamed ? "note" : "mono"}>{f.path}</span></li>{/each}</ul>
    </div>
  {/each}
  {#if got.unusable.length}
    <ul class="checks">{#each got.unusable as f, i (i)}
      <li><span class="state s-skipped">warning</span><span class="what">{f.label}: {#if f.path === null}a folder{:else}<span class="mono">{f.path}</span>{/if}{" "}{f.why}</span></li>
    {/each}</ul>
  {/if}

  <h3>Backups</h3>
  <p>{backupText(got.backups, got.at)}</p>
  <p class="note"><span class="mono">harbor backup</span> makes one in <span class="mono path">{got.backups.folder}</span>. Backups you make in another folder aren’t counted.</p>

  <h3>Versions</h3>
  <ul class="versions">
    {#each versionRows(got.versions) as v (v.name)}
      <li><span>{v.name}</span><span>{v.running}</span>{#if v.note}<span class:bad={v.bad} class:warn={!v.bad}>{v.note}</span>{/if}</li>
    {/each}
  </ul>
{/if}

<style>
  .actions { align-items: center; }
  h3 { margin: 22px 0 6px; font-size: 14px; }
  p { margin: 4px 0; }
  ul { list-style: none; margin: 6px 0 0; padding: 0; }
  .say b { color: var(--warn); }
  .checks li { display: grid; grid-template-columns: 76px minmax(0, 1fr); gap: 10px; align-items: baseline; padding: 6px 0; border-top: 1px solid var(--line); }
  .what, .path, .drive .mono { overflow-wrap: anywhere; }
  summary { cursor: pointer; padding: 6px 0; color: var(--accent); }
  .drive { padding: 10px 0; border-top: 1px solid var(--line); }
  .top { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px 12px; }
  .drive .prog { width: 100%; }
  .low .prog i { background: var(--bad); }
  .drive li { display: grid; grid-template-columns: 110px minmax(0, 1fr); gap: 10px; align-items: baseline; padding: 2px 0; }
  .versions li { display: grid; grid-template-columns: 110px 80px minmax(0, 1fr); gap: 10px; padding: 4px 0; border-top: 1px solid var(--line); }
  .warn { color: var(--warn); }
  .bad { color: var(--bad); }
</style>
