# Plan: a new design for harbor's page

Status: direction chosen 2026-12-30 ("A: Sidebar", from a clickable mock-up of two directions). All seven steps are built: steps 1 to 6 were released 2026-12-31 in harbor 0.14.0, and step 7 the same day in harbor 0.15.0.

## What was asked

- "Come up with a new design for harbor that is more modern and functional."

## What is wrong today

Measured on harbor 0.13.0 with sample data, in a 1280 × 800 window and on a 390 px phone screen:

| Where | Problem |
|---|---|
| Phone | The tab bar is 871 px wide. Library, Games, Video, Admin and the account button start off-screen, and nothing says so |
| Download | Two link boxes. The Real-Debrid one takes its folder, lane and "Then" from the form above it |
| Download | The queue starts 896 px down the page, 1,611 px on a phone |
| Queues | A failed job looks like any other row, and there is no filter. Folder paths take more room than file names |
| Queues | A download and its conversion are two rows in two tabs, joined only by a note |
| Admin | Eight sub-tabs (three lines of them on a phone), a Save button on every setting, `true`/`false` menus |
| Library, Games, Video | Three different headers. Harbor's own tabs have none |

## The design

- **Sidebar** in groups: Home, Library, Video, Games; then Downloads, Convert; then third-party tabs and Admin. A group with nothing in it isn't there. **Add links** at the top opens Downloads with the cursor in the box; only for those with `download`.
- **Phone:** a bar at the bottom with the first four tabs you may use, and **More** for the rest and your account. Signed out, the last place is **Sign in**.
- **Every tab starts the same way:** its name, one line about it, its buttons on the right.
- **Downloads has one box** for links and magnets. It says what it found ("4 downloads and 1 magnet for your Real-Debrid account"), and one sentence says what will happen ("Save to …, then convert to WebP at 80%. No API key, default lane."). **Change** opens the options.
- **One kind of queue row** in Downloads and Convert: state, name, stage (Real-Debrid, Download, Convert), progress, one action. The full path and address show when you open the row. Filters: All, Needs you, Running, Waiting, Finished.
- **Needs you** means failed, or waiting for you to choose files. It comes first on Home and in both queues.
- **Activity strip** along the bottom of every tab: what is running, and how many need you. It opens a list at the side.
- **Admin** has a list of sections at the side (a menu on a phone). Settings have tick boxes and one **Save changes** for everything you changed.
- **States are small signal flags** with the word beside them, so they differ by shape as well as colour: waiting is Q (plain yellow), running P, done C, failed U, needs you K, skipped S.

### Weak points, accepted

- A download and its conversion stay in two tabs, because Convert also takes files that were never downloaded.
- The queue sits lower while the options are open.
- After Real-Debrid hands a file over, its row is replaced by a new one for the download, closed if you had it open. The download still shows Real-Debrid as its first stage (`auth_ref` is `debrid`), but `/api/state` doesn't say which magnet it came from. Linking them would be server work; left out.

## Rules for every step

- No new setting, permission, database or `/api/state` key. The page keeps asking the same APIs, and the server's checks stay the ones that count.
- Nothing the page can do today is lost. The mock-up didn't draw the items below; each one has a place in a step.
- System font. An embedded one would have to be copied into every page.
- Polls update only what changed. Text being typed, an open row and ticked files all survive a poll.
- No `HARBOR_` name, key or address appears that doesn't appear today.
- `docs/design.md` changes in the same step as the page.
- Checked in a browser before each release: both themes, phone width, signed out, a Reader, accounts off, each module off, a third-party tab, an empty harbor.

| Not in the mock-up | Where it goes | Step |
|---|---|---|
| Key as a header or query parameter, typing a key, remembering it | Options, shown when that key choice is picked | 2 |
| Saving and deleting a preset | Options, beside the preset menu | 2 |
| Choosing the games folder | Options, when Then is Add to Games | 2 |
| Real-Debrid key set-up | In place of the magnet count, when you paste a magnet and have no key saved | 2 |
| Lane counts and pausing a lane | A line above the queue, one entry per lane | 3 |
| Cancel all, Clear finished, History | A menu beside Pause (**More**); History stays at the end of the tab | 3 |
| Watch folders, conversions at once, space saved | The line under the Convert title | 3 |
| Remove on Real-Debrid items | The row's action, or inside the open row when it has another (Choose files, Retry, Play) | 3 |

## Steps

Each step is a release of its own. Steps 1 to 5 touch only this repo and keep today's colours, so the framed pages don't clash with the shell in the meantime.

1. **The shell and the phone bar** (built). The grouped sidebar, the page headers, the bottom bar with More, and Add links.
   - Files: `harbor/ui/shell.html` and the tab files, `tabs.js`, `SideAccount.svelte`, and a new component for the bottom bar.
   - Keep the `tab-<name>`, `pane-<name>` and `badge-<name>` ids: `tabs.js`, the queues and `tests/test_page.py` use them.
   - The tab is still called Download, as in the README and the Chrome extension. Step 2 renames it Downloads.
   - Add links is in Home's header on a phone, where there is no sidebar.
   - The open reader still takes the whole window (`body.reading`), on a phone too.
   - Tests: which four tabs a phone shows for an admin, a Reader and a guest, and with modules off, in `web/test/`.
