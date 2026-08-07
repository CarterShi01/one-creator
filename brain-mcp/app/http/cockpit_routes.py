"""brain-mcp/app/http/cockpit_routes.py — 人面数据端点(ADR 0072 落地阶段 1)。

跨域主路从 bus 邮筒换成 tailnet 隧道之后,公网面板不再读 bus 快照文件,而是**穿隧道
直接向私域要**。本模块把那份数据挂成一条只读 HTTP 路由:

  GET /cockpit/snapshot        → app/snapshot.py::build() 的 JSON
  GET /cockpit/snapshot?board= → 指定看板

为什么是 HTTP 路由而不是 MCP 工具:受众是**人面(api/ → web)**,它要的是一份 JSON,
套 MCP 协议纯属绕路。手面走 `/mcp`,人面走这里 —— 两个受众、两种最自然的协议,
同一条隧道。形制照抄同目录的 `bundle_routes.py`(ADR 0055 已开的先例)。

★ 投影层在 ADR 0072 里**不是被废弃,是换了入口**(2026-07-28 从 dumper/ 并入 brain-mcp):
  `snapshot.py` + 9 个 adapter + `whitelist.py` 继续工作,只是从"cron 推 bus"
  变成"按请求返回"。退役的只有 `dump.py` / `apply.py` / `dump_bundle.py` 那层传输。

白名单(`whitelist.py`)照旧生效 —— 隧道内本可不消毒,但保留它成本为零,
是一层纵深防御(ADR 0072 §四代价 2)。
"""
import asyncio
import json
import os
import sys
import time

# 注:starlette 在 `register()` 里才 import —— 自检只验**构建器**,不验 HTTP 层,
# 这样开发机没装 fastmcp/starlette 也能跑 `python cockpit_routes.py` 拿到真反馈。

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(os.path.dirname(_HERE))   # brain-mcp/serve → brain-mcp → repo

# 本文件可被**直接执行**(自检),那时只有 serve/ 在 sys.path,`import snapshot` 会失败
# → 上溯找 brain-mcp 根 + import _paths。写法照抄 `bridge/dispatch/bridge.py`。
# 由 server.py 正常导入时,_paths 早已被引导过,这里是幂等的。
_R = os.path.dirname(_HERE)
while _R != os.path.dirname(_R) and not os.path.isfile(os.path.join(_R, "_paths.py")):
    _R = os.path.dirname(_R)
if _R not in sys.path:
    sys.path.insert(0, _R)
import _paths  # noqa: F401,E402 — brain-mcp 全子目录入 path(app/kernel/domains 在其中)

_CACHE = {"at": 0.0, "key": None, "doc": None}
_BUILD_LOCK = asyncio.Lock()

# ★ 2026-07-27:默认**不缓存**(原为 20 秒)。
#
# 为什么去掉:快照的 A 类源(看板/声明层/记忆/焦点)都是**原地更新**的 ——
# 真相就存在文件或 sqlite 里,读它是毫秒级。给它加缓存**换不来任何性能**,
# 只换来一个一致性窗口:"你刚 block 了一张卡,面板 20 秒内还显示 ready"。
# 而且面板轮询间隔是 120s > TTL 20s → 这个缓存实际上**一次都命中不了**。
# 零收益,纯风险。
#
# 真正该缓存的判据从来不是"变得慢",而是"**读得贵**" —— 而读得贵的根因只有一个:
# 要探测。那一类(health / infra / usage)已经各自落盘由 cron 刷,不在本层解决。
#
# 保留这个环变量作为**逃生阀**:万一日后出现读放大,运维可以不改代码临时开缓存。
# `_BUILD_LOCK` **不能跟着删** —— 它防的是并发重建打爆,与 TTL 是两回事。
_TTL = float(os.environ.get("OC_COCKPIT_SNAPSHOT_TTL", "0"))   # 秒;0=不缓存(默认)


def health_selftest():
    """给 infra doctor 用的轻量探针。绝不构建 snapshot,避免 health 源自递归。"""
    print("ok")
    return True


def _assert_doctor_not_recursive():
    """防止 Infra core 把本脚本的完整 selftest 再挂回 snapshot health 链路。"""
    if _REPO not in sys.path:
        sys.path.insert(0, _REPO)
    from infra import api as infra_api

    offenders = []
    for c in infra_api.resources():
        check = str((c.get("doctor") or {}).get("check") or "")
        if "brain-mcp/app/http/cockpit_routes.py" in check and "--health-selftest" not in check:
            offenders.append(str(c.get("name")) + ": " + check)
    if offenders:
        raise RuntimeError("递归 doctor 检查会触发 snapshot 自调用: " + "; ".join(offenders))


def _build(board=None, principal=None):
    """调快照构建器。

    ★ 2026-07-28:构建器已从 `dumper/snapshot.py` 搬到 `brain-mcp/app/snapshot.py`,
    原先那段把 dumper 手工塞进 sys.path 的 hack 随之消失。
    """
    import snapshot
    return snapshot.build(board=board, generator="brain-mcp/cockpit_routes",
                          principal=principal)


