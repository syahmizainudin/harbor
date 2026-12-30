<!-- One row of a queue or its history (queuerows.js says what it holds): the flag, the name and state, the
     stages, the progress, and its buttons. The name opens it, for the full path and address.
     Outside a queue (`go`) a row has no details: its name opens it in its own tab. It lays itself out by the
     width of the list around it, which is a container. -->
<script>
  const { row, open = false, ontoggle, go = null,  onact = () => {}, children = null } = $props();
  const quiet = a => !a.primary && a.label !== "Retry";
</script>

<li class="qrow" class:open data-key={row.key}>
  <span class="flag f-{row.flag}" aria-hidden="true"></span>
  <div class="what">
    {#if go || ontoggle}<button class="name" aria-expanded={go ? undefined : open} title={open ? "Close the details" : row.name} onclick={go ?? ontoggle}>{row.name}</button>
    {:else}<span class="name">{row.name}</span>{/if}
    <div class="say {row.tone}">{row.word}{#if row.text}: {row.text}{/if}</div>
  </div>
  <ol class="stages">
    {#each row.stages as s, i (s)}<li aria-current={i === row.now ? "step" : undefined}>{s}</li>{/each}
  </ol>
  <div class="far">
    {#if row.pct !== undefined}<div class="prog" class:indet={row.pct === null}><i style:width="{row.pct ?? 30}%"></i></div>{/if}
    <span class="size">{row.size}</span>
  </div>
  <div class="act">
    {#each row.acts as a (a.label)}<button class:link={quiet(a)} class:small={!quiet(a)} class:primary={a.primary} onclick={() => onact(row, a)}>{a.label}</button>{/each}
  </div>
  {#if open}
    <div class="inside">
      {@render children?.()}
      <dl>{#each row.facts as [label, value] (label)}<dt>{label}</dt><dd>{value}</dd>{/each}</dl>
      {#if row.links.length || row.more.length}
        <div class="actions">{#each [...row.links, ...row.more] as a (a.label)}<button class="link" onclick={() => onact(row, a)}>{a.label}</button>{/each}</div>
      {/if}
    </div>
  {/if}
</li>

<style>
  .qrow { display: grid; grid-template-columns: 20px minmax(0, 1fr) auto 130px 114px; gap: 4px 14px; align-items: center;
          padding: 10px 0; border-top: 1px solid var(--line); }
  .name { display: block; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; border: none; border-radius: 4px;
          background: none; padding: 0; text-align: left; font-weight: 600; }
  .name:hover { color: var(--accent); filter: none; }
  .open .name { white-space: normal; overflow-wrap: anywhere; }
  .say { color: var(--muted); font-size: 13px; overflow-wrap: anywhere; }
  .say.bad { color: var(--bad); }
  .say.warn { color: var(--warn); }
  .stages { display: flex; list-style: none; margin: 0; padding: 0; color: var(--muted); font-size: 12px; white-space: nowrap; }
  .stages li + li::before { content: "›"; margin: 0 6px; font-weight: 400; color: var(--muted); }
  .stages li[aria-current] { color: var(--text); font-weight: 600; }
  .far .prog { width: 100%; margin: 0 0 3px; }
  .far .size { color: var(--muted); font-size: 12px; }
  .act { text-align: right; }
  .act button { white-space: nowrap; }
  .inside { grid-column: 2 / -1; min-width: 0; padding: 6px 0 4px; }
  dl { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 2px 14px; margin: 0; font-size: 13px; }
  dt { color: var(--muted); }
  dd { margin: 0; overflow-wrap: anywhere; }
  .actions { margin-top: 6px; }
  .actions .link { padding-left: 0; }
  @container (max-width: 640px) {
    .qrow { grid-template-columns: 20px minmax(0, 1fr) auto; gap: 4px 12px; }
    .act { grid-column: 3; grid-row: 1; }
    .stages, .far { grid-column: 2 / -1; }
    .stages:empty, .far:not(:has(.prog)):has(.size:empty) { display: none; }
    .far:has(.prog) { display: flex; align-items: center; gap: 10px; }
    .far .prog { flex: 0 1 160px; margin: 0; }
    dl { grid-template-columns: minmax(0, 1fr); gap: 0; }
    dd { margin-bottom: 6px; }
  }
</style>