2. **One add box on Downloads** (built). `AddBox.svelte` takes both kinds of link (its logic is `addbox.js`); what Real-Debrid is fetching had a list of its own until step 3.
   - Magnets go to `/api/debrid/add` and links to `/api/download/add`, as today. A line that isn't a magnet goes to Real-Debrid only when you pick "Fetch links with Real-Debrid" in the options, because a file-host link looks like any other. That choice lasts until the page reloads, and isn't in presets.
   - **Watch without saving** shows under today's rule (`debrid.watch`), for magnets and for links you send to Real-Debrid. Ordinary links in the box stay there, with a message.
   - When one of the two requests fails, its lines stay in the box and the message says which were added.
   - Without `debrid.use`, or with Debrid off, a magnet gets a message and is not sent as a download.
   - Tests: sorting the lines, `{1..20}` and the summary sentence, in `web/test/`.
3. **The queue rows** (built). `Queue.svelte`, `Row.svelte` and `queuerows.js`. One row component for downloads, conversions and Real-Debrid items, with filters and flags; `History.svelte` takes the same look.
   - "Stage" comes from `linked_id` and the convert job. Rows are keyed by kind and id, because the lists have ids of their own. A download that converts takes on its conversion's state and button, so Retry never downloads a file again that is already here.
   - Cancelled has a flag of its own (N, blue and white checks) and counts as Finished.
   - Tests: the stage, the filters and "needs you" for each state, in `web/test/`.
4. **The activity strip, and Needs you on Home** (built). `Activity.svelte`, and `activity()` in `queuerows.js`. Both read the state `poll.js` already hands out, and use the row logic of step 3.
   - Hidden for guests, while reading, and when nothing is queued, running or needs you. Outside Downloads, Convert and Home it follows the 5-second poll.
   - Whose jobs: the ones Downloads and Convert show you.
   - A download whose conversion failed needs you in both queues: count and list it once here.
   - Outside the queues, rows don't open: a name, and **Choose files**, open the queue with that row open, so one magnet never has two file choosers.
   - A failed job keeps the strip on every tab until it's retried or cleared, and only someone with `jobs.see_all` can clear.
   - The list closes by itself when nothing is left or you go to another tab. It holds 30 rows.
5. **Admin** (built). `Settings.svelte` with `settingrows.js`, and the layout in `Admin.svelte`. The section list, tick boxes, and one Save changes.
   - Settings are saved one by one through today's action, so each is checked and audited as now. If one is refused, the others stay saved, and that field keeps its text and shows the server's message.
   - On a phone, the tick boxes in Roles, Library access and Video guests lose their role names today, because table headings are hidden there. Each box gets its role's name beside it. The roles' Rename, Remove and member counts were hidden with those headings, so a phone gets a list of roles above the matrix; the lanes' numbers say what they are.
   - The list is at the side when Admin has 900px or more for itself, so a collapsed sidebar counts; otherwise it's a menu.
   - **Default** is a change like any other, sent as an empty value when you save. Roles, Library access and Video guests still save as you tick, and say so.
   - Locked settings and "restart harbor to use it" stay as they are.
6. **The new colours, in every page at once** (built). Harbor (`shell.html`, `login.html`, `extension/popup.html`) and the pages of cbz-webp, dl-queue, cbz-shelf, rpgm-shelf and video-shelf.
   - The five tools are released first and pinned here in one harbor release.
   - Text contrast is at least 4.5:1 in both themes.
   - The extension's `version` goes up, and users reload it.
   - The shared block holds colours only. Buttons, inputs and headings differ in size from page to page, so sharing those moves things about: that belongs with the headers in step 7.
   - The sidebar and the phone's bar are navy in both themes, and yellow is kept for **Add links** and what is open there.
   - Contrast was measured on the pages as drawn, not only from the table. That found the browser's own grey for hint text, which was too faint in every page and is now in the block.
7. **The same header in Library, Games and Video** (built). Title, count, search, sort, favourites and folders in one order and size. One release each in cbz-shelf, rpgm-shelf and video-shelf, in any order.
   - Harbor pins the three together, because a test here compares their header.
   - Library is now as wide as the other tabs (1100px, was 1240px), so the title stays in place between tabs. A wide window shows about one cover fewer in each row.
   - Library's tabs moved under the filters, and show only with two or more libraries. Its heading is **Library**, without the tool's logo.
   - In Video, search and filters moved above Continue watching, which is hidden while searching.

If only the measured problems matter, stop after step 3: the phone bar, the single box and the queue are done by then.

## Sharing the look

Each tool is installed on its own and serves one file, so the pages can't load a shared stylesheet.

- The colours are one block of CSS between two marker comments, the same text in every page.
- The copy in harbor's `shell.html` is the original. A tool's own colours (`--cover`, `--player`) stay outside the block.
- A test here compares the block in harbor's page with the one in its sign-in page, the extension's popup and each installed tool, as `SharedCodeInStepTests` does for the shared Python code.

## Left out

- **A light/dark switch.** The mock-up had one so both themes could be seen. Harbor follows the system setting, and a switch would have to reach every framed page.
- **The merged Activity board** (direction B). A long queue makes a very long board, and Admin and third-party tabs had no place in it.
- **Charts.** Nothing asked for needs one.
