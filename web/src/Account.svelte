<!-- The Account dialog: password, your defaults, saved site keys, sessions and tokens. One sub-tab per
     section, like the Admin tab; the last one opened is remembered. -->
<script>
  import { api, say, store } from "./core.js";
  import { account as accountDlg } from "./dialogs.js";
  import { refillDefaults, refresh } from "./poll.js";
  import { shell } from "./shell.svelte.js";

  const SECTIONS = [["password", "Password"], ["defaults", "Defaults"], ["sites", "Sites"], ["sessions", "Sessions"], ["tokens", "Tokens"]];
  const msg = {};
  let dlg;
  const a = $derived(shell.account);
  const offered = $derived(SECTIONS.filter(([k]) => k !== "sites" || (a && a.site_keys !== null)));
  let chosen = $state(store.get("accountTab", "password"));
  const tab = $derived(offered.some(([k]) => k === chosen) ? chosen : "password");

  function show(key) {
    chosen = key;
    store.set("accountTab", key);
    if (key === "sessions") loadSessions();
  }
  accountDlg.open = () => {
    for (const el of Object.values(msg)) if (el) say(el, "");
    token = null;
    dlg.showModal();
    if (tab === "sessions") loadSessions();
  };

  /* password */
  let cur = $state(""), pw1 = $state(""), pw2 = $state("");
  async function changePassword(e) {
    e.preventDefault();
    if (pw1 !== pw2) return say(msg.password, "The new passwords don't match.", true);
    try {
      await api("/api/account/password", { current: cur, new: pw1 });
      cur = pw1 = pw2 = "";
      say(msg.password, "Password changed. Other browsers were signed out.");
    } catch (err) { say(msg.password, err.message, true); }
  }

  /* defaults */
  async function resetDefaults() {
    const changes = Object.fromEntries(["quality", "method", "delete_original", "download_dir", "auth_mode", "auth_name", "convert_downloads"].map(k => [k, null]));
    try {
      await api("/api/account/prefs", { changes });
      refillDefaults(); // fill the fields again from harbor's defaults
      await refresh();
      say(msg.defaults, "Back to harbor's defaults.");
    } catch (e) { say(msg.defaults, e.message, true); }
  }

  /* sessions */
  let sessions = $state.raw([]);
  // A short description of a browser from its User-Agent, such as "Chrome on Windows".
  function browserName(ua) {
    if (!ua) return "Unknown browser";
    const b = /Edg\//.test(ua) ? "Edge" : /OPR\//.test(ua) ? "Opera" : /Firefox\//.test(ua) ? "Firefox"
      : /Chrome\//.test(ua) ? "Chrome" : /Safari\//.test(ua) ? "Safari" : "A browser";
    const os = /Windows/.test(ua) ? "Windows" : /Android/.test(ua) ? "Android" : /iPhone|iPad/.test(ua) ? "iOS"
      : /Mac OS X/.test(ua) ? "macOS" : /Linux/.test(ua) ? "Linux" : "";
    return os ? `${b} on ${os}` : b;
  }
  async function loadSessions() {
    try { sessions = await api("/api/account/sessions"); } catch (e) { say(msg.sessions, e.message, true); }
  }
  async function revokeSession(s) {
    try { await api("/api/account/session-revoke", { id: s.id }); say(msg.sessions, "Signed out."); loadSessions(); }
    catch (err) { say(msg.sessions, err.message, true); }
  }

  /* saved site keys: add, edit (the secret is entered again or left empty to keep it), remove */
  const BLANK = { label: "", host: "", path: "", mode: "bearer", name: "", secret: "" };
  let sk = $state({ ...BLANK }), editing = $state(null), skLabel;
  const HOW = { bearer: "Bearer", header: "header", query: "query parameter" };
  function skReset() { sk = { ...BLANK }; editing = null; }
  async function saveKey(e) {
    e.preventDefault();
    const body = { label: sk.label.trim(), host: sk.host.trim(), path: sk.path.trim(), mode: sk.mode, name: sk.name.trim(), secret: sk.secret };
    if (editing !== null) body.id = editing;
    try {
      await api("/api/account/site-key-set", body);
      say(msg.sites, `Saved “${body.label}”.`);
      skReset();
      refresh();
    } catch (err) { say(msg.sites, err.message, true); }
  }
  function editKey(k) {
    editing = k.id;
    sk = { label: k.label, host: k.host, path: k.path, mode: k.mode, name: k.name, secret: "" };
    skLabel.focus();
  }
  async function removeKey(k) {
    if (!confirm(`Remove the saved key “${k.label}”?`)) return;
    try { await api("/api/account/site-key-remove", { id: k.id }); say(msg.sites, `Removed “${k.label}”.`); refresh(); }
    catch (err) { say(msg.sites, err.message, true); }
  }

  /* tokens */
  let scope = $state("extension"), label = $state(""), token = $state.raw(null);
  const day = t => new Date(t * 1000).toLocaleDateString();
  async function createToken() {
    try {
      token = await api("/api/account/token-create", { label, scope });
      label = "";
      say(msg.tokens, "");
      refresh();
    } catch (err) { say(msg.tokens, err.message, true); }
  }
  function copyToken() {
    navigator.clipboard?.writeText(token.token).then(() => say(msg.tokens, "Copied."), () => {});
  }
  async function revokeToken(t) {
    if (!confirm("Revoke this token? The extension using it stops working until it gets a new one.")) return;
    try { await api("/api/account/token-revoke", { id: t.id }); refresh(); } catch (err) { say(msg.tokens, err.message, true); }
  }

  async function signOut() {
    try { await api("/api/account/logout", {}); } catch {}
    location.replace("/"); // back to the home page, as a guest
  }
