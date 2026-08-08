"""brain-mcp · domains/memory/memory_api —— 中心 Memory 空间的 MCP 面(storage-convergence M1c)。

设计见 [`docs/design/memory-plane.md`](../../../docs/design/memory-plane.md)。

## 为什么写面也在这里(而不是另开 usecase 门)

`memory-plane.md` §6 定了**写回走 MCP**:手侧只有可丢弃 cache,产物经这几个工具回中心。
读写是同一个域的两半,拆到两个目录会让"这个域的工具在哪"这个问题没有答案。

> 目录归位是下一阶段的事(`intent/` 二级目录按 domain 闭集重切)。本轮不动目录,
> 只保证**同一个域的工具住在同一个文件里**。

## 名字为什么不是 `memory_read` / `memory_write`

`memory_write` / `memory_ingest_adr` 是座舱兼容写面(`memory_tools.py`)。M6 #1 后
它们的运行期落点也收到了中心 Memory 空间,但工具名仍保留给旧座舱调用。
故新单元面继续用 `memory_<noun>_<verb>`,零碰撞。

## 三条边界(逐条对应 memory-plane.md)

1. **归属闸在业务层**(`memory_center`),不在引擎 —— 引擎没有租户模型。
2. **owner 由 principal 决定**,不由入参自称:工具签名里**根本没有 owner 参数**。
   这是 `tenancy.md` §7 的做法 —— 删掉参数,而不是加校验(留着参数会诱导下一个人照抄)。
3. **fail-closed 同貌**:看不见 / 不存在 / 语法不合,一律 `not_found`。
"""
from __future__ import annotations

try:
    from mcp.server.fastmcp import Context
except ModuleNotFoundError:            # selftest 环境无 mcp
    Context = object

import memory_center as MC
import mutation_contract as MUTATION
import principal_ctx

TOOLS = frozenset({
    "memory_unit_open", "memory_unit_list",
    "memory_doc_read", "memory_doc_write", "memory_find",
    "memory_cache_pull",
})


def _who():
    """本次调用的 principal。**取不到就是匿名,不兜底成创始人。**

    CLAUDE.md 的硬规则:「认不出身份 = 匿名,不是创始人。任何『兜底成 founder』的默认都是灾难。」
    """
    return principal_ctx.current_or("") or ""


def _error(exc):
    if isinstance(exc, MC.MemoryNotFound):
        return {"ok": False, "error": "not_found"}
    return {"ok": False, "error": "rejected", "reason": str(exc)}


def register(mcp, *, io, persona=None, tools=None):
    allowed = TOOLS if tools is None else (TOOLS & set(tools))

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    async def _call(fn, *args, **kwargs):
        try:
            return {"ok": True, **(await io(fn, *args, **kwargs))}
        except MC.MemoryError_ as exc:
            return _error(exc)

    @expose("memory_doc_read")
    async def memory_doc_read(ref: str, byte_budget: int = MC.MAX_BYTES,
                              ctx: Context | None = None) -> dict:
        """读中心 Memory 空间的一篇正文或一个单元的清单。

        `ref` = `work://<project>/<wi_id>-<slug>[/<file>]`。目录 ref 出清单,文件 ref 出正文。
        看不见 / 不存在 / 语法不合 —— 三者同一个 `not_found`。
        """
        return await _call(MC.read, ref, _who(), byte_budget=int(byte_budget))

    @expose("memory_doc_write")
    async def memory_doc_write(ref: str, body: str, doc: str = "note", tier: int = 1,
                               ctx: Context | None = None) -> dict:
        """把一篇产物写回中心。**手侧 cache 不是真相,写回必须经这里。**

        ⚠️ 没有 `owner` 参数是刻意的:它由调用者身份决定。
        `doc` 是文种(闭集见 Context derived view),`tier` ∈ {1, 3}。
        """
        front = {"doc": str(doc or "note"), "tier": int(tier)}
        return await MUTATION.execute_async(
            "memory_doc_write", _call, MC.write, ref, _who(), body=body, front=front)

    @expose("memory_find")
    async def memory_find(query: str, project: str | None = None, limit: int = 20,
                          ctx: Context | None = None) -> dict:
        """全文搜。结果**逐条过可见性** —— 引擎不认识 owner,闸在业务层。"""
        return await _call(MC.search, query, _who(),
                           project=project, limit=int(limit))

    @expose("memory_unit_open")
    async def memory_unit_open(project: str, unit: str,
                               ctx: Context | None = None) -> dict:
        """建一个单期 Context 单元的目录骨架(幂等)。`unit` = `<wi_id>-<slug>`。"""
        return await MUTATION.execute_async(
            "memory_unit_open", _call, MC.create_unit, project, unit, _who())

    @expose("memory_unit_list")
    async def memory_unit_list(project: str, ctx: Context | None = None) -> dict:
        """列这个项目下我看得见的单期单元。"""
        return await _call(MC.list_units, project, _who())

    @expose("memory_cache_pull")
    async def memory_cache_pull(project: str, unit: str | None = None,
                                ctx: Context | None = None) -> dict:
        """把我看得见的单元下发成本地**可丢弃 cache**(`~/.oc/cache/<project>/…`)。

        cache 不是真相:随时可删、不备份、不进 git、换机重拉。
        **本地改动不会自动生效** —— 要生效必须经 `memory_doc_write` 回中心。
        """
        return await _call(MC.export_cache, project, _who(), unit=unit)

    return sorted(allowed)
