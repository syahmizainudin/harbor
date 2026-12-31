# Harbor design

How harbor looks and how a request flows. New features, and later modules, follow it. The rules that keep files and secrets safe live in `AGENTS.md`; this file links to them rather than repeating them.

The six pages (harbor's, built from `harbor/ui/`, and the pages of cbz-webp, dl-queue, cbz-shelf, rpgm-shelf and video-shelf) share these colours and pieces, and so do the sign-in page and the extension's popup. A change here is made in all of them; each tool's `AGENTS.md` notes where its page differs.

## Front end

### Ground rules

- **One served file per page, no CDN.** CSS and JS are inline, and the page works offline. Harbor's page is static HTML in `harbor/ui/` (the shell, and one file per tab) joined into that one file by `harbor/page.py`, with `harbor/ui/app.js`, all its code, built from Svelte components in `web/` with Node and committed (`docs/plan-frontend.md`); see `AGENTS.md`, "Where page code goes". Node is a build tool only: nothing from npm runs or loads at run time. The tools' pages are one file each.
- **Dark mode comes from the colour tokens.** Never write a colour outside `:root`; use `var(--…)`. Every new piece is checked in both themes.
- **System font:** `14px/1.45 system-ui`. Monospace (`.mono`, 13px) for paths, URLs, tokens and code.
- **Redraw only what changes.** Every poll updates the tabs' state, and Svelte changes only the parts of the page that depend on what changed, so text can be selected, links hovered and forms typed in between polls.
- **The server decides, the page follows.** `applyAccess` and `can(perm)` hide what you can't use, but the check that counts is on the server (`AGENTS.md`, "Permissions").

### Colours

| Token | Light | Dark | Used for |
|---|---|---|---|
| `--bg` | `#edf1f4` | `#0d1926` | Page background |
| `--panel` | `#ffffff` | `#152536` | Panels, dialogs, buttons |
| `--field` | `#f6f8fa` | `#0f1e2d` | Inputs |
| `--text` | `#10263d` | `#e3ecf4` | Body text |
| `--muted` | `#4d6076` | `#9db0c3` | Notes, table headings, hint text in inputs |
| `--line` | `#d3dce4` | `#2a3d51` | Borders and row lines |
| `--accent` | `#1d56c9` | `#8ab4ff` | Primary buttons, links, badges |
| `--accent-text` | `#ffffff` | `#0a1b33` | Text on accent |
| `--ok` / `--warn` / `--bad` | `#14704a` / `#8f5200` / `#b32a24` | `#5fd09b` / `#f0b04e` / `#ff8d84` | Done, skipped, failed and errors |
| `--run` | `#1d56c9` | `#8ab4ff` | Running state, progress bars |
| `--chip` / `--hover` / `--bar` | `#e3ebf6` / `#eef3f9` / `#dbe4ee` | `#1e3550` / `#1b2f45` / `#263a50` | Chips, hover, progress track |
| `--hull` / `--hull-text` / `--hull-on` | `#12305a` / `#d6e4f5` / `#24497d` | `#0a1420` / `#b9cbe0` / `#1c3554` | The sidebar and the phone's bar: background, text, hover and the open tab |
| `--hull-bright` | `#ffffff` | same | The open tab's name and the logo's, on the hull |
| `--signal` / `--signal-text` | `#f2be22` / `#10263d` | same | On the hull only: **Add links**, the open tab's edge, badges over icons |
| `--flag-*` | `#1f57b8`, `#c8322b`, `#f2be22`, `#ffffff`, edge `#7c8da0` | `#3f7be0`, same, same, `#f3f6f9`, edge `#5b6f85` | The signal flags only (blue, red, yellow, white, edge) |

- **One block, the same text in every page:** between the comments `harbor colours: start` and `harbor colours: end` in `harbor/ui/shell.html` (the original), `harbor/login.html`, `extension/popup.html` and the five tools' `ui.html`. Each page is served on its own, so they can't load a shared file. `SharedColoursTests` compares the copies, and checks that text has a contrast of at least 4.5:1 on every background it is used on. A page's own colours (`--cover`, `--player`) stay outside the block.
- **To change a colour:** change `shell.html`, copy the block, release the tools, then pin them here. Until then the test fails.
- **On the hull**, `nav.side, .phone-bar` in `shell.html` gives the usual tokens other values (`--text` is `--hull-bright`, `--accent` the signal yellow, and so on). Write rules there with the usual tokens, never with a colour for light backgrounds.
- The extension's badge colour is `--accent`'s light value, written in `background.js`.
- **The logo** (`assets/logo.svg`) is an h whose arch is the harbor, with something safe inside: `--flag-blue`, white and `--signal`, flat, the same in both themes. Its lines are 8 units wide, 2 pixels in a browser tab; thinner ones blur there.

### Layout

- **Sidebar** (`nav.side`, 200px, collapses to 58px icons): the logo, **Add links** (for those with `download`), **Search**, one `.tab` per section with an icon and an optional `.badge` count, and the account or **Sign in** button at the bottom. The tabs are in groups with a gap between them: what you read, watch and play; the queues; then third-party tabs and Admin (`web/src/nav.js`). A group with no tab leaves no gap.
- **Phone** (720px and narrower): a bar at the bottom (`PhoneBar.svelte`) takes the sidebar's place, with the first four tabs you may use and **More** for the rest, Search and your account. Home has a Search button too, because signed out there may be no More. Signed out, the last place is **Sign in**. More's badge counts the jobs in the tabs behind it. The bar's buttons are not `.tab`s; they open the same tabs.
- **Activity strip** (`Activity.svelte`): one 44px line under the open tab, above the phone's bar, with what is running, what waits and how many need you. It opens a list at the right (the whole width on a phone). Not there for guests, while a book is open, or when nothing is going on, so a page must not count on its height.
- **The open tab** fills the rest. Its content sits in `.pane-inner` (at most 1100px wide, centred), as a stack of `.panel`s.
- **Every tab of harbor's own starts with `PageHead`:** its name, one line about it, and any buttons on the right.
- **Library, Video and Games start alike:** the title, how much there is, and **Folders** on the right (for those who manage them); then search, sort, **★ Favourites** and the page's own filters. Below that comes what is the page's own, such as the library tabs.
  - They are as wide as harbor's own tabs, with the title in the same place, so nothing jumps when you change tab.
  - The CSS is one block, the same text in the `ui.html` of cbz-shelf, rpgm-shelf and video-shelf, between the comments `harbor header: start` and `harbor header: end`. `SharedHeaderTests` compares them. To change it, change all three, release them, then pin them here.
  - Every control in it is 36px high. A filter that is on or off is a button with `aria-pressed`, not a tick box.
- The Library tab frames cbz-shelf's page (`/library`). While a book is open the reader takes the whole window (`body.reading`).

### Pieces

| Piece | Markup | Use it for |
|---|---|---|
| Page heading | `<PageHead title note facts>` | The top of a tab, once. `facts` is a second, smaller line on how it's running |
| Panel | `section.panel` | Each block of a tab |
| Panel heading | `.bar-head` with `<strong>` and a `.note` | A panel's title, one line on what it does, and its buttons on the right |
| Section list | `nav.sections` and `.pick` in `Admin.svelte` | Admin's sections: a list at the side, or a menu where Admin has less than 900px. Offer only the ones the user may use, neither when there's one, remember the last (`store`) |
| Sub-tabs | `nav.subtabs` of `button[role=tab][aria-selected]` | Sections of a dialog (Account). Offer only the ones the user may use, hide the bar when there's one, remember the last (`store`), load data when a sub-tab opens |
| Chips | `.stats` of `span.chip`, `<b>` for the number | Live counts and settings ("2 download(s) at a time", "night 0/1 · waiting"). A chip may hold one `button.link` action |
| Queue | `<Queue rows empty>` | A tab's jobs: filters with counts (All, Needs you, Running, Waiting, Finished) over a list of rows. What needs you comes first. The rows come from `queuerows.js`, which decides every flag, word, stage and button |
| Queue row | `<Row row open ontoggle onact>` | One job, in a queue or History: flag, name, state in words, stages when there are several, progress, one button. The name opens it, for the path, the address and the other actions. With `go`, outside a queue, the name opens the row in its own tab instead. It lays itself out by the width of the list, which needs `container-type: inline-size` |
| Signal flag | `span.flag.f-<flag>`, `aria-hidden` | A job's state, always with its word beside it: `wait` (Q), `run` (P), `done` (C), `skip` (S), `fail` (U), `you` (K), `cancel` (N). They differ by shape as well as colour |
| Menu | `<Menu items>` | Wide or rare actions beside a panel's main button |
| Table | `table`, `th` (muted, 12px), `td` | Lists of users, lanes, keys. Actions go in the last cell as `.actions` of small buttons. An empty table shows one `td.empty` row saying what will appear |
| State label | `span.state.s-<state>` | An account's state on the Admin page, uppercase in its colour. Jobs use the flag |
| Progress | `.prog > i` (width %), `.prog.indet` when size is unknown | Running jobs |
| Buttons | `button` default, `.primary` (one per form), `.small` (in tables), `.link` (inline text) | Labels are verbs: "Save lane", "Add to queue", "Sign out" |
| Form, stacked | `label` then input; `.field` (input + button); `.grid` (columns); `.row` (wrapping line); `.check` (tick box + label) | Tab forms such as Convert and Downloads |
| Form with one Save | `Settings.svelte` | Many values saved together: drafts are kept by name outside the polled state, the save bar stays in view with the number of changes, a refused value keeps its text with the reason under it. Yes or no is a tick box |
| Table of tick boxes | `.matrix`, `<span class="who">` beside each box | Roles by permission. Saves as you tick, and its note says so. The name beside the box shows only on a phone, where headings are hidden |
| Form, one line | `form.adm-form` | Admin "add or edit" rows: inputs wrap, the primary button ends the row, extras take a full line below |
| Add box | `AddBox.svelte` | The Downloads tab's one box for links and magnets: what it holds, a sentence saying what will happen (in `--warn` when something is missing), and the options behind **Change**, which open by themselves when one of them stops an add. Lines leave the box only once they are added |
| Message | `div.msg`, filled with `say(el, text, err)` | The result of an action, under its form. Errors in `--bad` |
| Dialog | `<dialog>` with `.dlg-head` (title, Close link on the right), `.dlg-body`, `.dlg-foot` (note on the left, main action on the right) | Account, sign-in, folder picker, series edit. Open with `showModal()`; size with `width: min(<px>, calc(100vw - 32px))` |
| Badge | `.badge` (hidden when empty) | Queued and running counts on a sidebar tab and in the phone's bar; set with `setBadge(tab, n)` |
| List with actions | `ul.tokens` of `li` (text left, button right) | Tokens, sessions |

### Behaviour

- **Destructive or wide actions ask first** with `confirm()`, naming the thing and the result: "Remove the lane “night”? Its queued downloads run with the Download settings instead."
- **Messages say what happened**, in a sentence: "Saved the lane “manga”. It applies now." Errors show the server's own message.
- **Remembered in the browser** (`store`, `localStorage`, prefix `cbzwebp.`): the open sub-tabs, a collapsed sidebar, form values that aren't account defaults. Never a secret unless the user ticks a box that says so (the API key).
- **The open tab** is kept for the visit only (`visit`, `sessionStorage`): reloading keeps it, and a new visit starts on Home.
- **Saved with the account:** defaults and presets, through `POST /api/account/prefs`; see `AGENTS.md`, "Per-user defaults".
- **Polling:** one `refresh()` at a time, every second on Convert and Downloads, and on Home while a job runs, every 5 seconds elsewhere or in a hidden tab, and at once after an action.
- **Signed out:** on harbor's page a 401 opens the sign-in dialog without leaving the page. The Library frame (cbz-shelf) sends the window to `/login`, which comes back to the dialog.
- **Keys:** Ctrl+K or `/` opens Search, `g` and a letter jumps to a tab (`JUMP` in `searchrows.js`). None of them acts while someone types or a dialog is open, except Ctrl+K, which works while typing.
- **Phone width:** panels and forms wrap. A wide table goes in a wrapper with `overflow-x: auto` (as the roles matrix does), so it scrolls inside its panel, never the page.

### Words

Plain and short. Name things as the user sees them ("Download lanes", "Who can use it"), never by code names. Say "downloads at once", not "workers"; "speed limit", not "rate". Notes say what something does and what happens next, in one or two sentences.

## Back end

### A request's path

Every page and API goes through cbz-webp's shared server (`serve`), in this order:

1. **Host check.** Only `127.0.0.1`, `localhost` or `HARBOR_ALLOWED_HOSTS`, which stops DNS rebinding.
2. **POST only:**
    1. The `Origin` must be the page's own or the Chrome extension's.
    2. The body must be JSON (`Content-Type: application/json`), so a cross-site form can't post.
3. **Sign-in** (`HarborSignIn.user`): a session cookie, an extension token, or a reader token (HTTP Basic, library only).
4. **Signed in:** `HarborSignIn.allows` can refuse with 403. **Signed out:** public paths and what a guest may do (`perms.guest_may`) go on. A page gets a redirect to `/login`, which opens the sign-in dialog. Anything else gets 401.
5. **The API object** for the path's prefix: `/api/` (convert), `/api/download/`, `/api/harbor/`, `/api/account/`, `/api/admin/`, `/api/history/`, `/api/library/`. Each has:
    - `state()`: its part of `GET /api/state`, merged from every API object
    - `get(action, query)`
    - `post(action, body)`, returning `(status, object)`
6. **Errors.** A `ValueError`, `KeyError`, `TypeError` or `OSError` raised inside `get` or `post` becomes 400 with its message. An API returns 403 or 404 itself where that's the meaning.

### Where code goes

| Change | Where |
|---|---|
| Queue, file, download or server logic | The tool (cbz-webp, dl-queue, cbz-shelf), released and pinned (`AGENTS.md`, "Where a change belongs") |
| A permission check on a queue action | `perms.GuardedQueueAPI`. Actions it doesn't list pass through, so a new one needs its check here |
| An admin action | `admin.AdminAPI`: check the permission, keep the no-escalation rule, write an audit line |
| A per-user setting | `accounts.PREFS` or `PRESET_FIELDS`, validated, never a secret |
| A server setting | `config.VARS` with a validator, plus `.env.example`. If admins may change it on the page, add it to `livesettings.EDITABLE` (and to `_apply` if it can change while running) |
| A schema change | One new step in `accounts.MIGRATIONS`; never drop user data |
| A new `/api/state` key the page reads | Pinned in `test_page_and_merged_state` and listed in `AGENTS.md` |

### The checklist for a new action

1. Permission checked on the server, with a test in `tests/test_permissions.py`.
2. An audit line if it changes something shared (users, roles, libraries, lanes).
3. Errors as `ValueError` with a message a person can act on.
4. Nothing secret in the answer, the state, a log or an audit line.
5. The page hides it from people who can't use it, and shows the server's message when it fails.
6. Checked in a browser in both themes, against a throwaway harbor.
