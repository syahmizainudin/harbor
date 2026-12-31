// The page's shared dialogs. Each component sets its open() when it mounts (at load, before any poll or
// click), so modules can open one without importing the component.
export const signIn = { open(_why) {} };
export const picker = { open(_target, _start) {} };
export const account = { open() {} };
export const search = { open() {} };
