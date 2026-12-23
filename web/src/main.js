// The built part of harbor's page. It runs before the hand-written script (harbor/page.py puts it at
// the shell's @parts:app line), so each moved tab is in the DOM when that script starts, and the
// script can use harborApp.<tab> at load. See docs/plan-frontend.md.
import { mount } from "svelte";
import Convert from "./Convert.svelte";
import { convert } from "./convert.svelte.js";

export { convert };

mount(Convert, { target: document.getElementById("convertApp") });
