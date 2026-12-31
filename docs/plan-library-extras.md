# Plan: Library extras (missing volumes, reading lists, manga details from the internet)

Status: planned 2026-12-31, from the planned-features list (three ideas marked Plan it). Nothing is built. The questions at the end are open.

## What was asked

- "Missing volumes": a series page names the numbers it lacks, and a list shows books you have twice.
- "Reading lists": your own lists across series, such as Want to read, or a reading order.
- "Manga details from the internet": an opt-in AniList lookup for plots, genres and covers, as Video has. Off by default.

All three are library behaviour, so they are built in cbz-shelf (`AGENTS.md`: "Library behaviour belongs in cbz-shelf, not here"). Harbor adds a setting, a permission check and audit lines for the lookup, and pins each release. They are independent: each is a phase that ships alone.

## Phase 1: missing volumes (small)

**What cbz-shelf knows:** every book has a `volume` and a `number`, read from `ComicInfo.xml` or the file name, and edits to them are kept. Nothing compares them today.

- On a series page, one line: "Missing: 4, 7–9". Whole numbers between the lowest and the highest you have, by volume when the books have volumes, else by number.
- **It never guesses the end.** A series that stops at 12 says nothing about 13: cbz-shelf can't know how many exist. (With phase 3 on, AniList's volume count can say "12 of 20".)
- Half numbers (10.5), specials and books without a number are ignored. A compilation folder is skipped: its numbers belong to different series.
- A filter on the series list, **Has gaps**, and a switch on the series page, **Numbering is fine**, for series whose numbers aren't a run (`library.edit`; it's a shared detail, like the other edits).
- **Twice in the library:** a list for `library.manage` of books with the same series and number, or the same name and size in two folders. It only lists them. cbz-shelf never deletes a file.

Lands in: cbz-shelf (the gaps are worked out in the series query, so hidden libraries are left out the same way), no database change except the switch. Harbor: the pin.

## Phase 2: reading lists (medium)

- **Your own lists**, each with a name and an order you set by dragging. A list holds series and single books. Every account starts with none; **Add to list** on a series or book page makes the first.
- A **Lists** entry beside Favourites, and each list opens as a page of covers in its order, with your progress on each, so a reading order shows what comes next.
- Per user, like favourites: table `lists (id, user_id, name, position)` and `list_items (list_id, kind, item_id, position)`, one migration. Removing a series or book from the library drops it from lists, as it drops favourites today.
- **Visibility is not stored in the list.** Items are joined through the same `visible` rule as every other query, so a library hidden from you later simply doesn't show, and opening one by id is still a 404.
- **Guests have no lists** (401, like favourites). Reader-app tokens can read them: each list is one more OPDS feed.
- Not audited: per-user data, like favourites and progress.

Lands in: cbz-shelf (API actions `lists`, `list-add`, `list-remove`, `list-order`, `list-rename`, `list-delete`, all under `library.read`). Harbor: the pin, a case in `tests/test_accounts.py` that guests get 401, and optionally a **Lists** row on Home later.

## Phase 3: manga details from the internet (medium)

Video already does this, and the same rules apply (`AGENTS.md`, "Online lookup"):

- **Off by default.** `HARBOR_LIBRARY_LOOKUP=anilist` turns it on, on the Settings tab as a "restart" setting. AniList needs no key.
- **What is sent:** each series' name, and nothing else. Browsers never contact AniList: cbz-shelf fetches plots, genres and covers and serves them itself, so the page still works offline.
- **What your files say wins.** The order is: your edits, then `ComicInfo.xml`, then AniList. A series is never renamed.
- A series without a clear match says **Needs a match**, and someone with `library.manage` picks one or turns the lookup off for that series. Both are audited (`library match set`, `library match cleared`).
- Asked again every 30 days, slowly (AniList's limit), in its own thread, never during a scan.
- **It only knows manga and light novels.** Western comics would need another service with a key (Comic Vine); not planned here.

**Where the code comes from:** video-shelf's `lookup.py` has the careful parts already: no redirects followed, size limits, a wait between requests, pictures only from named hosts, title matching that refuses near misses. cbz-shelf gets a copy of the AniList half, asking for `MANGA` instead of `ANIME`. A copy, not a shared package: that is how these tools share code today, and a test can compare the two files the way `SharedCodeInStepTests` does.

Lands in: cbz-shelf (`lookup.py`, a `lookups` table, the match dialog). Harbor: the setting in `config.VARS` and `livesettings`, `AuditedLibraryAPI` lines, `doctor` naming the setting, the pin. Tests stub the service; none ever asks AniList.

## Order

Phase 1 first: it is small and needs nothing else. Then 2 or 3 in either order. Each is one cbz-shelf release and one harbor pin.

## Questions

1. **Lists: private or shared?** Recommended: private, like favourites. Alternative: a list can be marked shared, so everyone who can read the library sees it (then it needs a permission and audit lines).
2. **A built-in "Want to read" list?** Recommended: no built-in list; you name your own. Alternative: every account starts with one.
3. **Missing volumes for everyone, or managers only?** Recommended: everyone who can read the series sees its gaps. Alternative: only `library.edit`, since it is about the collection, not about reading.
4. **Lookup covers.** Recommended: an AniList cover is used only when the series has no cover of its own, which is never the case for a folder with books in it, so in practice AniList adds the plot and genres. Alternative: let a manager choose the AniList cover per series.
5. **Standalone cbz-shelf.** Recommended: it gets the same `--lookup anilist` flag, as video-shelf has. Alternative: harbor only.
