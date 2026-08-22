"""brain-mcp · architecture_api —— 系统全景与基础设施图的查询面(只读)。

`/brain <自然语言>` 与座舱行动窗口的**第一落点**:先问「这是什么、归哪根轴、canon 在哪、
谁管、代码在哪」,认出来了就直接回答并转派;认不出来才走原来的路。

## 三个动词,递进

    architecture_map()        这个系统由什么组成          → 六轴全景
    architecture_locate(x)    X 是什么 / 归哪 / 谁管       → 一次答清 5 个问题
    architecture_impact(x)    改 X 要动哪些地方            → 沿边走一跳的清单

Infra 域另以同一入口注册一个 `infra_query`：它仍只读取 Infra 自己的声明图，
这里仅承担无歧义加载与一次性 MCP 注册，不复制模型或查询实现。

## 只读,没有写口(刻意的)

改系统要去改**对应的声明源**:轴 → `architecture/core/axes.yaml` ·
公民 → `DomainDefinition/Manager → DomainSurface v2` · 概念 → 语义卡 · canon → 设计章。
**一个能写的全景模型会立刻变成真相源,那就是母域** —— 本仓已犯过三次同样的错
(team 装全系统能力 · context 装 domain 协议 · capability 半套骨架)。

薄包装 `architecture/api.py`(唯一读门),本模块不持任何模型逻辑。
"""

import _repo
import oc_app_bridge


def _api():
    return _repo.architecture_api()


def register(mcp, *, io, persona=None):
    """注册 Architecture 三件与 Infra 单一图查询(ADR 0103/0114)。

    **description 逐字未变** —— 工具的文案来自方法 docstring,而模型读的就是它。
    迁移期把原文整段搬进了 `architecture/manager.py`,这里不再留第二份。

    这个域**零写口**且不该有:一个能写的全景模型会立刻变成真相源,那就是母域。
    所以没有 `inject`/`guard`/`on_error` 三个钩子 —— 全景模型对三面是同一份,
    它本来就是路标,不含任何人的私有数据。
    """
    del persona

    @mcp.tool()
    async def architecture_map() -> dict:
        """What this system is made of: six axes and their declared contents."""
        return await io(oc_app_bridge.architecture_map)

    @mcp.tool()
    async def architecture_locate(query: str) -> dict:
        """Locate ownership, declaration, canon and governance for an architecture node."""
        return await io(oc_app_bridge.architecture_locate, query)

    @mcp.tool()
    async def architecture_impact(query: str) -> dict:
        """Read the one-hop architecture impact surface for a node."""
        return await io(oc_app_bridge.architecture_impact, query)

    @mcp.tool()
    async def infra_query(start: str | None = None, direction: str | None = None,
                          follow: list[str] | None = None, depth: int | None = None,
                          goal: str | None = None, subject: str | None = None) -> dict:
        """Query the infrastructure graph or a declaration-backed procedure gap."""
        return await io(oc_app_bridge.infra_query, start=start, direction=direction,
                        follow=follow, depth=depth, goal=goal, subject=subject)

    return {"architecture_map", "architecture_locate", "architecture_impact", "infra_query"}
