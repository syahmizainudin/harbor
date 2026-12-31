<!-- The bar at the bottom of a phone's screen: the first tabs you may use, then More (the other tabs and your
     account) or Sign in. It takes the sidebar's place below 720px (harbor/ui/shell.html); which tab goes
     where is nav.js. The icons are the sidebar buttons' own, copied by tabs.js, never polled data. -->
<script>
  import { account, search, signIn } from "./dialogs.js";
  import { phoneBar } from "./nav.js";
  import { shell } from "./shell.svelte.js";
  import { openTab } from "./tabs.js";

  let dlg;
  const nav = $derived(phoneBar(shell.tabs, { accountsOn: shell.accountsOn, signedIn: !!shell.account }));
  const hidden = $derived(nav.rest.reduce((n, t) => n + (shell.counts[t.name] || 0), 0)); // jobs in tabs behind More
  const inMore = $derived(nav.rest.some(t => t.name === shell.tab));

  function go(name) { dlg.close(); openTab(name); }
  function find() { dlg.close(); search.open(); }
  function person() { dlg.close(); (shell.account ? account : signIn).open(); }
  // Turned to a width with the sidebar, the sheet has no place to show, and an open one would block the page.
  matchMedia("(max-width: 720px)").addEventListener("change", e => { if (!e.matches) dlg.close(); });
</script>

{#snippet who()}<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/></svg>{/snippet}

<nav class="phone-bar" aria-label="Harbor">
  {#each nav.bar as t (t.name)}
    <button aria-current={t.name === shell.tab ? "page" : undefined} onclick={() => openTab(t.name)}>
      {@html t.icon}<span class="txt">{t.label}</span><span class="badge">{shell.counts[t.name] || ""}</span></button>
  {/each}
  {#if nav.last === "more"}
    <button aria-haspopup="dialog" aria-current={inMore ? "true" : undefined} onclick={() => dlg.showModal()}>
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg><span class="txt">More</span><span class="badge">{hidden || ""}</span></button>
  {:else if nav.last === "signin"}
    <button aria-haspopup="dialog" onclick={() => signIn.open()}>{@render who()}<span class="txt">Sign in</span></button>
  {/if}
</nav>

<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions (Escape and Close do the same) -->
<dialog class="sheet" aria-label="More" bind:this={dlg} onclick={e => { if (e.target === dlg) dlg.close(); }}>
  <div class="dlg-head"><strong>More</strong><button class="link" onclick={() => dlg.close()}>Close</button></div>
  <div class="items">
    {#each nav.rest as t (t.name)}
      <button aria-current={t.name === shell.tab ? "page" : undefined} onclick={() => go(t.name)}>
        {@html t.icon}<span class="txt">{t.label}</span><span class="badge">{shell.counts[t.name] || ""}</span></button>
    {/each}
    <button onclick={find}><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M16.5 16.5L21 21"/></svg><span class="txt">Search</span></button>
    {#if shell.accountsOn}
      <button class="person" onclick={person}>{@render who()}<span class="txt">{shell.account ? `Your account (${shell.account.name})` : "Sign in"}</span></button>
    {/if}
  </div>
</dialog>

<style>
  .phone-bar { display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); gap: 2px; padding: 4px;
               background: var(--panel); border-top: 1px solid var(--line); }
  .phone-bar button { position: relative; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px;
                      min-width: 0; min-height: 50px; padding: 4px 0; border: none; background: none; color: var(--muted);
                      font-size: 12px; font-weight: 600; }
  .phone-bar button[aria-current] { color: var(--text); background: var(--chip); box-shadow: inset 0 3px 0 0 var(--accent); }
  .phone-bar .txt { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  /* Beside the icon; a long number grows over it rather than out of a narrow bar. */
  .phone-bar .badge { position: absolute; top: 3px; right: max(0px, calc(50% - 32px)); margin: 0; }
  /* Narrow: each place as wide as its name needs, so "Downloads" fits. */
  @media (max-width: 359px) { .phone-bar { grid-auto-columns: minmax(0, auto); } .phone-bar button { font-size: 11px; } }
  .phone-bar :global(svg), .items :global(svg) { width: 21px; height: 21px; flex: none; }
  .sheet { width: 100%; max-width: none; margin: auto 0 0; border-width: 1px 0 0; border-radius: 12px 12px 0 0; }
  .dlg-head { justify-content: space-between; }
  .items { padding: 6px 8px 12px; }
  .items button { display: flex; align-items: center; gap: 12px; width: 100%; min-height: 48px; padding: 8px 10px; border: none;
                  background: none; text-align: left; font-weight: 600; }
  .items button[aria-current] { background: var(--chip); box-shadow: inset 3px 0 0 var(--accent); }
  .items .txt { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .items .badge { margin-left: auto; }
  .items button.person:not(:first-child) { margin-top: 6px; border-top: 1px solid var(--line); border-radius: 0; }
</style>
