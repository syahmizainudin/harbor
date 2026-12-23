# Plan: the front end built with Node (Svelte)

Status: decided 2026-11-23 (planned-features list: "Front end in Node.js, back end in Python"); framework and
the committed build settled 2026-12-23. Step 1 built on main 2026-12-23.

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

- `web/` holds the Node side: `package.json` with exact versions, `package-lock.json`, `vite.config.js` and
  `src/` (`main.js` and the Svelte components). `node_modules/` is git-ignored.
- `npm run build` (in `web/`) writes one file, `harbor/ui/app.js`: an IIFE with the components' CSS injected,
  so it is one inline `<script>` and nothing else.
- `page.build` still joins `shell.html` and the tab files, then puts `app.js` in the shell's `@parts:app` slot,
  after the main script. So during the migration the page has **two scripts**: the hand-written one (top-level
  names shared by every tab, as today) and the built one, which runs after it and mounts each moved tab into its
  pane. A tab that has moved keeps its `harbor/ui/<name>.html` for `@tab` and an empty `@pane` mount point; its
  CSS and JS live in `web/src/`.
- When every tab has moved, the shell moves too and `page.build` only wraps `app.js`.

## Steps

1. **The pipeline** (built). `web/`, the `@parts:app` slot, `page.build` inlining `app.js` (refusing one that
   contains `</script`), `package-data`, a CI job (`npm ci`, `npm run build`, `git diff --exit-code`) that the
   package job needs. `app.js` mounts nothing yet, so users see no change.
2. **Convert tab** (133 lines), the first real component. Settles how a component gets `/api/state` each poll
   (the shell's `render()` hands the state to the mounted tabs) and calls `api`, `say` and the folder picker.
3. **Download, Admin**, then the shell (sidebar, dialogs, history, polling). Library and Games are frames and
   move with the shell.

## Rules that stay

- Works offline, in dark mode, with no external requests: no CDN, fonts or icons fetched at run time.
- npm packages are build-only, pinned exactly in `package.json` and by `package-lock.json`. Nothing from npm
  runs in Python, and `pip install` never needs Node.
- `/api/state` keys the page reads stay pinned in `test_page_and_merged_state`.
