<!-- The Admin tab: users, roles, library access, audit log, series, lanes and settings. Mounted into
     #adminApp in harbor/ui/admin.html. An input shows the state; when the server refuses a change, put the input
     back by hand (Svelte only writes it when the state changes). Write a leading space as {" "}. -->
<script>
  import { untrack } from "svelte";
  import { admin as adm } from "./admin.svelte.js";
  import { api, fmt, say, store } from "./core.js";
  import PageHead from "./PageHead.svelte";
  import { refresh } from "./poll.js";
  import { rateText } from "./settingrows.js";
  import Settings from "./Settings.svelte";

  const SECTIONS = [
    ["users", "Users"], ["roles", "Roles and permissions"], ["libs", "Library access"], ["video", "Video guests"], ["audit", "Audit log"],
    ["series", "Series"], ["lanes", "Download lanes"], ["settings", "Settings"],
  ];
  const msg = {}; // each section's message line, written with say()

  const can = p => adm.perms === null || adm.perms.includes(p);
  const st = $derived(adm.st);
  const users = $derived(st?.admin_users ?? []);
  const roles = $derived(st?.admin_roles ?? []);
  const permList = $derived(st?.permissions ?? []);
  const libs = $derived(st?.admin_libraries ?? null);
  const videoFolders = $derived(st?.admin_video_folders ?? null); // with Video on and roles.manage
  const others = $derived(roles.filter(r => !r.locked));
  const offered = $derived(SECTIONS.filter(([k]) => (k === "libs" ? !!libs : k === "video" ? !!videoFolders : adm.allowed[k])));
  const tab = $derived(offered.some(([k]) => k === adm.tab) ? adm.tab : offered[0]?.[0] ?? "");
  const editable = $derived(can("roles.manage"));
  const me = u => st?.account && u.name === st.account.name;

  function showSection(k) {
    if (k === tab) return;
    adm.tab = k;
    store.set("adminTab", k);
  }
  // The audit log and the series load when their section is shown, and again each time the tab opens.
  $effect(() => {
    adm.wakes;
    const t = tab;
    untrack(() => {
      if (document.getElementById("pane-admin").hidden) return;
      if (t === "audit") loadAudit();
      if (t === "series") loadSeries();
    });
  });

  async function act(action, body, where) {
    try {
      const r = await api("/api/admin/" + action, body);
      refresh();
      if (tab === "audit") loadAudit();
      return r;
    } catch (e) { say(msg[where], e.message, true); refresh(); throw e; }
  }

  /* users */
  let newName = $state(""), newPass = $state(""), newRole = $state(null);
  const addRole = $derived(newRole ?? roles.find(r => r.name === "Member")?.id);
  async function setRole(u, sel) {
    say(msg.users, "");
    try { await act("user-role", { id: u.id, role_id: +sel.value }, "users"); } catch { sel.value = u.role_id; }
    sel.blur();
  }
  async function resetPassword(u) {
    say(msg.users, "");
    const p = prompt("New password for this user (8 or more characters). They'll be signed out everywhere.");
    if (p) await act("user-password", { id: u.id, password: p }, "users").then(() => say(msg.users, "Password changed.")).catch(() => {});
  }
  async function setDisabled(u) {
    say(msg.users, "");
    await act("user-disable", { id: u.id, disabled: !u.disabled }, "users").catch(() => {});
  }
  const tails = $derived(st?.admin_tailscale); // each account's Tailscale login; only with that sign-in on
  async function linkTailscale(u) {
    say(msg.users, "");
    const login = prompt(`The Tailscale login that signs in as ${u.name}, such as alice@example.com. Leave it empty for none.`, tails[u.id]);
    if (login === null) return;
    await act("user-tailscale", { id: u.id, login }, "users")
      .then(r => say(msg.users, r.tailscale ? `${r.tailscale} now signs in as ${u.name}.` : `${u.name} has no Tailscale login.`)).catch(() => {});
  }
  async function removeUser(u) {
    say(msg.users, "");
    if (confirm(`Remove ${u.name}? Their account goes; their reading progress stays in the library database.`))
      await act("user-remove", { id: u.id }, "users").catch(() => {});
  }
  async function addUser(e) {
    e.preventDefault();
    say(msg.users, "");
    try {
      const u = await act("user-add", { name: newName, password: newPass, role_id: +addRole }, "users");
      newName = newPass = "";
      say(msg.users, `Added ${u.name} (${u.role}).`);
    } catch {}
  }

  /* roles */
  let newRoleName = $state("");
  async function togglePerm(r, key, box) {
    const next = new Set(r.perms);
    if (box.checked) next.add(key); else next.delete(key);
    say(msg.roles, "");
    try { await act("role-update", { id: r.id, perms: [...next] }, "roles"); } catch { box.checked = !box.checked; }
    box.blur();
  }
  async function renameRole(r) {
    say(msg.roles, "");
    const name = prompt("New name for this role:", r.name);
    if (name) await act("role-update", { id: r.id, name }, "roles").catch(() => {});
  }
  async function removeRole(r) {
    say(msg.roles, "");
    if (confirm(`Remove the ${r.name} role?`)) await act("role-remove", { id: r.id }, "roles").catch(() => {});
  }
  async function addRoleNamed(e) {
    e.preventDefault();
    say(msg.roles, "");
    try { await act("role-add", { name: newRoleName, perms: [] }, "roles"); newRoleName = ""; } catch {}
  }

  /* library access */
  async function libChange(lib, what, box) {
    let rs = lib.roles, guests = lib.guests;
    if (what === "guests") guests = box.checked;
    else if (what === "all") rs = box.checked ? null : others.map(r => r.id);
    else { const s = new Set(rs || []); if (box.checked) s.add(what); else s.delete(what); rs = [...s]; }
    say(msg.libs, "");
    try { await act("library-access", { id: lib.id, roles: rs, guests }, "libs"); } catch { box.checked = !box.checked; }
    box.blur();
  }

  /* video folders guests may see */
  async function videoGuests(f, box) {
    say(msg.video, "");
    try { await act("video-guests", { id: f.id, guests: box.checked }, "video"); } catch { box.checked = !box.checked; }
    box.blur();
  }

  /* audit log */
  let audit = $state.raw([]), auditTotal = $state(0), auditLoaded = $state(false);
  async function loadAudit(more = false) {
    try {
      const r = await api(`/api/admin/audit?limit=100&offset=${more ? audit.length : 0}`);
      audit = more ? audit.concat(r.items) : r.items;
      auditTotal = r.total;
      auditLoaded = true;
      say(msg.audit, "");
    } catch (e) { say(msg.audit, e.message, true); }
  }

  /* download lanes */
  const lanes = $derived(st?.admin_lanes ?? null);
  const laneRoles = $derived(st?.lane_roles ?? []);
  const live = $derived(Object.fromEntries((st?.download_lanes ?? []).map(x => [x.name, x])));
  const BLANK = { name: "", workers: 1, rate: "", hours: "", roles: null }; // roles null: every role
  let lane = $state({ ...BLANK });
  let laneName;
  const roleName = id => roles.find(r => r.id === id)?.name ?? "?";
  function laneRole(id, on) {
    const s = new Set(lane.roles || []);
    if (on) s.add(id); else s.delete(id);
    lane.roles = [...s];
  }
  async function saveLane(e) {
    e.preventDefault();
    const body = { name: lane.name.trim(), workers: parseInt(lane.workers, 10), rate: lane.rate.trim(), hours: lane.hours.trim(), roles: lane.roles };
    if (!body.name) return say(msg.lanes, "Give the lane a name.", true);
    try {
      await api("/api/admin/lane-set", body);
      say(msg.lanes, `Saved the lane “${body.name}”. It applies now.`);
      lane = { ...BLANK };
      refresh();
    } catch (err) { say(msg.lanes, err.message, true); }
  }
  function editLane(l) {
    lane = { name: l.name, workers: l.workers, rate: rateText(l.rate), hours: l.hours, roles: l.roles };
    laneName.focus();
  }
  async function removeLane(l) {
    if (!confirm(`Remove the lane “${l.name}”? Its queued downloads run with the Download settings instead.`)) return;
    try { await api("/api/admin/lane-remove", { name: l.name }); say(msg.lanes, `Removed the lane “${l.name}”.`); refresh(); }
    catch (err) { say(msg.lanes, err.message, true); }
  }
  async function pauseLane(n, name) {
    try { await api("/api/download/lane-pause", { name, paused: !n.paused }); refresh(); }
    catch (err) { say(msg.lanes, err.message, true); }
  }

  /* series */
  let series = $state.raw([]), seriesLoaded = $state(false), filter = $state("");
  const seriesShown = $derived.by(() => {
    const f = filter.trim().toLowerCase();
    return series.filter(s => !f || s.name.toLowerCase().includes(f) || (s.folder || "").toLowerCase().includes(f));
  });
  let dlg, seMsg, open = $state.raw(null);
  let se = $state({ name: "", authors: "", tags: "", summary: "" });
  const list = v => (Array.isArray(v) ? v.join(", ") : v || "");
  async function loadSeries() {
    try {
      series = (await api("/api/library/series?limit=200&sort=name")).items;
      seriesLoaded = true;
    } catch (e) { say(msg.series, e.message, true); }
  }
  async function editSeries(s) {
    try { open = await api("/api/library/series-detail?id=" + s.id); } catch (err) { return say(msg.series, err.message, true); }
    const u = open.user || {};
    se = { name: u.name || "", authors: list(u.authors), tags: list(u.tags), summary: u.summary || "" };
    say(seMsg, "");
    dlg.showModal();
  }
  async function saveSeries() {
    const changes = {};
    for (const f of ["name", "authors", "tags", "summary"]) {
      const v = se[f].trim();
      changes[f] = v === "" ? null : v;
    }
    try {
      await api("/api/library/edit-series", { id: open.id, changes });
      dlg.close();
      loadSeries();
      const frame = document.getElementById("libFrame");
      if (frame?.src) frame.contentWindow?.location.reload();
    } catch (e) { say(seMsg, e.message, true); }
  }
