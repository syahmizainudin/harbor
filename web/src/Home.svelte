<!-- The Home tab: where you left off, what's new, what is running and what finished. It asks the tabs' own
     APIs, which answer only what this user may see, when it opens, when the browser tab comes back, and
     when a job finishes; only "Running now" follows every poll. Mounted into #homeApp in harbor/ui/home.html. -->
<script>
  import { untrack } from "svelte";
  import { api, $ as el } from "./core.js";
  import { home } from "./home.svelte.js";
  import { ago, CONTINUE, finishedJobs, finishedKey, newCards, NEW, nowJobs, playingCards, readingCards, watchingCards } from "./homerows.js";
  import PageHead from "./PageHead.svelte";
  import { can, shell } from "./shell.svelte.js";
  import { addLinks, mayOpen, openAt, showTab } from "./tabs.js";

  const LABEL = { convert: "Convert", download: "Downloads", library: "Library", games: "Games", video: "Video" };
  let reading = $state.raw([]), watching = $state.raw([]), fresh = $state.raw([]), finished = $state.raw([]);
  let problems = $state.raw([]);
  let loaded = $state(false);
  let clock = $state(0); // when the lists were loaded, for "2 hours ago"

  const st = $derived(home.st);
  const guest = $derived(shell.accountsOn && shell.account === null);
  const playing = $derived(playingCards(st?.games ?? [], clock));
  const now = $derived(nowJobs(st?.jobs ?? [], st?.downloads ?? []));
  const cont = $derived([["Reading", reading], ["Watching", watching], ["Playing", playing]].filter(([, cards]) => cards.length));
  const nothing = $derived(loaded && !problems.length && !cont.length && !fresh.length && !finished.length && !now.running.length && !now.waiting);
  const paused = $derived([st?.downloads_paused && st?.downloads?.length && "downloads", st?.paused && st?.jobs?.length && "conversions"].filter(Boolean));
  const starts = $derived(Object.keys(LABEL).filter(mayOpen));

  let turn = 0;
  async function load() {
    const mine = ++turn, bad = [];
    const ask = async (what, path, none) => {
      try { return await api(path); } catch (e) { bad.push(`${what} couldn't be loaded: ${e.message}`); return none; }
    };
    const no = { items: [], series: [], continue: [] };
    const lib = shell.on.library && can("library.read"), vid = shell.on.video && can("video.watch");
    const [books, added, video, past] = await Promise.all([
      lib && !guest ? ask("Continue reading", `/api/library/continue?limit=${CONTINUE}`, []) : [],
      lib ? ask("New books", `/api/library/series?sort=added&limit=${NEW}`, no) : no,
      vid ? ask("Videos", "/api/video/series", no) : no,
      !guest && (mayOpen("convert") || mayOpen("download")) ? ask("Finished jobs", "/api/history/list?limit=50", no) : no,
    ]);
    if (mine !== turn) return; // a newer load has been asked for
    clock = Date.now() / 1000;
    reading = readingCards(books);
    watching = watchingCards(video.continue);
    fresh = newCards(added.items, video.series);
    finished = finishedJobs(past.items, clock);
    problems = bad;
    loaded = true;
  }

  // When Home opens (st is there after the first poll), and when who is using it or what is on changes.
  const ready = $derived(home.active && st !== null);
  const access = $derived(JSON.stringify([shell.on, shell.perms, guest]));
  $effect(() => { if (ready && access) untrack(load); });

  // A finished job shows up without reopening Home. The record and the new book take a moment to be
  // written, and many jobs may finish close together, so one load follows a little later.
  let timer = 0, seen = null;
  const done = $derived(finishedKey(st?.jobs ?? [], st?.downloads ?? []));
  $effect(() => {
    if (!ready) { seen = null; return; }
    if (seen !== null && done !== seen && !timer) timer = setTimeout(() => { timer = 0; if (home.active) load(); }, 2000);
    seen = done;
  });

  // A picture that isn't there leaves the card's letter.
  const gone = e => (e.currentTarget.hidden = true);

  function openHistory(j) {
    showTab(j.kind);
    const box = el(j.kind === "convert" ? "cvHist" : "dlHist");
    box.open = true;
    box.scrollIntoView({ block: "start" });
  }
