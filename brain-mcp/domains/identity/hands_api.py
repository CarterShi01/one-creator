"""brain-mcp · 「我的手」API —— 用户自助签发/撤销自己机器的准入 token(实施计划 W4)。

## 它替掉什么

原来接一台机器要创始人在核心机上跑
`python brain-mcp/kernel/boundary/admission.py generate <label>`,再把 token 带外发过去,
而且那把 token **不属于任何人**(见 W1:`user` 字段是那次才加的)。

现在:用户在座舱点「添加一台机器」→ 拿到一条完整的装机命令(内嵌只显示一次的 token)
→ 在那台机器上粘贴执行。token 从签发那一刻起就带着归属。

## 三条边界

1. **只能管自己的手** —— `hand_list` / `hand_revoke` 都按 `(label, user)` 过滤;
   撤销别人的手返回 `not_found`(与"没这台机器"同貌,不给存在性 oracle)。
2. **明文 token 只出现一次** —— `hand_issue` 的返回值是唯一出口,之后不可复现。
   与 `kernel/boundary/admission.py::generate()` 同一条纪律。
3. **不进公网 panel 面?——这条与开户面不同,它进。**
   判据是「爆炸半径里多了什么」:`user_invite` 给的是**新身份**(持久化、能打私域面);
   `hand_issue` 给的是**已有身份的一把新钥匙** —— 一个被攻陷的 panel 本来就能以该用户
   身份调用一切,多签一把 token 不扩大它已经拥有的权限,而且用户能自己在台账里看见并撤销。
"""
from __future__ import annotations

import re

import admission as ADMISSION
import persona as PERSONA
import principal_ctx as PC
from mcp.server.fastmcp import Context

# 机器名:人读的标签,会进审计行与台账页。收窄到无歧义的形状。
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
        # 同名机器先撤旧的 —— 重新接一台机器是常见动作,留两把有效 token 只会让台账变糊。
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
