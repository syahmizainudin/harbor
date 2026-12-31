# Plan: the front end built with Node (Svelte)

Status: decided 2026-11-23 (planned-features list: "Front end in Node.js, back end in Python"); framework and
the committed build settled 2026-12-23. Steps 1 to 3 released in harbor 0.3.3; steps 4 and 5 released the same day in harbor 0.3.4, so every step is released.

## What was asked

- Node is a **build step**, never a server. The pages are written with a framework and npm tools and compiled
  into the same offline files Python serves (no CDN, no request leaves the page). One server, one runtime, the
  guards (Host, Origin, sign-in) in one place.
- The split into one file per module came first (harbor 0.2.10). This plan is the build.

## Decisions (2026-12-23)

1. **Svelte 5, built with Vite.** A `.svelte` file holds markup, `<style>` and `<script>` together, like the
   sections of `harbor/ui/<name>.html` today, so moving a tab is mostly reshaping its file. Svelte updates only
   what changed, which removes the "keep forms outside what `render()` rewrites" rule once a tab has moved. It
   compiles away: no runtime to load, no `eval`. Not chosen: Preact (every tab rewritten as JSX), Vue (a larger
   runtime for nothing here), Lit (web components fit one shared page poorly).
2. **The built file is committed** (`harbor/ui/app.js`). The user's harbor runs from this checkout under pm2,
   so updating stays `git pull` and a restart, and the machine running harbor never needs Node. The wheel ships
   it through `package-data`. CI rebuilds it and fails when the committed file differs from the source.
3. **One tab at a time.** Nothing is broken today, so the page is never rewritten in one go.

## How it fits together

Now (after step 5): `harbor/ui/` is static HTML and CSS, and `app.js`, built from `web/src/`, is the page's only
script, last in the page. `AGENTS.md` ("Where page code goes", "Writing the page") has the rules. The notes below
are how it worked during the move (steps 1 to 4), kept for the reasons behind it.

- `web/` holds the Node side: `package.json` with exact versions, `package-lock.json`, `vite.config.js` and
  `src/` (`main.js` and the Svelte components). `node_modules/` is git-ignored.
- `npm run build` (in `web/`) writes one file, `harbor/ui/app.js`: an IIFE with the components' CSS injected,
  so it is one inline `<script>` and nothing else.
- `page.build` still joins `shell.html` and the tab files, then puts `app.js` in the shell's `@parts:app` slot,
  after the panes and dialogs and before the hand-written script. So during the migration the page has **two
  scripts**: the built one runs first and mounts each moved tab into its pane, then the hand-written one (top-level
  names shared by every tab, as before) starts with those tabs already in the DOM. A tab that has moved keeps its
  `harbor/ui/<name>.html` for `@tab` and a mount point in `@pane`; its CSS and JS live in `web/src/`.
- **Running first** (changed in step 2; step 1 put it after): the shell can use `harborApp` at load, and the moved
  tab's ids exist for any load-time code. The price is that built code may call the hand-written script's globals
  only from handlers and from markup a poll renders, never while mounting.
- **Shared state, not shared inputs.** The Convert form is read and written from outside the tab (the shell fills
  defaults and access, the picker adds paths, the Download tab's "Then: Convert" reads quality, effort and delete).
  Those go through `harborApp.convert` (`web/src/convert.svelte.js`), whose fields are Svelte state, so a write from
  the hand-written script updates the tab. Setting an input's `.value` from outside would be overwritten by Svelte
  on its next update. `#msg` stays a plain element in the component: it is the page's message line, and the
  hand-written script writes it with `say()`.
- When every tab has moved, the shell moves too and `page.build` only wraps `app.js`.

## Steps

1. **The pipeline** (built). `web/`, the `@parts:app` slot, `page.build` inlining `app.js` (refusing one that
   contains `</script`), `package-data`, a CI job (`npm ci`, `npm run build`, `git diff --exit-code`) that the
   package job needs. `app.js` mounts nothing yet, so users see no change.
2. **Convert tab** (built). `web/src/Convert.svelte`: the form, the stats and the queue table, as markup instead of
   HTML strings. The shell's `render()` sets `cv.st` each poll. The History section stays in
   `harbor/ui/convert.html` and moves with the shell.
3. **Download tab** (built). `web/src/Download.svelte`: the form, presets, lanes and the queue; its state in
   `download.svelte.js` with `downloadAfter()`. The "Then: Convert" note is `$derived` from both tabs' state, so the
   `convertNote()` calls are gone. `savePref`, `applyHarborDefaults`, `storedPresets` and `toggleLane` (the Admin
   page uses it) moved to `shell.html`; the shell fills `dl` from this browser's storage at load.
4. **Admin tab** (built). `web/src/Admin.svelte`: every section and the series dialog; `adm` holds the state, the
   allowed sections and the permissions, and `adm.wake()` reloads the audit log and series when the tab opens.
   The "don't redraw while focused" keys are gone: an input changes only when its state does, so a refused change
   is put back by hand. `toggleLane` left the shell.
5. **The shell** (built). The hand-written script is gone: its helpers are modules (`core.js`, `shell.svelte.js`,
   `tabs.js`, `poll.js`, `prefs.js`), and History, the folder picker, the Account and sign-in dialogs and the
   sidebar's account button are components. Nothing is global any more (`harborApp` exports nothing).
   **Changed from the plan:** the static HTML stays in `harbor/ui/` (head and CSS, the sidebar with the logo, each
   tab's button and pane, the Library and Games frames) instead of moving into Svelte. It has no behaviour, the
   logo checks (`LogoTests`, shared with `login.html`) keep working, and a module's `part` still names its file.
   `page.build` no longer takes `@script` sections, and the page has one `<script>`, `app.js`, last.

## Rules that stay

- Works offline, in dark mode, with no external requests: no CDN, fonts or icons fetched at run time.
- npm packages are build-only, pinned exactly in `package.json` and by `package-lock.json`. Nothing from npm
  runs in Python, and `pip install` never needs Node.
- `/api/state` keys the page reads stay pinned in `test_page_and_merged_state`.
