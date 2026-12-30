<!-- A small menu of wide actions behind one button. items: [[label, what it does]]. -->
<script>
  const { label = "More", items } = $props();
  let box;
  const away = e => { if (box.open && !box.contains(e.target)) box.open = false; };
  function key(e) {
    if (e.key !== "Escape" || !box.open) return;
    box.open = false;
    box.firstElementChild.focus();
  }
</script>

<svelte:document onclick={away} onkeydown={key} />

<details bind:this={box}>
  <summary>{label}</summary>
  <div>{#each items as [name, run] (name)}<button onclick={() => { box.open = false; run(); }}>{name}</button>{/each}</div>
</details>

<style>
  details { position: relative; }
  summary { list-style: none; padding: 6px 12px; border: 1px solid var(--line); border-radius: 8px; background: var(--panel); cursor: pointer; }
  summary::-webkit-details-marker { display: none; }
  summary::after { content: " ▾"; color: var(--muted); }
  summary:hover { background: var(--hover); }
  div { position: absolute; right: 0; top: calc(100% + 4px); z-index: 5; min-width: 150px; padding: 4px; background: var(--panel);
        border: 1px solid var(--line); border-radius: 8px; box-shadow: var(--shadow); }
  div button { display: block; width: 100%; border: none; background: none; text-align: left; white-space: nowrap; padding: 7px 10px; }
  div button:hover { background: var(--hover); filter: none; }
</style>
