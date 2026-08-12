"""brain-mcp - platform account API: the owner-only cockpit surface for
account creation / deactivation / removal (implementation plan W0).

Shaped after the sibling `sessions_api.py`. Three boundary rules are all
enforced in code here:

1. **owner-only** -- all four USER_ADMIN operations require the caller's
   role == "owner". The capability surface (`surface.py`) only decides
   whether a caller can reach the cockpit surface at all, not whether
   they're the owner, so this final check lives here. The two gates are
   orthogonal and neither substitutes for the other.
2. **activation is public** -- `user_activate` deliberately requires no
   identity: someone showing up with an invite code to set a password
   has, by definition, no identity yet. Its defense is the invite code
   itself (one-time use, time-limited, stored only as a hash).
3. **plaintext appears exactly once** -- `user_invite`'s return value is
   the **only** place the invite code's plaintext ever comes out; it
   cannot be reproduced afterward (same pattern as
   `kernel/boundary/admission.py::generate()`).
"""
from __future__ import annotations

import persona as PERSONA
import principal_ctx as PC
import users_store as U
from mcp.server.fastmcp import Context


def caller_id():
    """The caller for this invocation. No identity -> None."""
    return PC.current_or(None)


def _owner_guard(tool_name):
    """Returns an error dict to deny, None to allow.

    * The rejection reason deliberately does **not** distinguish "not
      logged in" from "not the owner" -- distinguishing them would turn
      this into an oracle for enumerating who the owner is.
    """
    who = PC.current_or(None)
    if not who:
        return {"ok": False, "error": "forbidden"}
    user = U.get(who)
    if not user or user.get("role") != "owner" or user.get("status") != "active":
        return {"ok": False, "error": "forbidden"}
    return None


def register(mcp, *, io, persona=None, tools=None):
    allowed = set(tools or PERSONA.USER_INTENTS)

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    @expose("user_invite")
    async def user_invite(user_id: str, display_name: str = "", role: str = "member",
                          ttl_days: int = 7, ctx: Context | None = None) -> dict:
        """Open one account and mint a single-use invite code (owner only).

        The plaintext code is returned **once and never again** — hand it over out of band.
        Re-inviting an `invited` user rotates the code and voids the old one.
        """
        import onboard_user
        return await onboard_user.user_invite(io, user_id, display_name, role, ttl_days)

    @expose("user_authenticate")
    async def user_authenticate(user_id: str, password: str, ctx: Context | None = None) -> dict:
        """Verify credentials and return the account's public projection (id / role /
        session_epoch). **Deliberately reachable from the public panel** — the user table
        lives in the private side, so login has nowhere else to ask.

        Returns `{ok: false, error: "bad_credentials"}` for every failure mode
        (no such user / wrong password / suspended). Distinguishing them would hand out
        an enumerable-username oracle.

        ⚠️ This is the one password-checking entrance, so it is also the one brute-forceable
        entrance. Rate limiting lives on the caller (`panel/src/session.ts::createLoginThrottle`)
        **and** should eventually live here too — a compromised panel could skip its own
        throttle. Tracked in the W1 notes; not shipped in this pass.
        """
        user = await io(U.authenticate, user_id, password)
        if user is None:
            return {"ok": False, "error": "bad_credentials"}
        await io(U.touch_login, user["id"])
        return {"ok": True, "user": user}

    @expose("user_projects")
    async def user_projects(ctx: Context | None = None) -> dict:
        """Which projects **you** are a member of (implementation plan W5).

        Derived at read time from each project's declared `members` — there is no second
        store. This replaces the public panel's `OC_PARTNER_USERS[].projects` env, which
        needed a restart to change and kept a second copy of the same truth.

        Scoped to the caller: there is no `user_id` parameter, so it cannot be used to
        enumerate someone else's access.
        """
        who = caller_id()
        if not who:
            return {"ok": False, "error": "no_principal"}
        import projects_registry
        return {"ok": True, "projects": await io(projects_registry.projects_for_member, who)}

    @expose("user_session_check")
    async def user_session_check(user_id: str, ctx: Context | None = None) -> dict:
        """Current `session_epoch` for one account — the panel's kick check.

        Returns only the epoch, never the account. Deliberately **not** an existence oracle:
        unknown / suspended users both return `epoch: 0`, which never matches any issued
        session, so they read as "kicked" rather than "no such user".
        """
        user = await io(U.get, user_id)
        if not user or user.get("status") != "active":
            return {"ok": True, "epoch": 0}
        return {"ok": True, "epoch": int(user.get("session_epoch", 1))}

    @expose("user_activate")
    async def user_activate(code: str, password: str, ctx: Context | None = None) -> dict:
        """Redeem an invite code and set your own password. **Deliberately unauthenticated** —
        whoever holds a valid code has, by definition, no identity yet.

        Wrong / expired / already-used codes all return the same `invalid_invite`.
        """
        import onboard_user
        return await onboard_user.user_activate(io, code, password)

    @expose("user_list")
    async def user_list(ctx: Context | None = None) -> dict:
        """List accounts (owner only). Never includes password material."""
        denied = _owner_guard("user_list")
        if denied:
            return denied
        return await io(U.list_users)

    @expose("user_status")
    async def user_status(user_id: str, status: str, ctx: Context | None = None) -> dict:
        """Set an account to `active` or `suspended` (owner only). Suspending also bumps the
        session epoch, so their sessions die immediately. The last active owner cannot be
        suspended — that would lock everyone out with no recovery entrance."""
        denied = _owner_guard("user_status")
        if denied:
            return denied
        try:
            return await io(U.set_status, user_id, status)
        except U.UserStoreError as error:
            return {"ok": False, "error": "invalid", "detail": str(error)}

    @expose("user_revoke_sessions")
    async def user_revoke_sessions(user_id: str, ctx: Context | None = None) -> dict:
        """Kick one user: bump their session epoch so every session they hold dies at once.
        Other users are untouched (this is why the epoch is per-user, not global)."""
        denied = _owner_guard("user_revoke_sessions")
        if denied:
            return denied
        return await io(U.revoke_sessions, user_id)
