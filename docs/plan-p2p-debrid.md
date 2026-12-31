# Plan: p2p and debrid

Status: decided 2026-12-29 (see "Decisions" at the end), from the planned-features Inbox. Phase 1 (fetching) is built and released 2026-12-30 in harbor 0.9.0, tested only against a stand-in server written from Real-Debrid's documentation. Phase 0's test on a real account can't happen yet (no account to test with). **Phase 2 (streaming) was built anyway on 2026-12-30** (harbor 0.13.0), the user's choice, tested only against the stand-in; its design is under "Phase 2: how streaming works".

What phase 1 does differently from the text below: the hook in dl-queue is `url_for`, asked for downloads that carry a reference (`auth_ref`); the key is an ordinary saved site key for `api.real-debrid.com`; a download keeps Real-Debrid's own link (`https://real-debrid.com/d/…`, or the file-host link), which only its owner's account can turn into a file; harbor never removes a torrent there, so the interface has no `remove`; and you see only your own waiting list, even with `jobs.see_all`.

## What was asked

- "Add streaming function for p2p and debrid."
- This changes the decision of 2026-12-24 in `docs/plan-video.md` that Video plays your own files on disk and isn't a catalog of outside services (Q2 below).

## Words

- **P2P**: BitTorrent. Pieces of a file come from other people's computers, and yours normally sends pieces back.
- **Debrid service**: a paid service that fetches a torrent or a file-host link on its own servers, then gives you an ordinary HTTPS link to the result. Your computer never joins the torrent.
- **Magnet**: a `magnet:?xt=urn:btih:…` link naming a torrent by its hash.

## The main choice: fetch, or stream (Q1)

| | Fetch, then watch | Stream |
|---|---|---|
| What happens | The file is downloaded into a video folder and appears in Video | It plays while it arrives, before the whole file is here |
| Wait before watching | The whole download | Seconds, if the service already has the file |
| Disk | The whole file, kept | A cache with a limit |
| Subtitles, sound conversion, thumbnails | All work as they do today | Each reads the **whole** file today, so each needs a new way or waits for the end |
| New code | A small client, and one hook in dl-queue | That, plus a new kind of response in the shared server and remote episodes in video-shelf |

**Recommended: build fetching first, measure streaming with a prototype, then decide.** Fetching isn't what "streaming" means, but streaming needs every part of it (the account key, adding a link, picking files, waiting for the service), so none of it is thrown away.

### Why streaming is more than a link in the player

- **Harbor's page makes no outside requests**, so `<video>` can't be pointed at the service's link. The bytes must come through harbor.
- **The link is a secret** (see "Secrets"), which is a second reason not to give it to the browser.
- **`FileBody` serves a local file** of known size. A remote one needs a new body type in cbz-webp's shared server, and the same code in dl-queue (`SharedCodeInStepTests`).
- **video-shelf never plays a file it hasn't probed.** ffprobe can read over HTTP, but its command line is visible to every program on the computer, so it must be given a harbor address on 127.0.0.1, never the real link.
- **The sound may not play.** AC3 is silent in Chrome, and the MP4 copy that fixes it is made from the whole file.

The likely shape is a cache file filled by Range requests, starting wherever the player is. Subtitles and conversion then use the finished file.

## Debrid

### What the services offer (their own docs, read 2026-12-29)

| | Real-Debrid | TorBox | AllDebrid | Premiumize |
|---|---|---|---|---|
| Add a magnet | `torrents/addMagnet`, then `selectFiles` | `createtorrent` | `magnet/upload` | `transfer/directdl` answers with links directly |
| Get the link | `unrestrict/link` | `requestdl` (a link must be used within hours) | `link/unlock` | in that same answer |
| "Do you have it already?" | No: `instantAvailability` is commented out of the docs page | `checkcached` | Nothing found | `cache/check` |
| Limit | 250 requests a minute | 300 a minute, and 60 uncached torrents an hour | 12 a second, 600 a minute | Fair-use points |
| Key | `Authorization: Bearer` | `Bearer`, but `requestdl` takes it **in the URL** | `Bearer` | `Bearer` |

- **AllDebrid refuses servers and some VPNs** (`NO_SERVER`). At home that's fine. It matters if harbor moves to a rented machine.
- They differ enough that each needs its own client. Build one, for Real-Debrid (Q3), behind a small interface: `add(link)`, `status(id)`, `files(id)`, `link(file)`, `remove(id)`.

