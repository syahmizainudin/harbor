<!-- The Home tab: what needs you, where you left off, what's new, what is running and what finished. It asks the tabs' own
     APIs, which answer only what this user may see, when it opens, when the browser tab comes back, and
     when a job finishes; only "Needs you" and "Running now" follow
     every poll. Mounted into #homeApp in harbor/ui/home.html. -->
<script>
  import { untrack } from "svelte";
  import { api, $ as el } from "./core.js";
  import { search } from "./dialogs.js";
  import { home } from "./home.svelte.js";
  import { ago, CONTINUE, finishedJobs, finishedKey, liveFailures, NEED, newCards, NEW, playingCards, readingCards, RUNNING, watchingCards } from "./homerows.js";
  import PageHead from "./PageHead.svelte";
  import { act, showRow } from "./queue.svelte.js";
  import { counts, historyRow, pausedQueues } from "./queuerows.js";
  import Row from "./Row.svelte";
  import { can, shell } from "./shell.svelte.js";
  import { addLinks, mayOpen, openAt, showTab } from "./tabs.js";

  const LABEL = { convert: "Convert", download: "Downloads", library: "Library", games: "Games", video: "Video" };
  let reading = $state.raw([]), watching = $state.raw([]), fresh = $state.raw([]), past = $state.raw([]);
  let problems = $state.raw([]);
  let loaded = $state(false), err = $state("");
  let clock = $state(0); // when the lists were loaded, for "2 hours ago"

  const st = $derived(home.st);
  const guest = $derived(shell.accountsOn && shell.account === null);
  const playing = $derived(playingCards(st?.games ?? [], clock));
  const rows = $derived(home.activity);
  const n = $derived(counts(rows));
  const inGroup = g => rows.filter(r => r.group === g);
  const finished = $derived(finishedJobs(past, clock, liveFailures(st)));
  const cont = $derived([["Reading", reading], ["Watching", watching], ["Playing", playing]].filter(([, cards]) => cards.length));
  const nothing = $derived(loaded && !problems.length && !cont.length && !fresh.length && !finished.length && !rows.length);
  const paused = $derived(pausedQueues(st, rows));
  const starts = $derived(Object.keys(LABEL).filter(mayOpen));

  let turn = 0;
  async function load() {
    const mine = ++turn, bad = [];
    const ask = async (what, path, none) => {
      try { return await api(path); } catch (e) { bad.push(`${what} couldn't be loaded: ${e.message}`); return none; }
    };
    const no = { items: [], series: [], continue: [] };
    const lib = shell.on.library && can("library.read"), vid = shell.on.video && can("video.watch");
    const [books, added, video, records] = await Promise.all([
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
    past = records.items;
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

  async function press(row, a) { err = await act(row, a); }
  function openHistory(j) {
    showTab(j.kind);
    const box = el(j.kind === "convert" ? "cvHist" : "dlHist");
    box.open = true;
    box.scrollIntoView({ block: "start" });
  }
</script>

<PageHead title="Home" note="What to continue, what’s new and what’s running."><div class="phone-only"><div class="actions"><button onclick={() => search.open()}>Search</button>
  {#if mayOpen("download")}<button class="primary" onclick={addLinks}>Add links</button>{/if}</div></div></PageHead>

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

{#snippet jobs(list, most)}
  <ul class="h-jobs">{#each list.slice(0, most) as r (r.key)}<Row row={r} go={() => showRow(r)} onact={press} />{/each}</ul>
  {#if list.length > most}<p class="note">and {list.length - most} more</p>{/if}
{/snippet}

{#if err}<div class="msg err" role="alert">{err}</div>{/if}
{#if n.need}
  <section class="panel" id="homeNeed">
    <div class="bar-head"><strong>Needs you</strong></div>
    {@render jobs(inGroup("need"), NEED)}
  </section>
{/if}

{#if cont.length}
  <section class="panel" id="homeContinue">
    <div class="bar-head"><strong>Continue</strong></div>
    <div class="h-groups">
      {#each cont as [name, cards] (name)}<div><h2 class="h-sub">{name}</h2>{@render row(cards)}</div>{/each}
    </div>
  </section>
{/if}

{#if n.running || n.waiting}
  <section class="panel" id="homeNow">
    <div class="bar-head"><strong>Running now</strong>
      <div class="stats">
        {#if n.running}<span class="chip">running <b>{n.running}</b></span>{/if}
        {#if n.waiting}<span class="chip">waiting <b>{n.waiting}</b></span>{/if}
        {#each paused as words (words)}<span class="chip"><b>{words}</b></span>{/each}
      </div>
    </div>
    {@render jobs(inGroup("running"), RUNNING)}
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
        <Row row={{ ...historyRow(j), stages: [ago(j.finished_at, clock)], now: -1 }} go={mayOpen(j.kind) ? () => openHistory(j) : null} />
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
