"""brain-mcp - the "My Hands" API: lets a user self-serve issue/revoke
admission tokens for their own machines (implementation plan W4).

## What this replaces

Connecting a new machine used to require the founder to run
`python brain-mcp/kernel/boundary/admission.py generate <label>` on the
core machine, then hand-carry the token out of band -- and that token
**belonged to no one in particular** (the `user` field was only added
in W1).

Now: the user clicks "add a machine" in the cockpit, gets back a
complete install command (with a token embedded that is shown exactly
once), and pastes it to run on that machine. The token carries
ownership from the moment it's issued.

## Three boundary rules

1. **Can only manage your own hands** -- both `hand_list` / `hand_revoke`
   filter by `(label, user)`; revoking someone else's hand returns
   `not_found` (indistinguishable from "no such machine," so it gives
   no existence oracle).
2. **Plaintext token appears exactly once** -- `hand_issue`'s return
   value is the only place it comes out; it can't be reproduced
   afterward. Same discipline as
   `kernel/boundary/admission.py::generate()`.
3. **Does this reach the public-network panel surface? Unlike the
   account-creation surface, yes, it does.**
   The deciding question is "what does this add to the blast radius":
   `user_invite` grants a **new identity** (persisted, able to reach the
   private domain surface); `hand_issue` grants **a new key to an
   identity that already exists** -- a compromised panel can already
   act as that user for everything, so issuing one more token doesn't
   expand permissions it doesn't already have, and the user can see and
   revoke it themselves in their own ledger.
"""
from __future__ import annotations

import re

import admission as ADMISSION
import persona as PERSONA
import principal_ctx as PC
from mcp.server.fastmcp import Context

# Machine name: a human-readable label that flows into audit lines and the ledger page. Constrained to an unambiguous shape.
LABEL = re.compile(r"^[a-z0-9][a-z0-9._-]{0,47}$", re.I)
ENGINES = frozenset({"cc", "codex", "other"})

_NOT_FOUND = {"ok": False, "error": "not_found"}


def register(mcp, *, io, persona=None, tools=None):
    allowed = set(tools or PERSONA.HAND_INTENTS)

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    def caller():
        return PC.current_or(None)

    @expose("hand_issue")
    async def hand_issue(label: str, engine: str = "cc",
                         ctx: Context | None = None) -> dict:
        """Mint a single-use admission token for one of **your** machines.

        The plaintext token is returned **once and never again** — paste the printed
        install command on that machine. The token carries your identity from the moment
        it is signed, so everything that hand does is attributed to you.
        """
        who = caller()
        if not who:
            return {"ok": False, "error": "no_principal"}
        name = str(label or "").strip()
        if not LABEL.match(name):
            return {"ok": False, "error": "invalid_label",
                    "detail": "机器名只允许字母数字与 . _ -,最长 48"}
        kind = str(engine or "cc").strip().lower()
        if kind not in ENGINES:
            return {"ok": False, "error": "invalid_engine",
                    "detail": "engine 只能是 %s" % sorted(ENGINES)}
        # Revoke the old token first when the machine name matches -- reconnecting a machine is common, and leaving two valid tokens around would only muddy the ledger.
        await io(ADMISSION.revoke_for_user, name, who)
        token = await io(ADMISSION.generate, name, ADMISSION.DEFAULT_PATH, who, kind)
        return {"ok": True, "label": name, "engine": kind, "token": token}

    @expose("hand_list")
    async def hand_list(ctx: Context | None = None) -> dict:
        """List **your own** machines: name, engine, when issued, when last seen.

        Never includes token material — the ledger page does not need it, and not
        carrying it is one less place for it to leak from.
        """
        who = caller()
        if not who:
            return {"ok": False, "error": "no_principal"}
        return {"ok": True, "hands": await io(ADMISSION.list_for_user, who)}

    @expose("hand_revoke")
    async def hand_revoke(label: str, ctx: Context | None = None) -> dict:
        """Revoke one of **your** machines. Takes effect within 60s (the public gateway
        caches the admission list for that long).

        Revoking someone else's machine returns the same `not_found` as a machine that
        does not exist.
        """
        who = caller()
        if not who:
            return {"ok": False, "error": "no_principal"}
        hit = await io(ADMISSION.revoke_for_user, str(label or "").strip(), who)
        return {"ok": True, "revoked": True} if hit else _NOT_FOUND
