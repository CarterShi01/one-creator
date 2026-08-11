"""brain-mcp/kernel/boundary/audit.py — 跨域调用审计(ADR 0072 落地阶段 2)。

隧道打通之后,私域 brain-mcp 会收到**来自公网网关的调用**。ADR 0072 §五缓解清单第 4 条
要求:记录每次调用的「工具/路径 + 透传的手身份 + 来源 IP」。

身份怎么来:MCP 协议层没有标准的 principal 传递位,故约定 **HTTP header**
  `X-OC-Hand: <name>`   由公网 `gw` 在转发时按 token→hand 映射填入
  `X-OC-Face: public`   标记这条来自公网面(私域本地调用没有这个头)

网关**不能**自称身份免责:头是网关填的,但网关自身要过 tailnet ACL 才连得上,
且这里把「来源 IP + 声称的身份」一起记 —— 对不上就是可查的异常。

只做记录,不做拒绝。拒绝仍归 `kernel/boundary/persona.py` 的 surface 门(那是能力边界),
本模块是**可观测性**,不是第二道门 —— 两者别混。
"""
import json
import os
import sys
import time

try:
    import storage_port
except ImportError:  # pragma: no cover - standalone selftest without bootstrap.
    storage_port = None

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = _HERE
while _BRAIN != os.path.dirname(_BRAIN) and not os.path.isfile(os.path.join(_BRAIN, "_paths.py")):
    _BRAIN = os.path.dirname(_BRAIN)
_REPO = os.path.dirname(_BRAIN)

HAND_HEADER = "x-oc-hand"
FACE_HEADER = "x-oc-face"
# 实施计划 W1:调用者身份。与 `x-oc-hand` 同一条纪律 —— **公网侧先剥后注**
# (`cockpit/gateway/src/proxy.ts` 的 STRIP 集合),请求方伪造不了。
PRINCIPAL_HEADER = "x-oc-principal"


def log_path():
    """Cross-domain audit log under the Storage audit ledger."""
    p = os.environ.get("OC_AUDIT_LOG")
    if p:
        return os.path.abspath(os.path.expanduser(p))
    if storage_port is not None and storage_port.configured():
        return os.path.join(storage_port.container("ledger.audit"), "cross-domain.jsonl")
    hh = os.environ.get("HERMES_HOME") or os.path.join(_REPO, "hermes-home")
    return os.path.join(os.path.abspath(os.path.expanduser(hh)), "audit", "cross-domain.jsonl")


def _clip(v, n=200):
    return None if v is None else str(v)[:n]


def _principal_of(headers_lower):
    """从**已小写化**的头字典里取 principal,过形状闸。非法/缺失一律 None(= 匿名)。

    fail-closed 是刻意的:头是外部可控输入。松一格 —— 比如接受任意字符串 ——
    就等于给了一个冒充面,而它最终会被拿去解析目录名(W6)。
    """
    import principal_ctx
    return principal_ctx.normalize(headers_lower.get(PRINCIPAL_HEADER))


def record(path, method, headers=None, client=None, extra=None):
    """追加一条审计。**永不抛** —— 审计失败不该带停真实调用。"""
    try:
        h = {k.lower(): v for k, v in dict(headers or {}).items()}
        face = h.get(FACE_HEADER)
        if not face and not os.environ.get("OC_AUDIT_ALL"):
            return None            # 私域本地调用不记(量大且无跨域风险);OC_AUDIT_ALL=1 全记
        row = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "face": _clip(face, 20),
            "hand": _clip(h.get(HAND_HEADER), 60) or "(未声明)",
            # 实施计划 W1:记的是**过了形状闸之后**的值,不是原始头 ——
            # 审计行里出现一个非法 principal 会让人以为系统接受了它。
            "principal": _principal_of(h) or "(未声明)",
            "client": _clip(client, 60),
            "method": _clip(method, 10),
            "path": _clip(path, 200),
        }
        if extra:
            row.update({k: _clip(v) for k, v in extra.items()})
        p = log_path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row
    except Exception:              # noqa: BLE001  审计是旁路,任何失败都吞掉
        return None


