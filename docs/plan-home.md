# Plan: a home page with a dashboard

Status: draft, 2026-12-29, from the planned-features Inbox. Nothing built. The questions at the end are open; the sections above them are written for the recommended answers.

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
├ New ─────────────────────────────────────────────────┤
│ [cover] [cover] [thumb] [thumb] …                     │
├ Now ─────────────────────────────────────────────────┤
│ 2 downloading · 1 waiting · 1 converting              │
│ ▓▓▓▓▓░░░ file.zip   62 %                              │
├ Recently finished ───────────────────────────────────┤
│ ✓ file-a.cbz   ✗ file-b.zip: HTTP 404   All history   │
└──────────────────────────────────────────────────────┘
```

- **A part with nothing to show isn't there.** On a new harbor, one line says what will appear and which tab to start in.
- **A module that is off has no row**, and neither does one you may not use.
- Continue has a row per module instead of one mixed row: books, episodes and games have different shapes, and the library's answer has no time to sort by.
- Finished jobs that failed come first, because those need you.

## Almost everything exists already

| Part | Where it comes from today |
|---|---|
| Reading | `GET /api/library/continue` |
| Watching | `GET /api/video/series`, its `continue` list |
| Playing | `/api/state` `games`, by `last_played_at` |
| New books | `GET /api/library/series` with `sort=added` |
| New videos | `GET /api/video/series`, by `last_added` |
| New games | Nothing: games have no "added" time in the answer. Left out at first |
| Now | `/api/state` `jobs` and `downloads` |
| Recently finished | `GET /api/history/list` |

So phase 1 needs **no new API, no database and no new permission**. Each request already answers only what that user may see: hidden libraries, video folders hidden from guests, own jobs only without `jobs.see_all`. Home asks the same questions the tabs ask and adds no way round those rules. A single `/api/home` was considered and left out: it would repeat every one of those checks in a second place.

## Opening something from Home

| Click | What happens | Needs |
|---|---|---|
| An episode | The Video tab opens on it (`#/play/<id>`) | Nothing, the address works today |
| A series | The Library or Video tab opens on it | Nothing |
| A book | The Library tab opens **its series**, one click from the page you were on | cbz-shelf: a `#book/<id>` address, to open the reader directly |
| A game | The Games tab opens, on the list | rpgm-shelf: a `#game/<id>` address |

Games must still start from the games page. It opens them on their own port with a token, and Home must not copy that.

## How it behaves

- **Loads when opened, not every second.** Continue, New and Recently finished are asked for when Home opens and when you come back to it. Only "Now" follows the normal poll.
- **The poll:** every 5 seconds, as on the other tabs, and every second only while a job is running.
- One part failing shows a line in that part. The rest of the page still loads.
- Pictures come from the thumbnails the tools already make. No outside requests.

## Where the code goes

- `harbor/ui/home.html` (button and mount point), first in `page.PARTS`; `web/src/Home.svelte` and `home.svelte.js`.
- `tabs.js`: Home in `TAB_NEEDS`, opening a tab at an address (its frame may not be loaded yet), and the start tab (Q2).
- Home belongs to the page, like Admin. It isn't a module, so there is no `HARBOR_HOME` setting.

## Phases

- **Phase 1: Home, in harbor only.** Everything above, with books opening their series and games opening the list.
- **Phase 2: straight to the book and the game.** The two addresses in cbz-shelf and rpgm-shelf, released and pinned.
- **Later, if wanted:** disk space left, converted-space saved, rows from third-party modules, choosing or ordering the parts.

Checked before release: both themes, phone width, signed out, a Reader account, accounts off, each module off, and an empty harbor.

## Questions

1. **One page or two?** Recommended: one Home tab with both halves. Other: a personal Home and a separate Dashboard for jobs and system health.
2. **When does harbor open on Home?** Recommended: on every new visit, while reloading keeps the tab you're on. Other: keep opening the last tab used, with Home a click away.
3. **What do signed-out visitors see?** Recommended: Home with New only, from what guests may already see. They have no Continue and no jobs. Other: no Home, and they land on the Library as today.
4. **Whose jobs?** Recommended: the same as the tabs. "Now" shows what Convert and Download show you (everyone's jobs with `jobs.see_all`, otherwise your own), and Recently finished shows your own, with a link to the rest. Other: only your own in both. That needs a small server change, because `/api/state` doesn't say which jobs are yours.
