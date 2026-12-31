// The page's script, built into harbor/ui/app.js. harbor/page.py puts it after the static page (sidebar,
// panes, mount points), so everything it mounts into is there. See docs/plan-frontend.md.
import { flushSync, mount } from "svelte";
import Account from "./Account.svelte";
import Activity from "./Activity.svelte";
import Admin from "./Admin.svelte";
import { admin } from "./admin.svelte.js";
import Convert from "./Convert.svelte";
import { $, store } from "./core.js";
import { signIn } from "./dialogs.js";
import Download from "./Download.svelte";
import Home from "./Home.svelte";
import PhoneBar from "./PhoneBar.svelte";
import Picker from "./Picker.svelte";
import { refresh, startPolling } from "./poll.js";
import { loadStored } from "./prefs.js";
import Search from "./Search.svelte";
import SideAccount from "./SideAccount.svelte";
import SignIn from "./SignIn.svelte";
import { startTabs } from "./tabs.js";

mount(SideAccount, { target: $("sideAcctApp") });
mount(Activity, { target: $("activityApp") });
mount(PhoneBar, { target: $("phoneBarApp") });
mount(Home, { target: $("homeApp") });
mount(Convert, { target: $("convertApp") });
mount(Download, { target: $("downloadApp") });
mount(Admin, { target: $("adminApp") });
for (const dialog of [Account, SignIn, Picker, Search]) mount(dialog, { target: $("dialogsApp") });
flushSync(); // bind:this and the dialogs' open() are set before anything below uses them

loadStored();
admin.tab = store.get("adminTab", "");
startTabs(tab => { if (tab === "home" || tab === "convert" || tab === "download") refresh(); });
if (new URLSearchParams(location.search).has("signin")) signIn.open();
startPolling();