</script>

<PageHead title="Home" note="What to continue, what’s new and what’s running.">{#if mayOpen("download")}<button class="primary phone-only" onclick={addLinks}>Add links</button>{/if}</PageHead>

<svelte:document onvisibilitychange={() => { if (!document.hidden && ready) load(); }} />

{#snippet row(cards)}
  <div class="h-row">
    {#each cards as c (c.key)}
      <button class="h-card {c.shape ?? ''}" title={c.title} onclick={() => openAt(c.tab, c.hash)}>
        <span class="h-pic"><span aria-hidden="true">{c.title.slice(0, 1).toUpperCase()}</span>
          {#if c.pic}{#key c.pic}<img src={c.pic} alt="" loading="lazy" onerror={gone}>{/key}{/if}
          {#if c.pct}<span class="prog"><i style="width:{c.pct}%"></i></span>{/if}</span>
        <span class="h-t">{c.title}</span><span class="h-s note">{c.sub}</span>
      </button>
    {/each}
  </div>
{/snippet}

{#each problems as p (p)}<div class="msg err" role="alert">{p}</div>{/each}

{#if cont.length}
  <section class="panel" id="homeContinue">
    <div class="bar-head"><strong>Continue</strong></div>
    <div class="h-groups">
      {#each cont as [name, cards] (name)}<div><h2 class="h-sub">{name}</h2>{@render row(cards)}</div>{/each}
    </div>
  </section>
{/if}

{#if now.running.length || now.waiting}
  <section class="panel" id="homeNow">
    <div class="bar-head"><strong>Running now</strong>
      <div class="stats">
        {#if now.downloading}<span class="chip">downloading <b>{now.downloading}</b></span>{/if}
        {#if now.converting}<span class="chip">converting <b>{now.converting}</b></span>{/if}
        {#if now.waiting}<span class="chip">waiting <b>{now.waiting}</b></span>{/if}
        {#each paused as what (what)}<span class="chip">{what} <b>paused</b></span>{/each}
      </div>
    </div>
    <ul class="h-jobs">
      {#each now.running as j (j.key)}
        <li><span class="h-name">{j.name}</span>
          <span class="prog" class:indet={j.pct === null}><i style="width:{j.pct ?? 30}%"></i></span>
          <span class="note">{j.pct === null ? "" : j.pct + "%"}</span>
          <button class="link" onclick={() => showTab(j.tab)}>{LABEL[j.tab]}</button></li>
      {/each}
    </ul>
  </section>
{/if}

{#if fresh.length}
  <section class="panel" id="homeNew">
    <div class="bar-head"><strong>Newly added</strong></div>
    {@render row(fresh)}
  </section>
{/if}

{#if finished.length}
  <section class="panel" id="homeFinished">
    <div class="bar-head"><strong>Recently finished</strong></div>
    <ul class="h-jobs">
      {#each finished as j (j.id)}
        <li><span class="state s-{j.state}">{j.state}</span>
          <span class="h-name">{j.name}{#if j.state !== "done" && j.message}<span class="note">{j.message}</span>{/if}</span>
          <span class="note">{ago(j.finished_at, clock)}</span>
          {#if mayOpen(j.kind)}<button class="link" onclick={() => openHistory(j)}>{j.kind === "download" ? "Download" : "Convert"} history</button>{/if}</li>
      {/each}
    </ul>
  </section>
{/if}

{#if nothing}
  <section class="panel empty" id="homeEmpty">
    {#if guest}<p>Nothing new to show yet.</p>
    {:else}<p>Nothing here yet. What you're reading, watching or playing shows here, with what's new and what harbor is doing.</p>{/if}
    <div class="actions" style="justify-content:center">
      {#each starts as t (t)}<button onclick={() => showTab(t)}>{LABEL[t]}</button>{/each}
    </div>
  </section>
{/if}
