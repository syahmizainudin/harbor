<!-- Sign in: a dialog over the page. /login (the server's redirect target, and where the Library frame
     goes on a 401) sends here with ?signin, and next= when it came from another page. -->
<script>
  import { tick } from "svelte";
  import { signIn } from "./dialogs.js";

  const WHY = "Sign in to convert, download and keep your favourites and reading progress.";
  let dlg, nameEl, passEl;
  let why = $state(WHY), accounts = $state(true), unlinked = $state(""), name = $state(""), password = $state(""), error = $state(""), busy = $state(false);

  function next() {
    const n = new URLSearchParams(location.search).get("next") || "/";
    return n.startsWith("/") && !n.startsWith("//") ? n : "/"; // only this site
  }
  signIn.open = async w => {
    if (dlg.open) return;
    why = w || WHY;
    error = "";
    try { ({ accounts, unlinked = "" } = await fetch("/api/account/status").then(r => r.json())); } catch { accounts = true; }
    for (const d of document.querySelectorAll("dialog[open]")) d.close();
    dlg.showModal();
    await tick();
    if (accounts) nameEl.focus();
  };
  function closed() {
    if (new URLSearchParams(location.search).has("signin")) history.replaceState(null, "", "/");
  }
  async function submit(e) {
    e.preventDefault();
    busy = true;
    error = "";
    try {
      const r = await fetch("/api/account/login", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name, password }),
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.error || r.statusText);
      location.replace(next());
    } catch (err) {
      error = err.message;
      passEl.select();
    } finally { busy = false; }
  }
</script>

<dialog id="signInDlg" aria-labelledby="siTitle" bind:this={dlg} onclose={closed}>
  <div class="dlg-head"><strong id="siTitle" style="flex:1">Sign in</strong><button type="button" class="link" onclick={() => dlg.close()}>Close</button></div>
  <div class="dlg-body">
    <p class="note">{why}</p>
    {#if unlinked}<p class="note" id="siTailscale">Tailscale says you are <b>{unlinked}</b>, which isn't linked to an account here that can sign in. Ask an admin to link it, or use your password.</p>{/if}
    <form hidden={!accounts} onsubmit={submit}>
      <label for="siName">Name</label>
      <input id="siName" type="text" name="username" autocomplete="username" required bind:value={name} bind:this={nameEl}>
      <label for="siPassword">Password</label>
      <input id="siPassword" name="password" type="password" autocomplete="current-password" required bind:value={password} bind:this={passEl}>
      <button class="primary" id="siGo" disabled={busy}>Sign in</button>
      <div class="msg" class:err={error} role="alert">{error}</div>
    </form>
    <div class="note" hidden={accounts}>
      <p>No accounts yet. Create the first one, an admin, on the computer running harbor:</p>
      <p><code>harbor user add NAME --admin</code></p>
      <p>Then reload this page.</p>
    </div>
  </div>
</dialog>
