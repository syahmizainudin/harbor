# Plan: chapters and Skip intro in the video player

Status: planned 2026-12-31, from the planned-features list ("Chapters and skip intro", marked Plan it). Nothing is built. The questions at the end are open.

## What was asked

- "Chapter marks on the seek bar, and **Skip intro** where a file marks one."

## What happens today

- **video-shelf never reads chapters.** `probe.run_ffprobe` asks for `-show_format -show_streams`; chapters need `-show_chapters`. Many anime releases mark them (Prologue, OP, Episode, ED, Preview), so the information is in the files and unused.
- **The player uses the browser's own controls** (`<video controls>` in `Player.svelte`). A page can't draw on that seek bar. So "marks on the seek bar" as asked means replacing the browser's controls with our own, which is a much larger job than the rest (question 1).
- The next episode is offered when the video ends, not when the ending song starts.
- Converted copies drop chapters on purpose (`-map_chapters -1`). That doesn't matter here: a copy has the same timeline as its original, and the chapter times come from the original's probe.

## The design

**Reading them:** `-show_chapters` added to the one ffprobe call, and `probe.summarize()` keeps a list of `{start, end, title}`, capped in number and title length. It is stored in `episodes.probe` with the rest, so there is no database change.

**Files already in the library** are probed again only when they change. So each episode's stored probe gets a version number, and the next scan re-probes the ones below it, in the background, as a normal scan does. One ffprobe call per file; the page works meanwhile and simply has no chapters for a file until its turn.

**In the player:**

- A **Chapters** menu beside the Subtitles menu, listing each chapter with its time. Click to jump. The current one is marked. A file without chapters has no button.
- **Skip intro** appears while playback is inside a chapter whose name says it is an opening, and jumps to that chapter's end. It goes away after a few seconds or once the chapter is over.
- **Next episode** is offered at the start of a chapter named as the ending, when nothing but a preview follows, instead of only at the very end. Going on from there marks the episode watched; today that takes 90 % of its length (`WATCHED_AT`), which an episode with a long ending and preview never reaches.
- Keys: `[` and `]` for the previous and next chapter.

**Which names count** is one small table in the page, tested in video-shelf's `web/test/`:

| Counts as | Names (any case, with or without a number) |
|---|---|
| Opening | OP, Opening, Intro, Opening Credits |
| Ending | ED, Ending, Credits, Ending Credits, Outro |
| Ignored | Chapter 1, Chapter 01, 00:00:00.000 and other names that say nothing |

**Nothing is guessed.** A file with no chapters, or with chapters named "Chapter 3", gets the list (or nothing) and no Skip intro. Finding an intro by comparing the sound of episodes is a different, much bigger feature and is not part of this.

**Guests and permissions:** the chapters travel in the `episode` answer the player already asks for, so there is no new action, no new guest rule and no new permission. Videos watched while they arrive have no chapters until the whole file is here, like their subtitles.

## Phases

1. **video-shelf:** the probe, the version and re-probe, the Chapters menu, Skip intro and the earlier Next episode. One release. Checked with generated clips that carry chapters (`ffmpeg -f ffmetadata`), and on one real file with an OP chapter before release.
2. **harbor:** the pin. `tests/test_video_tab.py`'s fake probe gains a chapter list so the answer's shape is pinned.
3. **Only if question 1 says so:** our own controls, with marks on the seek bar.

## Questions

1. **Marks on the seek bar.** Recommended: not now; a Chapters menu and Skip intro give most of the value with the browser's controls kept. Alternative: build our own controls (play, seek, volume, fullscreen, picture-in-picture, subtitles, keys, touch), which every browser and the phone would then need checking against.
2. **Skip automatically?** Recommended: a button you press. Alternative: a per-account switch, "Always skip openings", off by default.
3. **Your own times for a series without chapters.** Recommended: not now. Alternative: someone with `video.manage` types "intro from 1:30 to 3:00" for a season, used when a file has no chapters.
