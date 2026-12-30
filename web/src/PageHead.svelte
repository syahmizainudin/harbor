<!-- The top of harbor's own tabs: the name, one line about it, facts about how it is running, and its
     buttons on the right. -->
<script>
  let { title, note, facts = "", children = null } = $props();
</script>

<header class="page-head">
  <div><h2>{title}</h2><p>{note}</p>{#if facts}<p class="facts">{facts}</p>{/if}</div>
  {@render children?.()}
</header>

<style>
  .page-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 16px; }
  .page-head div { min-width: 0; }
  h2 { font-size: 22px; line-height: 1.25; margin: 0; }
  p { margin: 2px 0 0; color: var(--muted); }
  .facts { font-size: 13px; }
</style>