def middleware(app):
    """ASGI 中间件:一处看全部请求,**不必碰任何一个工具实现**。

    挂在 FastMCP 的 http app 外层,`/mcp` 与 `/cockpit/*` 全覆盖。

    做两件事(实施计划 W1 之后):
      ① 审计 —— 原有职责,只记不拒;
      ② **把调用者身份放进 contextvar** —— 这是整个用户维度的注入点。
         选这里而不是逐个工具:一处覆盖全部路由,且工具实现零改动。

    ⚠️ 用 `contextvars`,**不碰 `os.environ`**。env 是进程全局的,并发请求下
    A 的身份会被 B 覆盖且不报错 —— 只是安静地把 A 的数据发给 B。
    见 `gate/principal_ctx.py` 的 docstring。

    ⚠️ `reset` 必须在 `finally` 里:上游抛异常时不 reset 会把身份泄进
    同一 task 的后续代码。ASGI 里每个请求是独立 task,但 `copy_context` 的
    继承关系让"泄漏"在某些服务器实现下是真的可能。
    """
    async def _mw(scope, receive, send):
        if scope.get("type") != "http":
            await app(scope, receive, send)
            return
        hdrs = {k.decode("latin-1").lower(): v.decode("latin-1")
                for k, v in (scope.get("headers") or [])}
        cli = (scope.get("client") or ("", 0))[0]
        record(scope.get("path", ""), scope.get("method", ""), headers=hdrs, client=cli)

        import principal_ctx
        token = principal_ctx.set_current(_principal_of(hdrs))
        # ★ 同时带上"从哪道门进来"(ADR 0091)。无身份时两道门的正解相反:
        #   本地/tailnet 无身份 → 进程级 principal 是对的;公网面无身份 → 必须匿名。
        #   判据在 `gate/viewer.py`,这里只把事实带进上下文,与 principal 同一条 finally 复位。
        face_token = principal_ctx.set_public_face(hdrs.get(FACE_HEADER) == "public")
        try:
            await app(scope, receive, send)
        finally:
            principal_ctx.reset_public_face(face_token)
            principal_ctx.reset(token)
    return _mw


def selftest():
    import tempfile
    ok = []

    def chk(d, c, got=None):
        print(("  ✓ " if c else "  ✗ ") + d + ("" if c else f"  | got: {got!r}"))
        ok.append(bool(c))

    tmp = tempfile.mkdtemp(prefix="oc-audit-")
    saved = os.environ.get("OC_AUDIT_LOG")
    os.environ["OC_AUDIT_LOG"] = os.path.join(tmp, "a.jsonl")
    try:
        chk("私域本地调用不记(无 face 头)",
            record("/mcp", "POST", headers={"content-type": "application/json"}) is None)

        r = record("/mcp", "POST",
                   headers={"X-OC-Face": "public", "X-OC-Hand": "cc-mac"},
                   client="100.64.0.9")
        chk("公网调用记下手身份", r and r["hand"] == "cc-mac", r)
        chk("同时记来源 IP(声称身份 vs 来源可对账)", r and r["client"] == "100.64.0.9", r)

        r2 = record("/cockpit/snapshot", "GET", headers={"X-OC-Face": "public"})
        chk("未声明身份记成 (未声明) 而非丢弃", r2 and r2["hand"] == "(未声明)", r2)

        lines = open(os.environ["OC_AUDIT_LOG"], encoding="utf-8").read().strip().splitlines()
        chk("jsonl 每行可解析", all(json.loads(x) for x in lines), len(lines))
        chk("恰好 2 条(本地那条没进)", len(lines) == 2, len(lines))

        # 旁路纪律:落点不可写时**返回 None 且不抛**。造一个真失败:拿已存在的文件当父目录。
        blocker = os.path.join(tmp, "blocker")
        open(blocker, "w").close()
        os.environ["OC_AUDIT_LOG"] = os.path.join(blocker, "a.jsonl")
        raised = False
        try:
            r3 = record("/x", "GET", headers={"X-OC-Face": "public"})
        except Exception:  # noqa: BLE001
            raised, r3 = True, "raised"
        chk("落点不可写时不抛、返回 None", (not raised) and r3 is None, r3)
    finally:
        if saved is None:
            os.environ.pop("OC_AUDIT_LOG", None)
        else:
            os.environ["OC_AUDIT_LOG"] = saved

    print(f"\naudit selftest: {sum(ok)} 过 · {len(ok) - sum(ok)} 败")
    return all(ok)


if __name__ == "__main__":
    sys.exit(0 if selftest() else 1)
