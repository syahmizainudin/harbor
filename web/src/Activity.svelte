<!-- The activity strip along the bottom of every tab: what is running, what waits, and how many need you. It
     opens a list of them at the side. Not there for guests, while a book is open (shell.html), or when nothing
     is going on. Mounted into #activityApp. -->
<script>
  import { home } from "./home.svelte.js";
  import { refresh } from "./poll.js";
  import { act, showRow } from "./queue.svelte.js";
  import { pausedQueues, stripLine } from "./queuerows.js";
  import Row from "./Row.svelte";
  import { shell } from "./shell.svelte.js";

  const MOST = 30; // rows in the list
  let open = $state(false), err = $state(""), button = $state();
  const rows = $derived(home.activity);
  const line = $derived(stripLine(rows, pausedQueues(home.st, rows)));
  const more = $derived(rows.length - MOST);

  // It closes when there is nothing left to list, and when you go to another tab.
  $effect(() => { if (!line) close(); });
  $effect(() => { if (shell.tab) close(); });
  function close() { open = false; err = ""; }
  function toggle() {
    if (open) return close();
    open = true;
    refresh(); // on most tabs the last answer may be five seconds old
  }
  function key(e) {
    if (e.key !== "Escape" || !open) return;
    close();
    button.focus();
  }
  async function press(row, a) {
    if (a.do || a.tab) close();
    err = await act(row, a);
  }
</script>

{#if line}
  <!-- svelte-ignore a11y_no_noninteractive_element_interactions (Escape closes the list; Close does the same) -->
  <section class="activity" aria-label="Activity" onkeydown={key}>
    {#if open}
      <div class="list" id="activityList">
        <div class="head"><strong>Activity</strong><button class="link" onclick={() => { close(); button.focus(); }}>Close</button></div>
        {#if err}<div class="msg err" role="alert">{err}</div>{/if}
        <ul>{#each rows.slice(0, MOST) as r (r.key)}<Row row={r} go={() => { close(); showRow(r); }} onact={press} />{/each}</ul>
        {#if more > 0}<p class="note">and {more} more in the queue{more === 1 ? "" : "s"}</p>{/if}
      </div>
    {/if}
    <button class="strip" aria-expanded={open} aria-controls={open ? "activityList" : undefined} bind:this={button} onclick={toggle}>
      <span class="flag f-{line.flag}" aria-hidden="true"></span>
      {#if line.name}<span class="job">{line.name}</span>{/if}
      {#if line.pct !== undefined}<span class="prog" class:indet={line.pct === null}><i style:width="{line.pct ?? 30}%"></i></span>{/if}
      {#if line.pct}<span class="size">{line.pct}%</span>{/if}
      {#if line.rest}<span class="rest">{line.rest}</span>{/if}
      <span class="end">{#if line.need}<span class="need">{line.need}</span>{/if}<span class="word">{open ? "Close" : "Show"}</span></span>
    </button>
  </section>
{/if}

<style>
  .activity { position: relative; border-top: 1px solid var(--line); background: var(--panel); }
  .strip { display: flex; align-items: center; gap: 12px; width: 100%; min-height: 44px; padding: 6px 16px; border: none; border-radius: 0;
           text-align: left; white-space: nowrap; }
  .strip:hover { background: var(--hover); filter: none; }
  .strip:focus-visible { outline-offset: -2px; }
  .job { flex: 0 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; font-weight: 600; }
  .strip .prog { flex: none; margin: 0; }
  .rest { flex: none; max-width: 40%; overflow: hidden; text-overflow: ellipsis; color: var(--muted); font-size: 13px; }
  .end { display: flex; gap: 12px; margin-left: auto; font-size: 13px; }
  .need { color: var(--bad); font-weight: 600; }
  .word { color: var(--accent); }
  .list { position: absolute; right: 0; bottom: 100%; z-index: 6; width: min(440px, 100%); max-height: calc(100dvh - 160px); overflow: auto;
          padding: 0 16px 8px; background: var(--panel); border: 1px solid var(--line); border-width: 1px 0 1px 1px; border-radius: 10px 0 0 0;
          box-shadow: var(--shadow); }
  .head { position: sticky; top: 0; z-index: 1; display: flex; justify-content: space-between; align-items: center; padding: 10px 0; background: var(--panel); }
  .list ul { list-style: none; margin: 0; padding: 0; container-type: inline-size; }
  .list .msg { margin: 0 0 8px; }
  @media (max-width: 900px) { .strip .prog { display: none; } }
  @media (max-width: 720px) {
    .strip { gap: 10px; }
    .rest { flex: 0 1 auto; max-width: none; }
    .job ~ .rest { display: none; }  /* no room beside a name; the list says it */
    .list { border-width: 1px 0; border-radius: 10px 10px 0 0; }
  }
</style>