</script>

<dialog id="acctDlg" aria-labelledby="acctTitle" bind:this={dlg}>
  <div class="dlg-head"><strong id="acctTitle" style="flex:1">Account{a ? `: ${a.name}` : ""}</strong><button type="button" class="link" onclick={() => dlg.close()}>Close</button></div>
  <div class="dlg-body">
    <div class="subtabs" role="tablist" aria-label="Account sections">
      {#each offered as [key, name] (key)}<button role="tab" aria-selected={key === tab} onclick={() => show(key)}>{name}</button>{/each}
    </div>
    <section hidden={tab !== "password"}>
      <h3>Change password</h3>
      <form onsubmit={changePassword}>
        <input type="text" name="username" autocomplete="username" hidden value={a?.name ?? ""}>
        <input type="password" placeholder="Current password" autocomplete="current-password" aria-label="Current password" bind:value={cur}>
        <input type="password" placeholder="New password (8 or more characters)" autocomplete="new-password" aria-label="New password" bind:value={pw1}>
        <input type="password" placeholder="New password again" autocomplete="new-password" aria-label="New password again" bind:value={pw2}>
        <button class="primary">Change password</button>
        <div class="msg" bind:this={msg.password}></div>
      </form>
    </section>
    <section hidden={tab !== "defaults"}>
      <h3>Your defaults</h3>
      <p class="note">Quality, effort, deleting originals, the download folder and how the API key is sent are saved with your account as you change them, in any browser. The Chrome extension uses them too.</p>
      <button onclick={resetDefaults}>Go back to harbor's defaults</button>
      <div class="msg" bind:this={msg.defaults}></div>
    </section>
    <section hidden={tab !== "sessions"}>
      <h3>Where you're signed in</h3>
      <p class="note">Each browser that signed in to your account. Sign one out if you no longer use it or don't recognise it.</p>
      <ul class="tokens">
        {#each sessions as s (s.id)}
          <li><span title={s.user_agent}>{browserName(s.user_agent)}{#if s.current}{" "}<span class="note">(this browser)</span>{/if}<br>
            <span class="note">signed in {new Date(s.created_at * 1000).toLocaleString()}, last used {new Date(s.last_seen * 1000).toLocaleString()}</span></span>
            {#if !s.current}<button class="small" onclick={() => revokeSession(s)}>Sign out</button>{/if}</li>
        {:else}
          <li class="note">No sessions.</li>
        {/each}
      </ul>
      <div class="msg" bind:this={msg.sessions}></div>
    </section>
    <section hidden={tab !== "sites"}>
      <h3>Saved site keys</h3>
      <p class="note">API keys and tokens for the sites you download from. With “Saved site key (automatic)” on the Downloads tab (or in a preset), harbor sends the key whose site matches each download's address, over https only. Keys are stored encrypted and never shown again; to change one, enter it again.</p>
      <ul class="tokens">
        {#each a?.site_keys ?? [] as k (k.id)}
          <li><span>{k.label} <span class="note mono">{k.host + k.path}</span><br>
            <span class="note">{HOW[k.mode]}{k.name ? " " + k.name : ""} · saved {day(k.updated_at)}{#if !k.readable}{" · "}<b style="color:var(--bad)">can't be read: enter it again</b>{/if}</span></span>
            <span class="actions"><button class="small" onclick={() => editKey(k)}>Edit</button><button class="small" onclick={() => removeKey(k)}>Remove</button></span></li>
        {:else}
          <li class="note">No saved keys.</li>
        {/each}
      </ul>
      <form id="siteKeyForm" autocomplete="off" onsubmit={saveKey}>
        <input type="text" placeholder="Name, such as Example API" maxlength="60" aria-label="Name" bind:value={sk.label} bind:this={skLabel}>
        <input type="text" class="mono" placeholder="Site: api.example.com or *.example.com" aria-label="Site" bind:value={sk.host}>
        <input type="text" class="mono" placeholder="Path, optional, such as /files/" aria-label="Path" bind:value={sk.path}>
        <div class="field">
          <select aria-label="Sent as" bind:value={sk.mode}><option value="bearer">Authorization: Bearer &lt;key&gt;</option><option value="header">Custom header</option><option value="query">Query parameter</option></select>
          <input type="text" class="mono" placeholder={sk.mode === "query" ? "api_key" : "X-API-Key"} hidden={sk.mode === "bearer"} aria-label="Header or parameter name" bind:value={sk.name}>
        </div>
        <input type="password" placeholder={editing === null ? "Key or token" : "Leave empty to keep the saved key"} autocomplete="new-password" aria-label="Key or token" bind:value={sk.secret}>
        <div class="field"><button class="primary">Save key</button><button type="button" class="link" hidden={editing === null} onclick={() => { skReset(); say(msg.sites, ""); }}>Cancel editing</button></div>
        <div class="msg" bind:this={msg.sites}></div>
      </form>
    </section>
    <section hidden={tab !== "tokens"}>
      <h3>Tokens: Chrome extension and reader apps</h3>
      <p class="note">The Chrome extension and reader apps (Panels, Chunky, KOReader…) sign in with a token instead of your password. Create one for each, and revoke it here if a device is lost. A reader-app token can only read the library.</p>
      <ul class="tokens">
        {#each a?.tokens ?? [] as t (t.id)}
          <li><span>{t.label} <span class="note">· {t.scope === "reader" ? "reader app" : "Chrome extension"}</span><br>
            <span class="note">created {day(t.created_at)}{t.last_used ? `, last used ${day(t.last_used)}` : ", not used yet"}</span></span>
            <button class="small" onclick={() => revokeToken(t)}>Revoke</button></li>
        {:else}
          <li class="note">No tokens.</li>
        {/each}
      </ul>
      <div class="field">
        <select aria-label="Token for" bind:value={scope}><option value="extension">Chrome extension</option><option value="reader">Reader app (OPDS)</option></select>
        <input type="text" placeholder="Name, such as Work laptop" aria-label="Token name" bind:value={label}><button onclick={createToken}>Create token</button></div>
      {#if token}
        <div><div class="note">Copy it now; it won't be shown again.</div><div class="newtoken mono">{token.token}</div><button class="small" onclick={copyToken}>Copy</button>
          {#if token.scope === "reader"}
            <div class="note" style="margin-top:6px">In the reader app, add an OPDS catalog with the address <b class="mono">{location.origin + "/api/library/opds"}</b>, your account name <b>{a?.name ?? ""}</b> as the user name, and this token as the password.</div>
          {/if}
        </div>
      {/if}
      <div class="msg" bind:this={msg.tokens}></div>
    </section>
  </div>
  {#if a?.tailscale}
    <div class="dlg-foot"><span class="note">Signed in through Tailscale as {a.tailscale}.</span></div>
  {:else}
    <div class="dlg-foot"><span class="note">Signing out ends this browser's session.</span><button onclick={signOut}>Sign out</button></div>
  {/if}
</dialog>
