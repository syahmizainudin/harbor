// The built part of harbor's page. It runs before the hand-written script (harbor/page.py puts it at
// the shell's @parts:app line), so each moved tab is in the DOM when that script starts, and the
// script can use harborApp.<tab> at load. See docs/plan-frontend.md.
import { mount } from "svelte";
import Convert from "./Convert.svelte";
import Download from "./Download.svelte";
import { convert } from "./convert.svelte.js";
import { download } from "./download.svelte.js";

export { convert, download };

mount(Convert, { target: document.getElementById("convertApp") });
mount(Download, { target: document.getElementById("downloadApp") });
