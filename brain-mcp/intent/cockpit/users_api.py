"""brain-mcp · 平台账号 API —— owner 座舱专属的开户 / 停用 / 踢人面(实施计划 W0)。

形制照抄同目录的 `sessions_api.py`。三条边界都落成了代码:

1. **owner-only** —— `USER_ADMIN` 四件必须调用者 `role == "owner"`。
   能力面(`surface.py`)只判到"能不能要座舱面",判不到"是不是 owner",
   所以最后一道判在这里。两道闸正交,不互相替代。
2. **激活是公开的** —— `user_activate` 刻意**不要求身份**:拿着邀请码来设密码的人
   按定义还没有身份。它的防线是邀请码本身(一次性 + 有期限 + 只存 hash)。
3. **明文只出现一次** —— `user_invite` 的返回值是邀请码明文的**唯一**出口;
   之后不可复现(同 `gate/admission.py::generate()`)。
"""
from __future__ import annotations

import persona as PERSONA
import principal_ctx as PC
import users_store as U
from mcp.server.fastmcp import Context


def caller_id():
    """本次调用者。无身份 → None。"""
    return PC.current_or(None)


def _owner_guard(tool_name):
    """返回错误 dict 表示拒绝,None 表示放行。

    ★ 拒绝理由**不区分**"没登录"与"不是 owner" —— 区分了就是一个可枚举
      "谁是 owner" 的 oracle。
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
        denied = _owner_guard("user_invite")
        if denied:
            return denied
        try:
            return await io(U.invite, user_id, display_name, role, ttl_days)
        except U.UserStoreError as error:
            return {"ok": False, "error": "invalid", "detail": str(error)}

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
        try:
            return await io(U.activate, code, password)
        except U.UserStoreError as error:
            return {"ok": False, "error": "invalid", "detail": str(error)}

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
