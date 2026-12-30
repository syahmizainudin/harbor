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

Server settings (``settings.manage``): the Settings tab, through ``livesettings.LiveSettings``.
"""

from __future__ import annotations

from cbzwebp.web import current_user

from . import accounts as A
from .accounts import Accounts, clean_perms

DENIED = {"error": "you don't have permission for this"}
USER_ACTIONS = {"user-add", "user-role", "user-disable", "user-password", "user-remove", "user-tailscale"}
ROLE_ACTIONS = {"role-add", "role-update", "role-remove"}
SETTINGS = "settings.manage"


class AdminAPI:
    def __init__(self, accounts: Accounts, live=None, parts=(), permissions=None, tailscale=False):
        """``live``: ``livesettings.LiveSettings``, for the Settings tab. ``parts``: the loaded
        modules' ``AdminPart``s. ``permissions``: the ones shown, the core's and the loaded modules'
        (``accounts.permissions(modules)``; all when not given). A role keeps the others it has: a
        module that is off never loses its permissions through a role edit. ``tailscale``: people can
        sign in through Tailscale, so the page shows each account's linked login."""
        self.tailscale = tailscale
        self.accounts = accounts
        self.live = live
        self.parts = list(parts)
        self.permissions = A.PERMISSIONS if permissions is None else permissions
        self.shown = {p for p, _ in self.permissions}

    def state(self) -> dict:
        me = current_user()
        if not me:
            return {}
        perms, out = set(me["perms"]), {}
        if "users.manage" in perms:
            out["admin_users"] = [
                {k: u[k] for k in ("id", "name", "role_id", "role", "disabled", "admin")}
                for u in self.accounts.users()
            ]
            if self.tailscale:
                out["admin_tailscale"] = {u["id"]: u["tailscale"] for u in self.accounts.users()}
        if perms & {"users.manage", "roles.manage"}:
            out["admin_roles"] = self.accounts.roles()
            out["permissions"] = [{"key": k, "label": label} for k, label in self.permissions]
        for part in self.parts:
            out.update(part.state(me, perms))
        if SETTINGS in perms and self.live is not None:
            out["admin_settings"] = self.live.rows()
        return out

    def get(self, action: str, query: dict):
        import json

        def out(status, obj):
            return status, {"Content-Type": "application/json"}, json.dumps(obj).encode()

        me = current_user()
        if not me:
            return out(401, {"error": "sign in first"})
        if action == "audit":
            if "users.manage" not in me["perms"]:
                return out(403, DENIED)
            return out(
                200,
                self.accounts.audit_log(
                    int(query.get("limit", 100)), int(query.get("offset", 0)), query.get("action", "")
                ),
            )
        return out(404, {"error": "not found"})

    def post(self, action: str, body: dict):
        me = current_user()
        if not me:
            return 401, {"error": "sign in first"}
        mine = set(me["perms"])
        if action in USER_ACTIONS and "users.manage" not in mine:
            return 403, DENIED
        if action in ROLE_ACTIONS and "roles.manage" not in mine:
            return 403, DENIED
        part = next((p for p in self.parts if action in p.actions), None)
        if part is not None and part.actions[action] not in mine:
            return 403, DENIED
        if action == "setting-set" and SETTINGS not in mine:
            return 403, DENIED
        acc = self.accounts

        def within(perms) -> bool:
            # A permission harbor doesn't know now (a module taken off the allow list) grants nothing.
            return set(perms) & A.ALL_PERMS <= mine

        def target():
            user = acc.get_id(int(body["id"]))
            if not within(user["perms"]):
                raise PermissionError("that user has permissions you don't have")
            return user

        def role_to_give():
            role = acc.role(int(body["role_id"]))
            if not within(role["perms"]):
                raise PermissionError(
                    f"you can't give the {role['name']} role: it has permissions you don't have"
                )
            return role

        try:
            if part is not None:
                return part.post(action, body, me, within)
            if action == "setting-set":
                if self.live is None:
                    return 404, {"error": "settings can't be changed here"}
                name = str(body.get("name", ""))
                old, new = self.live.set(name, body.get("value", ""))
                from .config import VARS

                acc.audit(
                    "setting changed", VARS[name][0], f"{old or '(empty)'} → {new or '(empty)'}", actor=me
                )
                return 200, {"settings": self.live.rows()}
            if action == "user-add":
                role = role_to_give()
                user = acc.add(str(body.get("name", "")), str(body.get("password", "")), role=role["id"])
                acc.audit("user added", user["name"], f"role {role['name']}", actor=me)
                return 200, user
            if action == "user-role":
                user, role = target(), role_to_give()
                result = acc.set_role(user["name"], role["id"])
                acc.audit("role given", user["name"], f"{user['role']} → {role['name']}", actor=me)
                return 200, result
            if action == "user-disable":
                user = target()
                if user["id"] == me["id"]:
                    raise ValueError("you can't disable your own account")
                disabled = body.get("disabled", True)
                if not isinstance(disabled, bool):
                    raise ValueError("disabled must be true or false")
                acc.set_disabled(user["name"], disabled)
                acc.audit("user disabled" if disabled else "user enabled", user["name"], actor=me)
                return 200, acc.get_id(user["id"])
            if action == "user-password":
                user = target()
                acc.set_password(user["name"], str(body.get("password", "")))  # signs them out everywhere
                acc.audit("password reset", user["name"], "signed out everywhere", actor=me)
                return 200, {"ok": True}
            if action == "user-tailscale":  # as strong as a password: whoever has the login is that user
                user = target()
                result = acc.set_tailscale(user["id"], str(body.get("login", "")))
                if result["tailscale"] != user["tailscale"]:
                    change = f"{user['tailscale'] or '(none)'} → {result['tailscale'] or '(none)'}"
                    acc.audit("Tailscale login changed", user["name"], change, actor=me)
                return 200, result
            if action == "user-remove":
                user = target()
                if user["id"] == me["id"]:
                    raise ValueError("you can't remove your own account")
                acc.remove(user["name"])
                acc.audit("user removed", user["name"], actor=me)
                return 200, {"ok": True}
            if action == "role-add":
                perms = clean_perms(body.get("perms") or [])  # unknown names: 400 first
                if not within(perms):
                    raise PermissionError("you can't give permissions you don't have")
                role = acc.add_role(str(body.get("name", "")), perms)
                acc.audit("role added", role["name"], ", ".join(role["perms"]) or "no permissions", actor=me)
                return 200, role
            if action == "role-update":
                role = acc.role(int(body["id"]))
                perms = body.get("perms")
                perms = None if perms is None else clean_perms(perms)
                if not role["locked"] and not within(role["perms"]):
                    raise PermissionError("that role has permissions you don't have")
                if perms is not None and not within(perms):
                    raise PermissionError("you can't give permissions you don't have")
                kept = [p for p in role["perms"] if p not in self.shown]  # a module that is off, or gone
                if perms is not None:  # the page sends only what it shows
                    perms = clean_perms(perms + kept, keep=kept)
                result = acc.update_role(role["id"], body.get("name"), perms, keep=kept)
                changes = []
                if result["name"] != role["name"]:
                    changes.append(f"renamed from {role['name']}")
                if perms is not None:
                    added = [x for x in result["perms"] if x not in role["perms"]]
                    taken = [x for x in role["perms"] if x not in result["perms"]]
                    changes += [f"+{x}" for x in added] + [f"-{x}" for x in taken]
                acc.audit("role changed", result["name"], " ".join(changes), actor=me)
                return 200, result
            if action == "role-remove":
                role = acc.role(int(body["id"]))
                if not role["locked"] and not within(role["perms"]):
                    raise PermissionError("that role has permissions you don't have")
                acc.remove_role(role["id"])
                acc.audit("role removed", role["name"], actor=me)
                return 200, {"ok": True}
        except PermissionError as e:
            return 403, {"error": str(e)}
        except KeyError as e:
            return 404, {"error": str(e).strip("'\"")}
        return 404, {"error": "not found"}
