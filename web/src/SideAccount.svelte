<!-- The sidebar's account button (signed in) or Sign in button (signed out, with accounts). -->
<script>
  import { account, signIn } from "./dialogs.js";
  import { shell } from "./shell.svelte.js";

  const a = $derived(shell.account);
</script>

<div class="side-acct" id="acct" hidden={!a}>
  <button class="side-btn" title={a ? `Signed in as ${a.name}${a.admin ? " (admin)" : ""}` : "Your account"} onclick={() => account.open()}><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/></svg><span class="txt">{a?.name ?? ""}</span></button>
</div>
<div class="side-acct" id="signInBox" hidden={!(shell.accountsOn && !a)}>
  <button class="side-btn" title="Sign in to convert, download and keep favourites" onclick={() => signIn.open()}><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4M10 17l5-5-5-5M15 12H3"/></svg><span class="txt">Sign in</span></button>
</div>
