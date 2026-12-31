# Plan: install harbor as an app, and search everything

Status: planned 2026-12-31, from the planned-features list ("Install as an app" and "Search everything", both marked Plan it). Both parts are built; the app is not yet tried on a real phone. Question 3 is answered: Android. Questions 1, 2 and 4 went with the recommended answer, not yet confirmed.

## What was asked

- "Install as an app": a home-screen icon and a full-screen page on a phone.
- "Search everything": one box (Ctrl+K) that searches Library, Video and Games through their own APIs, with keys to jump between tabs.

They are one plan because both are harbor's page only: no tool changes, no database, no new permission.

## Part 1: install as an app

**What a browser needs** to offer "Install" or "Add to Home screen" as an app, not a bookmark:

| Needs | Harbor today |
|---|---|
| A secure address: HTTPS, or `localhost` | Yes: other devices already reach harbor only over HTTPS (`check_reach`) |
| A web app manifest (name, colours, start address, icons) at its own address | No. The page is one HTML file with everything inline, and `serve()` answers pages as `text/html` only |
| Icons as PNG, 192 and 512 pixels | No. The logo is an SVG; the extension has PNGs up to 128 |
| A service worker | Chrome doesn't ask for one before it offers to install (checked 2026-12-31 with Chromium's own install check, signed in and out). It is needed only for working offline, which harbor can't do: every tab asks the server |

**So the work is small:**

- `HarborAPI` gains a `get` (today it has state only), which answers two GETs: `/api/harbor/manifest` (`application/manifest+json`) and `/api/harbor/icon?name=192|512|maskable` (`image/png`). An API's `get` can already set its own content type, so the shared server doesn't change.
- The manifest: name "Harbor", `display: standalone`, `start_url: /`, and the navy of the sidebar as its colours (`docs/design.md`), with `theme-color` in the shell for both themes. The shell's `<head>` gains the manifest link and those metas, all pointing at harbor's own address; `tests/test_page.py` gets a case that the page still asks for nothing outside it.
- Three PNGs drawn from `assets/logo.svg` by `assets/icons.py` and committed in `harbor/ui/`: 192 and 512 pixels, and a full-bleed one with a smaller drawing, so Android can cut its own shape. `InstallTests` checks that they exist and have the right sizes; the render is a dev step, like the extension's icons.
- **Android only** (question 3). An iPhone would need an `apple-touch-icon` link and the status-bar metas, because Safari ignores most of the manifest.
- **Guests:** a browser fetches a manifest without cookies, so both GETs join `GUEST_PAGES`-style named exceptions in `perms.guest_may`, with a test in `tests/test_accounts.py`. They hold nothing private: a name, two colours, the logo.

**No service worker in this plan.** It would have to cache the page, and a cached page that outlives a harbor update is a new kind of bug for no gain, because nothing works offline anyway. Offline reading is a different feature (question 2).

**What it looks like:** the phone's bottom bar becomes the app's own navigation, with no address bar. Library, Video and Games are frames on the same address, so they stay inside the app. A game still opens in the browser: it runs on another address by design, and that must not change.

## Part 2: search everything

A dialog, opened by **Ctrl+K**, by `/` when you aren't typing, and by a **Search** button in the sidebar (under **More** on a phone).

```
┌ Search ───────────────────────────────────────────┐
│ ber|                                               │
├ Library ──────────────────────────────────────────┤
│ [cover] Berserk                       42 books     │
│ [cover] Berserk vol. 12               book         │
├ Video ────────────────────────────────────────────┤
│ [thumb] Berserk (1997)                25 episodes  │
├ Go to ────────────────────────────────────────────┤
│ Admin → Settings                                   │
└────────────────────────────────────────────────────┘
```

**Where the answers come from.** As with Home (`docs/plan-home.md`), there is no `/api/search`: the dialog asks what the tabs ask, so every hidden library, hidden video folder and permission is checked in the one place it is checked today.

| Group | Asked how | Notes |
|---|---|---|
| Library | `GET /api/library/series?q=` and `GET /api/library/search?q=`, cbz-shelf's own search | The first gives series, the second books; asked 200 ms after you stop typing |
| Video | `GET /api/video/series`, filtered in the browser | The list the Video tab and Home already load; asked once per dialog. Series titles only |
| Games | `/api/state` `games`, already polled | Filtered in the browser |
| Go to | Harbor's tabs, Admin's sections, **Add links**, **Your account** | Only the ones you may use (`can`, `shell`) |

- **Opening a result** uses what Home uses: `openAt(tab, hash)` with `#series/<id>`, `#book/<id>`, `#/series/<id>`, `#game/<id>`.
- **Arrow keys and Enter** work the list; Escape closes it. A group with no match isn't shown, and a module that is off or that you can't use has no group.
- **Guests** get Library and Video, from what they may already see.
- **Keys to jump between tabs:** `g` then `h`, `l`, `v`, `p` (games), `d`, `c`, `a`, listed at the foot of the dialog.
- **Keys inside a framed tab.** While you are in the Library or Video frame, key presses go to that page, not to harbor's. The frames are on harbor's own address, so `tabs.js` can listen for Ctrl+K on each frame's window when it loads. The reader and the player keep every key they use today: the reader has none with Ctrl, and the player has only the browser's own. Inside an EPUB chapter, which is a frame of its own in the reader, Ctrl+K doesn't reach harbor. `/` and `g` work only outside the frames.
- **An open book.** The reader hides the sidebar, so leaving it through Search brings the sidebar back, and the book is still open when you return. Meanwhile the reader keeps its size, out of sight: hidden, an EPUB would scroll to its end and save that as your place. Choosing another series loads the library's page again, because cbz-shelf doesn't close a book when only its address changes.

**Where the code goes:** `web/src/Search.svelte` (the dialog, registered in `dialogs.js`), `searchrows.js` (grouping, matching, ordering: plain functions with cases in `web/test/`), a button in `shell.html`'s sidebar and in `PhoneBar`'s More sheet, and one on Home for phones, because signed out there may be no More. No Python changes.

## Phases

1. **Search**, in harbor only: one release. **Built.** Checked in both themes, at phone width, signed out, as a Reader, with accounts off and with each module off.
2. **Install as an app**, in harbor only: one release. **Built.** Checked with Chromium's own install check, signed in and out, not by installing it; the phone check joins the list of things still to try on a real device.

Either can go first. Search is the larger one and the one used every day.

## Questions

1. **What Search covers at first.** Assumed, not yet confirmed: Library, Video, Games and Go to. Alternatives to add: your job history (`/api/history/list`), and episode titles (one more request per series, so slower).
2. **Offline reading in the app.** Assumed, not yet confirmed: not now; reader apps over OPDS already download books. Alternative: plan it separately, with a service worker that keeps chosen books.
3. **iPhone or Android?** Decided 2026-12-31: Android.
4. **A notification badge on the app icon** (the number of jobs that need you). Assumed, not yet confirmed: later, with the Notifications idea if that is ever planned. It is a few lines once the app is installed, but only some browsers show it.
