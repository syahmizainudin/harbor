# Plan: a home page with a dashboard

Status: decided 2026-12-29 (see "Decisions" at the end), from the planned-features Inbox. **Phase 1 built and released 2026-12-29** in harbor 0.8.0. **Phase 2 released 2026-12-29** in harbor 0.8.1, with cbz-shelf 0.7.0 and rpgm-shelf 0.6.0.

## What was asked

- "Add a home and dashboard."

Today harbor opens on the tab you used last. To see what you were reading or watching, or whether a download failed, you open each tab in turn.

## What it is

One new tab, **Home**, first in the sidebar. It has the two halves of the request on one page: where you left off, then what harbor is doing.

```
Home
┌ Continue ────────────────────────────────────────────┐
│ Reading   [cover] [cover] [cover]                     │
│ Watching  [thumb] [thumb]                             │
│ Playing   [cover]                                     │
├ Running now ─────────────────────────────────────────┤
│ 2 downloading · 1 waiting · 1 converting              │
│ ▓▓▓▓▓░░░ file.zip   62 %                              │
├ Newly added ─────────────────────────────────────────┤
│ [cover] [cover] [thumb] [thumb] …                     │
├ Recently finished ───────────────────────────────────┤
│ ✓ file-a.cbz   ✗ file-b.zip: HTTP 404   All history   │
└──────────────────────────────────────────────────────┘
```

- **A part with nothing to show isn't there.** On a new harbor, one line says what will appear and which tab to start in.
- **A module that is off has no row**, and neither does one you may not use.
- Continue has a group per module (side by side while they fit) instead of one mixed row: books, episodes and games have different shapes, and the library's answer has no time to sort by.
- Finished jobs that failed in the last three days come first, because those need you. A failure whose file worked later is left out, and so are cancelled jobs.

**Changed with the new layout** (`docs/plan-redesign.md`, step 4): **Needs you** comes first, with what failed or waits for you in either queue. Failures it lists aren't repeated under Recently finished, which keeps the ones already cleared from a queue. All jobs are drawn as queue rows.

## Almost everything exists already

| Part | Where it comes from today |
|---|---|
| Reading | `GET /api/library/continue` |
| Watching | `GET /api/video/series`, its `continue` list |
| Playing | `/api/state` `games`, by `last_played_at` |
| Newly added books | `GET /api/library/series` with `sort=added` |
| Newly added videos | `GET /api/video/series`, by `last_added` |
| Newly added games | Nothing: games have no "added" time in the answer. Left out at first |
| Needs you, Running now | `/api/state` `jobs`, `downloads` and `debrid` |
| Recently finished | `GET /api/history/list` |

So phase 1 needs **no new API, no database and no new permission**. Each request already answers only what that user may see: hidden libraries, video folders hidden from guests, own jobs only without `jobs.see_all`. Home asks the same questions the tabs ask and adds no way round those rules. A single `/api/home` was considered and left out: it would repeat every one of those checks in a second place.

## Opening something from Home

| Click | What happens | Needs |
|---|---|---|
| An episode | The Video tab opens on it (`#/play/<id>`) | Nothing, the address works today |
| A series | The Library or Video tab opens on it | Nothing |
| A book | The Library tab opened its series, one click from the page you were on | cbz-shelf's `#book/<id>` opens the reader where you left off; closing it shows the series |
| A game | The Games tab opened, on the list | rpgm-shelf's `#game/<id>` opens the game's details; Play is still a click |

Games must still start from the games page. It opens them on their own port with a token, and Home must not copy that.

## How it behaves

- **Loads when opened, not every second.** Continue, Newly added and Recently finished are asked for when Home opens, when you come back to the browser tab, and two seconds after a job finishes. Only "Needs you" and "Running now" follow the normal poll.
- **The poll:** every 5 seconds, as on the other tabs, and every second only while a job is running.
- One part failing shows a line at the top. The rest of the page still loads.
- Pictures come from the thumbnails the tools already make. No outside requests.

## Where the code goes

- `harbor/ui/home.html` (button and mount point), first in `page.PARTS`; `web/src/Home.svelte` and `home.svelte.js`.
- `tabs.js`: Home in `TAB_NEEDS`, opening a tab at an address (its frame may not be loaded yet), and the start tab (Q2).
- Home belongs to the page, like Admin. It isn't a module, so there is no `HARBOR_HOME` setting.

## Phases

- **Phase 1: Home, in harbor only.** Everything above, with books opening their series and games opening the list.
- **Phase 2: straight to the book and the game.** The two addresses in cbz-shelf and rpgm-shelf, released and pinned before the harbor change lands: the older pages don't know them and would show their lists. Both addresses are used once and then replaced, so the same card works again and closing the reader doesn't reopen it.
- **Later, if wanted:** disk space left, converted-space saved, rows from third-party modules, choosing or ordering the parts.

Checked before release: both themes, phone width, signed out, a Reader account, accounts off, each module off, and an empty harbor.

## Decisions (2026-12-29)

The user took the recommendation on all four.

1. **One Home tab** with both halves. Not chosen: a separate Dashboard.
2. **Harbor opens on Home on every new visit**, and reloading keeps the tab. Not chosen: reopening the last tab used.
3. **Signed-out visitors see Home with Newly added only**, from what guests may already see.
4. **Whose jobs:** Running now shows what Convert and Download show you (everyone's jobs with `jobs.see_all`, otherwise your own). Recently finished shows your own.

## What was checked (phase 1)

- In Linux Chrome, on a throwaway harbor with made-up books, videos and a game: signed out, an admin, a Reader, accounts off, modules off, an empty harbor, both themes, phone width, a failing part, long rows.
- The rows are worked out in `web/src/homerows.js`, tested by `web/test/homerows.test.js` (`npm test`, also in CI).
- **Not checked:** other browsers, and a harbor with thousands of series (Home asks for the whole video list, as the Video tab does).