</script>

<PageHead title="Admin" note="Who can use what, and how harbor runs." />

<div class="admin"><div class="cols" class:only={offered.length < 2}>
<nav class="sections" aria-label="Admin sections">
  {#each offered as [key, label] (key)}
    <button aria-current={key === tab ? "page" : undefined} onclick={() => showSection(key)}>{label}{#if key === "settings" && adm.unsaved}{" "}<span class="badge" title="Changes not saved">{adm.unsaved}</span>{/if}</button>
  {/each}
</nav>
<label class="pick">Section
  <select value={tab} onchange={e => showSection(e.target.value)}>
    {#each offered as [key, label] (key)}<option value={key}>{label}{key === "settings" && adm.unsaved ? ` (${adm.unsaved} not saved)` : ""}</option>{/each}
  </select>
</label>
<div class="part">

<section class="panel" hidden={tab !== "users"}>
  <div class="bar-head"><strong>Users</strong></div>
  <table>
    <thead><tr><th>Name</th><th>Role</th><th>Status</th><th></th></tr></thead>
    <tbody>
      {#each users as u (u.id)}
        <tr>
          <td>{u.name}{#if me(u)}{" "}<span class="note">(you)</span>{/if}{#if tails?.[u.id]}<br><span class="note">Tailscale: {tails[u.id]}</span>{/if}</td>
          <td><select aria-label="Role of {u.name}" value={u.role_id} onchange={e => setRole(u, e.target)}>
            {#each roles as r (r.id)}<option value={r.id} disabled={!r.perms.every(can)}>{r.name}</option>{/each}
          </select></td>
          <td>{#if u.disabled}<span class="state s-cancelled">disabled</span>{:else}<span class="state s-done">active</span>{/if}</td>
          <td class="actions">
            <button class="small" onclick={() => resetPassword(u)}>Reset password</button>
            {#if tails}<button class="small" onclick={() => linkTailscale(u)}>Tailscale login</button>{/if}
            {#if !me(u)}
              <button class="small" onclick={() => setDisabled(u)}>{u.disabled ? "Enable" : "Disable"}</button>
              <button class="small" onclick={() => removeUser(u)}>Remove</button>
            {/if}
          </td>
        </tr>
      {:else}
        <tr><td colspan="4" class="empty">No users.</td></tr>
      {/each}
    </tbody>
  </table>
  <form class="adm-form" autocomplete="off" onsubmit={addUser}>
    <input type="text" placeholder="New user's name" aria-label="Name" bind:value={newName}>
    <input type="password" placeholder="Password (8 or more characters)" autocomplete="new-password" aria-label="Password" bind:value={newPass}>
    <select aria-label="Role" value={addRole} onchange={e => (newRole = +e.target.value)}>
      {#each roles as r (r.id)}<option value={r.id} disabled={!r.perms.every(can)}>{r.name}</option>{/each}
    </select>
    <button class="primary">Add user</button>
  </form>
  <div class="msg" bind:this={msg.users}></div>
</section>

<section class="panel" hidden={tab !== "roles"}>
  <div class="bar-head"><strong>Roles and permissions</strong><span class="note">Changes save as you tick. Admin always has everything.</span></div>
  <ul class="role-list">
    {#each roles as r (r.id)}
      <li><span>{r.name} <span class="note">{r.members} member{r.members === 1 ? "" : "s"}</span></span>
        {#if !r.locked && editable}<span><button class="link" aria-label="Rename {r.name}" onclick={() => renameRole(r)}>Rename</button><button class="link" aria-label="Remove {r.name}" onclick={() => removeRole(r)}>Remove</button></span>{/if}</li>
    {/each}
  </ul>
  <div style="overflow-x:auto"><table class="matrix">
    <thead><tr><th>Permission</th>
      {#each roles as r (r.id)}
        <th><span class="rname">{r.name}</span>
          <span class="note">{r.members} member{r.members === 1 ? "" : "s"}</span>
          {#if !r.locked && editable}<br><button class="link small" onclick={() => renameRole(r)}>Rename</button><button class="link small" onclick={() => removeRole(r)}>Remove</button>{/if}
        </th>
      {/each}
    </tr></thead>
    <tbody>
      {#each permList as p (p.key)}
        <tr><td>{p.label}<br><span class="note mono">{p.key}</span></td>
          {#each roles as r (r.id)}
            <td><label><input type="checkbox" aria-label="{r.name}: {p.label}" checked={r.perms.includes(p.key)}
              disabled={r.locked || !editable || !can(p.key) || !r.perms.every(can)} onchange={e => togglePerm(r, p.key, e.target)}><span class="who">{r.name}</span></label></td>
          {/each}
        </tr>
      {/each}
    </tbody>
  </table></div>
  <form class="adm-form" autocomplete="off" hidden={!editable} onsubmit={addRoleNamed}>
    <input type="text" placeholder="New role's name" aria-label="Role name" bind:value={newRoleName}>
    <button>Add role</button>
  </form>
  <div class="msg" bind:this={msg.roles}></div>
</section>

<section class="panel" hidden={tab !== "libs"}>
  <div class="bar-head"><strong>Library access</strong><span class="note">Who can see each library. Changes save as you tick. Admin always sees all of them. Libraries are added in the Library tab, under Folders → Libraries…</span></div>
  <div style="overflow-x:auto"><table class="matrix">
    <thead><tr><th>Library</th><th><span class="rname">Every role</span><span class="note">with Read the library</span></th>
      {#each others as r (r.id)}<th><span class="rname">{r.name}</span></th>{/each}
      <th><span class="rname">Guests</span><span class="note">signed out</span></th></tr></thead>
    <tbody>
      {#each libs ?? [] as l (l.id)}
        <tr><td>{l.name}</td>
          <td><label><input type="checkbox" aria-label="{l.name}: every role" checked={l.roles === null} onchange={e => libChange(l, "all", e.target)}><span class="who">Every role</span></label></td>
          {#each others as r (r.id)}
            <td><label><input type="checkbox" aria-label="{l.name}: {r.name}" checked={l.roles === null || l.roles.includes(r.id)}
              disabled={l.roles === null || !r.perms.every(can)} onchange={e => libChange(l, r.id, e.target)}><span class="who">{r.name}</span></label></td>
          {/each}
          <td><label><input type="checkbox" aria-label="{l.name}: guests" checked={l.guests} onchange={e => libChange(l, "guests", e.target)}><span class="who">Guests</span></label></td>
        </tr>
      {:else}
        <tr><td class="empty">No libraries.</td></tr>
      {/each}
    </tbody>
  </table></div>
  <div class="msg" bind:this={msg.libs}></div>
</section>

<section class="panel" hidden={tab !== "video"}>
  <div class="bar-head"><strong>Video guests</strong><span class="note">Which video folders signed-out visitors can watch. Changes save as you tick. Everyone signed in with Watch videos sees all of them. Folders are added in the Video tab, under Folders.</span></div>
  <div style="overflow-x:auto"><table class="matrix">
    <thead><tr><th>Video folder</th><th><span class="rname">Guests</span><span class="note">signed out</span></th></tr></thead>
    <tbody>
      {#each videoFolders ?? [] as f (f.id)}
        <tr><td class="mono" title={f.path ?? ""}>{f.path ?? f.name}</td>
          <td><label><input type="checkbox" aria-label="{f.name}: guests" checked={f.guests} onchange={e => videoGuests(f, e.target)}><span class="who">Guests</span></label></td></tr>
      {:else}
        <tr><td class="empty">No video folders.</td></tr>
      {/each}
    </tbody>
  </table></div>
  <div class="msg" bind:this={msg.video}></div>
</section>

<section class="panel" hidden={tab !== "audit"}>
  <div class="bar-head"><strong>Audit log</strong>
    <span class="actions"><span class="note">Sign-ins, account, role and library changes.</span> <button class="small" onclick={() => loadAudit()}>Refresh</button></span></div>
  <table class="audit">
    <thead><tr><th>When</th><th>Who</th><th>What</th><th>On</th><th>Details</th><th>From</th></tr></thead>
    <tbody>
      {#each audit as a, i (i)}
        <tr><td class="note">{new Date(a.at * 1000).toLocaleString()}</td><td>{a.actor || "—"}</td><td>{a.action}</td><td>{a.target}</td>
          <td class="note" title={a.detail}>{a.detail}</td><td class="note mono">{a.client || ""}</td></tr>
      {:else}
        <tr><td colspan="6" class="empty">{auditLoaded ? "Nothing recorded yet." : "Loading…"}</td></tr>
      {/each}
    </tbody>
  </table>
  <div class="more">{#if audit.length < auditTotal}<button class="small" onclick={() => loadAudit(true)}>Show more ({auditTotal - audit.length} left)</button>{/if}</div>
  <div class="msg" bind:this={msg.audit}></div>
</section>

<section class="panel" hidden={tab !== "lanes"}>
  <div class="bar-head"><strong>Download lanes</strong><span class="note">Each lane runs its own downloads at once, with its own speed limit and hours. The overall speed limit still covers every download, and a lane without hours follows the Download hours. A lane can be kept to some roles (Admin can always use it), and paused on its own. Changes apply at once.</span></div>
  <table>
    <thead><tr><th>Lane</th><th>At once</th><th>Speed limit</th><th>Hours</th><th>Who can use it</th><th>Now</th><th></th></tr></thead>
    <tbody>
      {#each lanes ?? [] as l (l.name)}
        {@const n = live[l.name]}
        <tr><td>{l.name}</td><td data-label="At once">{l.workers}</td>
          <td data-label="Speed limit">{#if l.rate}{fmt(l.rate)}/s{:else}<span class="note">none of its own</span>{/if}</td>
          <td data-label="Hours">{#if l.hours}{l.hours}{:else}<span class="note">as Download</span>{/if}</td>
          <td data-label="Who can use it">{#if l.roles === null}<span class="note">every role</span>{:else if l.roles.length}{l.roles.map(roleName).join(", ")}{:else}<span class="note">Admin only</span>{/if}</td>
          <td class="note">{#if n}{n.running} running, {n.queued} queued{#if n.paused}{" · "}<b>paused</b>{:else if n.waiting}{" · "}<b>waiting</b>{/if}{/if}</td>
          <td class="actions">
            {#if n}<button class="small" onclick={() => pauseLane(n, l.name)}>{n.paused ? "Resume" : "Pause"}</button>{/if}
            <button class="small" onclick={() => editLane(l)}>Edit</button>
            <button class="small" onclick={() => removeLane(l)}>Remove</button>
          </td>
        </tr>
      {:else}
        <tr><td colspan="7" class="empty">No lanes yet: every download uses the Download settings.</td></tr>
      {/each}
    </tbody>
  </table>
  <form class="adm-form" autocomplete="off" onsubmit={saveLane}>
    <input type="text" placeholder="Lane name (same name edits it)" maxlength="40" aria-label="Lane name" bind:value={lane.name} bind:this={laneName}>
    <input type="number" min="1" max="16" aria-label="Downloads at once" title="Downloads at once" style="max-width:90px" bind:value={lane.workers}>
    <input type="text" placeholder="Speed limit, e.g. 5M (empty: none)" aria-label="Speed limit" bind:value={lane.rate}>
    <input type="text" placeholder="Hours, e.g. 01:00-07:00 (empty: Download's)" aria-label="Hours" bind:value={lane.hours}>
    <button class="primary">Save lane</button>
    <div class="lane-roles" role="group" aria-label="Who can use the lane">
      <span class="note">Who can use it:</span>
      <label><input type="checkbox" checked={lane.roles === null} onchange={e => (lane.roles = e.target.checked ? null : [])}> Every role</label>
      {#each laneRoles as r (r.id)}
        <label><input type="checkbox" checked={!!lane.roles?.includes(r.id)} disabled={lane.roles === null} onchange={e => laneRole(r.id, e.target.checked)}> {r.name}</label>
      {/each}
    </div>
  </form>
  <div class="msg" bind:this={msg.lanes}></div>
</section>

<section class="panel" hidden={tab !== "settings"}>
  <div class="bar-head"><strong>Settings</strong><span class="note">Change what you like, then save it all with Save changes. A setting given in .env (or the environment) is locked: remove it there to manage it here. Some apply at once; the others are used after harbor restarts. Start-up, security and path settings, and the API key, stay in .env.</span></div>
  <Settings />
</section>

<section class="panel" hidden={tab !== "series"}>
  <div class="bar-head"><strong>Series</strong>
    <input type="text" placeholder="Filter series…" aria-label="Filter series" style="max-width:260px" bind:value={filter}></div>
  <table>
    <thead><tr><th>Name</th><th>Folder</th><th>Books</th><th></th></tr></thead>
    <tbody>
      {#each seriesShown as s (s.id)}
        <tr><td>{s.name}</td><td class="name"><span class="dir">{s.folder || ""}</span></td><td>{s.books}</td>
          <td><button class="small" onclick={() => editSeries(s)}>Edit</button></td></tr>
      {:else}
        <tr><td colspan="4" class="empty">{seriesLoaded ? `No series${filter.trim() ? " match" : " yet"}.` : "Loading…"}</td></tr>
      {/each}
    </tbody>
  </table>
  <div class="msg" bind:this={msg.series}></div>
</section>

</div>
</div></div>

<dialog class="series-dlg" aria-labelledby="seTitle" bind:this={dlg}>
  <div class="dlg-head"><strong id="seTitle" style="flex:1">Edit series{open ? `: ${open.name}` : ""}</strong><button type="button" class="link" onclick={() => dlg.close()}>Close</button></div>
  <div class="dlg-body">
    <label for="seName">Name</label><input type="text" id="seName" placeholder={open?.file_name ?? ""} bind:value={se.name}>
    <label for="seAuthors">Authors</label><input type="text" id="seAuthors" placeholder={list(open?.authors) || "Comma-separated"} bind:value={se.authors}>
    <label for="seTags">Tags</label><input type="text" id="seTags" placeholder={list(open?.tags) || "Comma-separated"} bind:value={se.tags}>
    <label for="seSummary">Summary</label><textarea id="seSummary" style="font:inherit" bind:value={se.summary}></textarea>
    <div class="note" style="margin-top:6px">Everyone sees these. Empty a field to go back to the folder name and the books' own details.</div>
    <div class="msg" bind:this={seMsg}></div>
  </div>
  <div class="dlg-foot"><span class="note mono">{open?.folder ?? ""}</span><button class="primary" onclick={saveSeries}>Save</button></div>
</dialog>

<style>
  /* The sections beside the open one; a menu above it where the page is too narrow for both. The page's own
     width decides, so a collapsed sidebar counts. */
  .admin { container: admin / inline-size; }
  .cols { display: grid; grid-template-columns: 180px minmax(0, 1fr); gap: 20px; align-items: start; }
  .cols.only { grid-template-columns: minmax(0, 1fr); }
  .cols.only .sections, .cols.only .pick { display: none; }
  .sections { position: sticky; top: 16px; display: flex; flex-direction: column; gap: 2px; }
  .sections button { display: flex; justify-content: space-between; align-items: center; border: none; background: none; padding: 8px 10px;
                     color: var(--muted); text-align: left; font-weight: 600; }
  .sections button:hover { background: var(--hover); filter: none; }
  .sections button[aria-current] { color: var(--text); background: var(--chip); box-shadow: inset 3px 0 0 var(--accent); }
  .pick { display: none; }
  .audit td:nth-child(4), .audit td:nth-child(5) { overflow-wrap: anywhere; }  /* a long path in the details must not widen the page */
  @container admin (max-width: 899px) {
    .cols { grid-template-columns: minmax(0, 1fr); gap: 12px; }
    .sections { display: none; }
    .cols:not(.only) .pick { display: flex; align-items: center; gap: 10px; margin: 0; }
    .pick select { flex: 1; min-width: 0; max-width: 320px; }
  }
  .matrix label { display: inline-flex; align-items: center; gap: 6px; margin: 0; font-weight: 400; }
  .matrix .who, .role-list { display: none; }
  .matrix { border-collapse: collapse; }
  .matrix th, .matrix td { padding: 6px 10px; border-top: 1px solid var(--line); text-align: center; white-space: nowrap; }
  .matrix th:first-child, .matrix td:first-child { text-align: left; white-space: normal; }
  .matrix thead th { vertical-align: bottom; border-top: none; }
  .matrix .rname { display: block; color: var(--text); font-size: 13px; }
  .adm-form { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; align-items: center; }
  .adm-form input { flex: 1; min-width: 140px; }
  .series-dlg { width: min(560px, calc(100vw - 32px)); }
  .series-dlg label { margin: 10px 0 4px; }
  .series-dlg input, .series-dlg textarea { width: 100%; }
  .lane-roles { display: flex; flex-wrap: wrap; gap: 4px 14px; align-items: center; flex-basis: 100%; font-size: 13px; }
  .lane-roles label { display: inline-flex; gap: 5px; align-items: center; font-weight: normal; }
  .lane-roles input { width: auto; flex: none; min-width: 0; margin: 0; }
  /* A phone hides table headings, so each box says whose it is, and the roles' buttons move to a list. */
  @media (max-width: 720px) {
    .matrix tr { display: flex; flex-wrap: wrap; gap: 4px 18px; }
    .matrix td { border: none; padding: 4px 0; white-space: normal; }
    .matrix td:first-child { flex: 0 0 100%; }
    .matrix .who { display: inline; }
    .matrix input { width: 18px; height: 18px; margin: 0; }
    .role-list { display: block; list-style: none; margin: 0 0 12px; padding: 0; }
    .role-list li { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 6px 0; border-top: 1px solid var(--line); }
    [data-label]::before { content: attr(data-label) ": "; color: var(--muted); font-size: 12px; }
  }
</style>