Sources: [Real-Debrid](https://api.real-debrid.com/), [TorBox](https://api.torbox.app/openapi.json), [AllDebrid](https://docs.alldebrid.com/), [Premiumize](https://www.premiumize.me/api).

### Real-Debrid in detail

- **Statuses** of a torrent: `magnet_conversion`, `waiting_files_selection`, `queued`, `downloading`, `compressing`, `uploading`, `downloaded`; and the failures `magnet_error`, `error`, `virus`, `dead`.
- `torrents/info/{id}` gives the files (`id`, `path`, `bytes`) and, once downloaded, `links`. Each link goes through `unrestrict/link`, whose `download` is the real address.
- `unrestrict/link` also says how many connections a file may use (`chunks`). dl-queue uses one.
- **A link may not be one file.** Results have a `split` size, and the service can pack several files into one. The prototype checks what a normal pick gives.
- Refused requests count toward the 250 a minute, and hammering it gets you blocked for a while. So: one poller, slow, and it backs off on a 429.
- Its docs warn against using the private token in public apps and offer a device sign-in (OAuth2) that never shows the token. Phase 1 starts with the token, kept like any site key; the device sign-in is a possible later step.

### How a fetch goes

1. On the Download tab you paste a magnet or a file-host link.
2. Harbor adds it there and shows the files. You pick which ones.
3. **The service fetches it.** This can take seconds or hours, so it mustn't hold a download worker. One thread asks about all waiting items, well inside the limits.
4. When it's ready, each picked file becomes an ordinary dl-queue download: lanes, speed limit, quiet hours, retries and history all apply.
5. A file saved in a video folder is indexed at once by `file.kept`, as today.

### Where the code goes

- **dl-queue:** a hook beside `auth_for` that turns a job's stored reference into a real URL **at each attempt**. Links expire, so a retry or a restart needs a fresh one. The job keeps the reference and never the link.
- **harbor:** a built-in module `debrid`, off by default (`HARBOR_DEBRID`), with the client, the waiting list, its API and its part of the Download tab. No new dependency: it's plain HTTPS and JSON.
- **video-shelf:** nothing until streaming.

### Secrets

The site-key rules apply (`docs/plan-site-credentials.md`), and a resolved link counts as a secret too: whoever has it can use your account's traffic, and a TorBox one can carry the key itself.

- The key is each account's own, encrypted with `secret.key`, and never sent back to the page (Q4).
- Neither key nor resolved link appears in `/api/state`, history, the saved-jobs file, the audit log, a message, or a program's command line.
- Error text needs care: `HTTPError`, ffmpeg and ffprobe can all repeat a URL. Messages are written by harbor, never passed through.
- The magnet itself says what you're fetching. Only the job's owner and people with `jobs.see_all` see it, as with URLs today.

### Who may use it

- A new permission `debrid.use`, given to no role but Admin at first. It needs `download` as well.
- Never guests, and never the Chrome extension's token until that's asked for.
- `GuardedQueueAPI` passes unlisted actions through, so the check must be written explicitly, with a test.

### No search

Harbor takes a link you paste. It has no index of torrents, no search and no add-on for one. Use it for things you have the right to download.

## P2P

P2P does the same job without a paid service, at a price:

- **Your IP address is visible** to everyone sharing that torrent, and to its trackers.
- **You normally upload** what you download. Turning that off is possible, but some peers then send slowly or not at all.
- **Speed depends on who is sharing.** Old or rare files may never finish.
- **This computer runs WSL2.** Behind its usual network setup other peers can't connect in, so only outgoing connections work. That's enough for well-shared torrents.

### The engine

| | Fits? |
|---|---|
| **rqbit** (a separate program, 9.1.0, about 29 MB) | Best fit. HTTP API on 127.0.0.1, streams a file with Range and fetches the pieces being watched first. Can turn uploading off (`--disable-upload`), use only one network device such as a VPN's (`--bind-device`), or use a SOCKS proxy |
| **libtorrent** (a Python package, 2.1.3) | The most mature, but a compiled dependency of about 8 MB, with no PyPI package for Python 3.14, which harbor's CI tests |
| **TorrServer** (a separate program, about 65 MB) | Made for streaming, but GPL-3.0, larger, and with more features than needed |

If it's built: rqbit as an optional program harbor starts and stops, checked by `harbor doctor` as ffmpeg is. Its API can add and delete torrents, so it listens on 127.0.0.1 with a password made at each start, and the page never talks to it. Its router port-forwarding (on by default) is turned off.

**With a VPN, `--bind-device` is the safety rule:** if the VPN drops, the torrent stops instead of carrying on over your own address. Harbor would refuse to start p2p when the named device is missing.

## Phases

- **Phase 0: prototype.** With your account and a freely shared file (a Linux image, a Blender film): add, wait, resolve, then measure how fast a link starts, whether it accepts Range requests, how long ffprobe takes over it, and whether seeking is smooth. Needs your key, which you put in a file yourself. Throwaway code, nothing in harbor.
- **Phase 1: fetch through debrid.** dl-queue's hook, the `debrid` module, the Download tab part. One service.
- **Phase 2: stream**, only if phase 0's numbers are good. The shared server's new body, the cache file, remote episodes in video-shelf.
- **Phase 3: p2p** through rqbit, if still wanted (Q5). It uses phase 1's file picker and phase 2's cache.

Tests use a stand-in server written from the docs, as the online lookup does, and never a real service, key or torrent.

## Phase 2: how streaming works

**What you see.** Beside **Fetch**, a **Watch** button. The files you pick are listed with **Play**, which opens them in the Video tab while they still arrive. They live in a cache with a limit, not in your folders: to keep one, fetch it.

**One cache file per video, with holes.** video-shelf makes it the full size at once and fills it by Range requests over one connection: the start, the end (where MP4s often keep their index), then on from wherever the player is. A player that jumps moves the connection there; afterwards the gaps are filled. Filling stops when nobody has watched for five minutes and goes on when somebody does.

**Nothing sees the real address but the one function that fetches.** ffprobe reads the cache file once its start and end are there, so it needs no address at all. That replaces the local HTTP address planned above.

**What waits for the whole file:** subtitles inside it, and conversion (AC3 sound, a picture the device can't decode). When it has all arrived they work as for any file.

| Repo | Change |
|---|---|
| cbz-webp, dl-queue | `FileBody.open()`: the shared server reads a body through it, so a host can give one that waits for bytes |
| video-shelf | `remote.py` (`Remotes`): the cache, the fetching, the limit. Their ids are negative, so they can't be mistaken for an episode of the library. The player waits, and shows how much has arrived |
| harbor | Video: `HARBOR_VIDEO_REMOTE`, the space in GB; 0, off, by default. Debrid: **Watch**, handed to Video by the events `video.remote`, `video.remotes` and `video.remote_remove` |

**Who.** A stream belongs to the account that started it; for everybody else, admins and guests included, it doesn't exist (404). Starting one needs `debrid.use`, `download` and `video.watch`.

**Not in the first version:**

- The list is in memory, so a restart empties it, the place you had reached too.
- The speed limit and quiet hours are the download queue's and don't apply.
- Subtitles before the whole file is there.
- "Keep this file" (it would save fetching it twice).

**Tried** in Chrome 149 on Linux, with generated 90-second 720p clips at 6 Mbit/s and a stand-in sending 4 MB/s to each connection: MKV and MP4 (its index at the end) play with a fifth to a third of the file there, a jump to 80 s plays after 1 to 2.5 seconds, embedded subtitles come on when the file is whole, and AC3 is converted then and plays with sound. A connection that goes silent can hold up a jump for up to 15 seconds.

**What only a real account can show:** whether its links answer Range requests with 206 (without that a stream fails and says so), how long a jump takes, and whether one connection keeps up with a high bit rate.

## Decisions (2026-12-29)

The user has Real-Debrid, and took the recommendation on the rest.

1. **Fetch first.** Streaming is decided after the prototype's numbers. Not chosen: straight to streaming. **Changed 2026-12-30:** with no account to measure with, the user chose to build streaming ahead of time.
2. **Video stays your own files.** What arrives becomes a file of yours. No catalog, no search. **Changed 2026-12-30:** a video you watch while it arrives stays in a cache; only a fetched one becomes yours.
3. **The service is Real-Debrid.** Only its client is built. The small interface stays, so another could be added.
4. **Each account's own key**, encrypted like the saved site keys. Not chosen: one key in `.env`.
5. **P2P is decided after debrid works.** Still to ask then: a VPN on this computer, and whether harbor may upload.

## Not checked

- Everything about the services comes from their documentation. No account was used.
- Whether each service's links accept Range requests and several connections at once.
- rqbit has not been run here.