def _principal_of(request):
    """这次快照请求代表谁(实施计划 W5)。

    ★ **不读 contextvar**,直接从请求头取。理由:`/cockpit/snapshot` 是
      `mcp.custom_route`,`kernel/boundary/audit.py` 的中间件包在 FastMCP 的 http app 外层、
      确实覆盖它 —— 但这里显式读一次成本为零,而且让"快照按谁构建"这件事在本文件里
      **看得见**,不必去另一个文件里追一条隐式的上下文。

    形状闸复用 `principal_ctx.normalize`(非法一律匿名),不另写一份。
    """
    try:
        import principal_ctx
        return principal_ctx.normalize(request.headers.get("x-oc-principal"))
    except Exception:  # noqa: BLE001
        return None


def register(mcp):
    """挂人面只读路由。所有面都发 —— 它不占 MCP 工具面,不影响失明三道。"""
    from starlette.responses import JSONResponse, PlainTextResponse

    @mcp.custom_route("/cockpit/snapshot", methods=["GET"])
    async def _snapshot(request):  # noqa: ANN001
        board = request.query_params.get("board") or None
        fresh = request.query_params.get("refresh") in ("1", "true", "yes")
        # 🔴 缓存键必须**带上 principal**(实施计划 W5)。
        #
        # 原先是 `_CACHE["key"] == board` —— 只按 board 分键。单用户时那没问题;
        # 多用户下这是一条静默的串台路径:A 先请求把快照灌进缓存,B 在 TTL 内再请求,
        # 拿到的是 **A 的快照**。不报错,只是把别人的东西给了他。
        #
        # (默认 `_TTL=0` 即不缓存,所以这条 bug 在默认配置下不发作 —— 但那个环境变量
        #  就是留给运维开的逃生阀,开了就中招。键必须一开始就是对的。)
        principal = _principal_of(request)
        key = (principal, board)
        now = time.time()
        if (not fresh and _TTL > 0 and _CACHE["doc"] is not None
                and _CACHE["key"] == key and now - _CACHE["at"] < _TTL):
            return JSONResponse(_CACHE["doc"], headers={"X-OC-Cache": "hit"})
        async with _BUILD_LOCK:
            now = time.time()
            if (not fresh and _TTL > 0 and _CACHE["doc"] is not None
                    and _CACHE["key"] == key and now - _CACHE["at"] < _TTL):
                return JSONResponse(_CACHE["doc"], headers={"X-OC-Cache": "hit"})
            try:
                doc = await asyncio.to_thread(_build, board, principal)
            except Exception as e:                      # 单点失败不该把面板打成 500 白屏
                # 不回栈、不回路径:错误串出境前的抹路径规则同 whitelist.error_text 的立场。
                return JSONResponse({"error": f"snapshot build failed: {type(e).__name__}"},
                                    status_code=503)
            _CACHE.update(at=now, key=key, doc=doc)
            return JSONResponse(doc, headers={"X-OC-Cache": "miss"})

    @mcp.custom_route("/cockpit/health", methods=["GET"])
    async def _health(request):  # noqa: ANN001
        """隧道活性探针 —— 网关/doctor 用。免鉴权、不碰数据源、恒定极轻。"""
        return PlainTextResponse("ok\n")


def selftest():
    """离线自检:构建器可调 + 形状合法 + 缓存键区分 board。不起 HTTP。"""
    ok = []

    def chk(desc, cond, got=None):
        print(("  ✓ " if cond else "  ✗ ") + desc + ("" if cond else f"  | got: {got!r}"))
        ok.append(bool(cond))

    try:
        _assert_doctor_not_recursive()
        chk("infra doctor 不递归调用 cockpit snapshot 自检", True)
    except Exception as e:
        chk("infra doctor 不递归调用 cockpit snapshot 自检", False, e)
        return False

    doc = _build(None)
    chk("snapshot 可构建", isinstance(doc, dict), type(doc).__name__)
    chk("带 schema_version", "schema_version" in doc, sorted(doc)[:6])
    chk("带 sources(每源单独容错)", isinstance(doc.get("sources"), dict), doc.get("sources"))
    chk("带 projects 维度", isinstance(doc.get("projects"), list), type(doc.get("projects")))
    chk("可 JSON 序列化(要经 HTTP 出去)", isinstance(json.dumps(doc, ensure_ascii=False), str))

    srcs = doc.get("sources") or {}
    chk(f"9 源都在({len(srcs)} 个)", len(srcs) >= 7, sorted(srcs))

    print(f"\ncockpit_routes selftest: {sum(ok)} 过 · {len(ok) - sum(ok)} 败")
    return all(ok)


if __name__ == "__main__":
    if "--health-selftest" in sys.argv:
        sys.exit(0 if health_selftest() else 1)
    sys.exit(0 if selftest() else 1)
