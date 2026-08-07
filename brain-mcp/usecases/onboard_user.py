"""Use cases for user onboarding."""

import principal_ctx as PC
import users_store as U


def _owner_guard():
    who = PC.current_or(None)
    if not who:
        return {"ok": False, "error": "forbidden"}
    user = U.get(who)
    if not user or user.get("role") != "owner" or user.get("status") != "active":
        return {"ok": False, "error": "forbidden"}
    return None


async def user_invite(io, user_id, display_name="", role="member", ttl_days=7):
    denied = _owner_guard()
    if denied:
        return denied
    try:
        return await io(U.invite, user_id, display_name, role, ttl_days)
    except U.UserStoreError as error:
        return {"ok": False, "error": "invalid", "detail": str(error)}


async def user_activate(io, code, password):
    try:
        return await io(U.activate, code, password)
    except U.UserStoreError as error:
        return {"ok": False, "error": "invalid", "detail": str(error)}
