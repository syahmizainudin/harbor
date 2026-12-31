"""The admin tab's API at ``/api/admin/``: users (``users.manage``) and roles (``roles.manage``).

Nobody can hand out more than they have. A user who may manage users or roles but isn't an admin
can only:
  * give a role whose permissions they all have themselves;
  * change, disable, reset or remove users whose permissions they all have;
  * put permissions they have into a role, and edit only roles within their own permissions.
So managing users never leads to becoming an admin. The locked Admin role, and the rule that the
last enabled admin stays, are enforced in ``Accounts``.

Modules add their own actions (``module.AdminPart``): library access (Library, ``roles.manage``)
and download lanes (Download, ``download.lanes``). Their permission is checked here, and they keep
the same no-escalation rule through ``within``.

Server settings (``settings.manage``): the Settings tab, through ``livesettings.LiveSettings``,
and the Status section, through ``status.Status``.
"""

from __future__ import annotations

from cbzwebp.web import current_user

from . import accounts as A
from .accounts import Accounts, clean_perms
from .config import VARS
from .perms import DENIED, SIGN_IN, json_answer

USERS, ROLES, SETTINGS = "users.manage", "roles.manage", "settings.manage"


class AdminAPI:
    def __init__(
        self, accounts: Accounts, live=None, parts=(), permissions=None, tailscale=False, status=None
    ):
        """``live``: ``livesettings.LiveSettings``, for the Settings tab. ``parts``: the loaded
        modules' ``AdminPart``s. ``permissions``: the ones shown, the core's and the loaded modules'
        (``accounts.permissions(modules)``; all when not given). A role keeps the others it has: a
        module that is off never loses its permissions through a role edit. ``tailscale``: people can
        sign in through Tailscale, so the page shows each account's linked login. ``status``:
        ``status.Status``, for the Status section."""
        self.status = status
        self.tailscale = tailscale
        self.accounts = accounts
        self.live = live
        self.parts = list(parts)
        self.permissions = A.PERMISSIONS if permissions is None else permissions
        self.shown = {p for p, _ in self.permissions}
        # The core's own actions: name -> (the permission it needs, what does it).
        self._actions = {
            "setting-set": (SETTINGS, self._setting_set),
            "user-add": (USERS, self._user_add),
            "user-role": (USERS, self._user_role),
            "user-disable": (USERS, self._user_disable),
            "user-password": (USERS, self._user_password),
            "user-tailscale": (USERS, self._user_tailscale),
            "user-remove": (USERS, self._user_remove),
            "role-add": (ROLES, self._role_add),
            "role-update": (ROLES, self._role_update),
            "role-remove": (ROLES, self._role_remove),
        }

    def state(self) -> dict:
        me = current_user()
        if not me:
            return {}
        perms, out = set(me["perms"]), {}
        if USERS in perms:
            out["admin_users"] = [
                {k: u[k] for k in ("id", "name", "role_id", "role", "disabled", "admin")}
                for u in self.accounts.users()
            ]
            if self.tailscale:
                out["admin_tailscale"] = {u["id"]: u["tailscale"] for u in self.accounts.users()}
        if perms & {USERS, ROLES}:
            out["admin_roles"] = self.accounts.roles()
            out["permissions"] = [{"key": k, "label": label} for k, label in self.permissions]
        for part in self.parts:
            out.update(part.state(me, perms))
        if SETTINGS in perms and self.live is not None:
            out["admin_settings"] = self.live.rows()
        return out

    def get(self, action: str, query: dict):
        out = json_answer
        me = current_user()
        if not me:
            return out(401, SIGN_IN)
        if action == "audit":
            if USERS not in me["perms"]:
                return out(403, DENIED)
            return out(
                200,
                self.accounts.audit_log(
                    int(query.get("limit", 100)), int(query.get("offset", 0)), query.get("action", "")
                ),
            )
        if action == "status" and self.status is not None:
            if SETTINGS not in me["perms"]:
                return out(403, DENIED)
            return out(200, self.status.report(me["perms"]))
        return out(404, {"error": "not found"})

    def post(self, action: str, body: dict):
        me = current_user()
        if not me:
            return 401, SIGN_IN
        mine = set(me["perms"])
        needs, handler = self._actions.get(action, (None, None))
        if needs is not None and needs not in mine:
            return 403, DENIED
        part = next((p for p in self.parts if action in p.actions), None)
        if part is not None and part.actions[action] not in mine:
            return 403, DENIED

        def within(perms) -> bool:
            # A permission harbor doesn't know now (a module taken off the allow list) grants nothing.
            return set(perms) & A.ALL_PERMS <= mine

        try:
            if part is not None:
                return part.post(action, body, me, within)
            if handler is not None:
                return handler(body, me, within)
        except PermissionError as e:
            return 403, {"error": str(e)}
        except KeyError as e:
            return 404, {"error": str(e).strip("'\"")}
        return 404, {"error": "not found"}

    # Each action below runs inside ``post``'s checks: signed in, with the action's permission.
    # ``within(perms)`` is the no-escalation test; PermissionError is a 403 and KeyError a 404.
    def _target(self, body: dict, within) -> dict:
        """The user an action is about, who must not have a permission the request's user lacks."""
        user = self.accounts.get_id(int(body["id"]))
        if not within(user["perms"]):
            raise PermissionError("that user has permissions you don't have")
        return user

    def _role_to_give(self, body: dict, within) -> dict:
        role = self.accounts.role(int(body["role_id"]))
        if not within(role["perms"]):
            raise PermissionError(
                f"you can't give the {role['name']} role: it has permissions you don't have"
            )
        return role

    def _setting_set(self, body: dict, me: dict, within) -> tuple[int, dict]:
        if self.live is None:
            return 404, {"error": "settings can't be changed here"}
        name = str(body.get("name", ""))
        old, new = self.live.set(name, body.get("value", ""))
        self.accounts.audit(
            "setting changed", VARS[name][0], f"{old or '(empty)'} → {new or '(empty)'}", actor=me
        )
        return 200, {"settings": self.live.rows()}

    def _user_add(self, body: dict, me: dict, within) -> tuple[int, dict]:
        role = self._role_to_give(body, within)
        user = self.accounts.add(str(body.get("name", "")), str(body.get("password", "")), role=role["id"])
        self.accounts.audit("user added", user["name"], f"role {role['name']}", actor=me)
        return 200, user

    def _user_role(self, body: dict, me: dict, within) -> tuple[int, dict]:
        user, role = self._target(body, within), self._role_to_give(body, within)
        result = self.accounts.set_role(user["name"], role["id"])
        self.accounts.audit("role given", user["name"], f"{user['role']} → {role['name']}", actor=me)
        return 200, result

    def _user_disable(self, body: dict, me: dict, within) -> tuple[int, dict]:
        user = self._target(body, within)
        if user["id"] == me["id"]:
            raise ValueError("you can't disable your own account")
        disabled = body.get("disabled", True)
        if not isinstance(disabled, bool):
            raise ValueError("disabled must be true or false")
        self.accounts.set_disabled(user["name"], disabled)
        self.accounts.audit("user disabled" if disabled else "user enabled", user["name"], actor=me)
        return 200, self.accounts.get_id(user["id"])

    def _user_password(self, body: dict, me: dict, within) -> tuple[int, dict]:
        user = self._target(body, within)
        self.accounts.set_password(user["name"], str(body.get("password", "")))  # signs them out everywhere
        self.accounts.audit("password reset", user["name"], "signed out everywhere", actor=me)
        return 200, {"ok": True}

    def _user_tailscale(self, body: dict, me: dict, within) -> tuple[int, dict]:
        """As strong as setting a password: whoever has the login is that user."""
        user = self._target(body, within)
        result = self.accounts.set_tailscale(user["id"], str(body.get("login", "")))
        if result["tailscale"] != user["tailscale"]:
            change = f"{user['tailscale'] or '(none)'} → {result['tailscale'] or '(none)'}"
            self.accounts.audit("Tailscale login changed", user["name"], change, actor=me)
        return 200, result

    def _user_remove(self, body: dict, me: dict, within) -> tuple[int, dict]:
        user = self._target(body, within)
        if user["id"] == me["id"]:
            raise ValueError("you can't remove your own account")
        self.accounts.remove(user["name"])
        self.accounts.audit("user removed", user["name"], actor=me)
        return 200, {"ok": True}

    def _role_add(self, body: dict, me: dict, within) -> tuple[int, dict]:
        perms = clean_perms(body.get("perms") or [])  # unknown names: 400 first
        if not within(perms):
            raise PermissionError("you can't give permissions you don't have")
        role = self.accounts.add_role(str(body.get("name", "")), perms)
        self.accounts.audit(
            "role added", role["name"], ", ".join(role["perms"]) or "no permissions", actor=me
        )
        return 200, role

    def _role_update(self, body: dict, me: dict, within) -> tuple[int, dict]:
        role = self.accounts.role(int(body["id"]))
        perms = body.get("perms")
        perms = None if perms is None else clean_perms(perms)
        if not role["locked"] and not within(role["perms"]):
            raise PermissionError("that role has permissions you don't have")
        if perms is not None and not within(perms):
            raise PermissionError("you can't give permissions you don't have")
        kept = [p for p in role["perms"] if p not in self.shown]  # a module that is off, or gone
        if perms is not None:  # the page sends only what it shows
            perms = clean_perms(perms + kept, keep=kept)
        result = self.accounts.update_role(role["id"], body.get("name"), perms, keep=kept)
        changes = []
        if result["name"] != role["name"]:
            changes.append(f"renamed from {role['name']}")
        if perms is not None:
            added = [x for x in result["perms"] if x not in role["perms"]]
            taken = [x for x in role["perms"] if x not in result["perms"]]
            changes += [f"+{x}" for x in added] + [f"-{x}" for x in taken]
        self.accounts.audit("role changed", result["name"], " ".join(changes), actor=me)
        return 200, result

    def _role_remove(self, body: dict, me: dict, within) -> tuple[int, dict]:
        role = self.accounts.role(int(body["id"]))
        if not role["locked"] and not within(role["perms"]):
            raise PermissionError("that role has permissions you don't have")
        self.accounts.remove_role(role["id"])
        self.accounts.audit("role removed", role["name"], actor=me)
        return 200, {"ok": True}
