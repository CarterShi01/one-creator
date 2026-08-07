"""brain-mcp/app/http/admission_routes.py — 准入清单端点(ADR 0072 终态)。

## 它替掉了什么

准入清单原本这么走(ADR 0064,隧道之前的设计):

    admission.py generate/revoke
      → dump_bundle.py 写 bus `bundles/admission.json`
        → git push → GitHub
          → 网关 git fetch + git show 读出来

那时私域与公网**之间没有连接**,拿一个中立 git 仓当邮筒是唯一能穿透的办法。
ADR 0072 打通 tailnet 隧道后这个前提没了 —— 为了传一个 sha256 列表,
挂着一个独立仓库 + 一把 deploy key + 一个 10 分钟 cron,是纯粹的残留复杂度。
(那两个脚本已于 2026-07-28 删除。)

现在网关直接问大脑要:

    GET /admission → {"keys": ["<sha256>", ...]}

顺带修掉一个真实缺陷:原链路下 `admission.py revoke` 撤销一个 token,
最坏要等 **10 分钟 cron + 60 秒缓存**才真正失效。撤销令牌等 10 分钟不合理。
现在最坏 60 秒(网关侧缓存),源头一改即生效。

## 为什么这条路由不进网关白名单

网关的 ALLOW 是 `["/mcp", "/cockpit/", "/bundle/", "/oc"]` —— **`/admission` 不在里面**,
这是有意的:它是网关**自己**要用的东西,不是给手的。手不该能把准入清单拉出来。

清单里只有 hash、没有明文(明文只在 `generate()` 返回的那一次存在),
所以即使泄漏也不能直接用;但没有任何理由让它可达 —— 少一个出口就少一片攻击面。

## 谁能调它

只有能到达 `:8932` 的人,而那由 tailnet ACL 定死(`tag:public-gw → tag:brain:8932`)。
网关的身份**在网络层已经被认证过了**,不需要再叠一层 git deploy key —— 那是重复的信任机制。
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = _HERE
while _BRAIN != os.path.dirname(_BRAIN) and not os.path.isfile(os.path.join(_BRAIN, "_paths.py")):
    _BRAIN = os.path.dirname(_BRAIN)
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)
import _paths  # noqa: F401,E402 — brain-mcp 全子目录入 path(app/kernel/domains 在其中)


def _admission():
    """准入模块 —— 唯一真相源,本模块只做搬运,不做第二套实现。

    2026-07-28 前它住 `dumper/`,这里要手动 `sys.path.insert` 才够得着;
    现已迁入 `kernel/boundary/`(它本来就是一道边界),由 `_paths.py` 挂载 → 扁平 import。
    """
    import admission  # noqa: E402  kernel/boundary/admission.py
    return admission


def public_keys():
    """未撤销 key 的 hash 清单。形状与 `kernel/boundary/admission.py::export_public()` 完全一致 ——
    公网侧 `shared/admission.ts` 按这个形状解析,换源不换契约。"""
    return _admission().export_public()


def register(mcp):
    """把准入清单挂成一条只读路由。starlette 在这里才 import,理由同 cockpit_routes。"""
    from starlette.responses import JSONResponse

    @mcp.custom_route("/admission", methods=["GET"])
    async def _admission_list(request):  # noqa: ANN001
        # 不缓存:清单极小(一行 JSON),而撤销要尽快生效 —— 这里省下的毫秒
        # 换来的是撤销延迟,不划算。网关侧自己有 60s 缓存,足够挡住频率。
        try:
            doc = public_keys()
        except Exception as e:
            # 读不到清单时**不能**返回空列表:公网侧 fail-closed 会把它当成"零个有效 key",
            # 手会集体 401,而真实原因是私域读文件失败 —— 必须让它以错误形态出去,
            # 好让网关能区分"清单是空的"和"清单读不到"。
            return JSONResponse({"error": f"admission unavailable: {type(e).__name__}"},
                                status_code=503)
        return JSONResponse(doc, headers={"cache-control": "no-store"})


def selftest():
    """离线自检:清单可取 + 形状合法 + 只含 hash 不含明文。不起 HTTP。"""
    ok = []

    def chk(desc, cond, got=None):
        print(("  ✓ " if cond else "  ✗ ") + desc + ("" if cond else f"  | got: {got!r}"))
        ok.append(bool(cond))

    doc = public_keys()
    chk("清单可取", isinstance(doc, dict), type(doc).__name__)
    chk("形状是 {keys:[...]}", isinstance(doc.get("keys"), list), sorted(doc))

    keys = doc.get("keys") or []
    chk("每项都是 64 位 hex(sha256)",
        all(isinstance(k, str) and len(k) == 64 and all(c in "0123456789abcdef" for c in k) for k in keys),
        keys[:2])

    # 明文泄漏是这条路由唯一致命的失败模式,单独验:私域清单里的字段一个都不能混进来
    raw = _admission().list_entries()
    leaked = [f for f in ("label", "issued_at", "revoked", "token", "plain") if f in json.dumps(doc)]
    chk("不含 label/issued_at/revoked 等私域字段", not leaked, leaked)
    chk("撤销的 key 不出现在清单里",
        all(e["hash"] not in keys for e in raw if e.get("revoked")),
        [e.get("label") for e in raw if e.get("revoked")])

    chk("可 JSON 序列化(要经 HTTP 出去)", isinstance(json.dumps(doc), str))

    print(f"\nadmission_routes selftest: {sum(ok)} 过 · {len(ok) - sum(ok)} 败")
    return all(ok)


if __name__ == "__main__":
    sys.exit(0 if selftest() else 1)
