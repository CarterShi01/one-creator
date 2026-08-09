"""brain-mcp · architecture_api —— 系统全景模型的查询面(只读)。

`/brain <自然语言>` 与座舱行动窗口的**第一落点**:先问「这是什么、归哪根轴、canon 在哪、
谁管、代码在哪」,认出来了就直接回答并转派;认不出来才走原来的路。

## 三个动词,递进

    architecture_map()        这个系统由什么组成          → 六轴全景
    architecture_locate(x)    X 是什么 / 归哪 / 谁管       → 一次答清 5 个问题
    architecture_impact(x)    改 X 要动哪些地方            → 沿边走一跳的清单

## 只读,没有写口(刻意的)

改系统要去改**对应的声明源**:轴 → `architecture/core/axes.yaml` ·
公民 → `<citizen>/domain.yaml` · 概念 → 语义卡 · canon → 设计章。
**一个能写的全景模型会立刻变成真相源,那就是母域** —— 本仓已犯过三次同样的错
(team 装全系统能力 · context 装 domain 协议 · capability 半套骨架)。

薄包装 `architecture/api.py`(唯一读门),本模块不持任何模型逻辑。
"""

import _repo


def _api():
    return _repo.architecture_api()


def register(mcp, *, io, persona=None):
    @mcp.tool()
    async def architecture_map() -> dict:
        """这个系统由什么组成 —— 六根功能轴,每根挂着哪些一级公民 / 模块 / 概念 / canon 章节。

        先调它再调别的:它给的是路标,`architecture_locate` 才是下钻。
        六轴 = 声明面(有什么)· 上下文面(产生了什么)· 控制面(怎么操作)·
        命令面(怎么触达)· 存储面(住哪)· 治理面(谁管)。"""
        return await io(lambda: {"axes": _api().map()})

    @mcp.tool()
    async def architecture_locate(query: str) -> dict:
        """一次答清 5 个问题:X 是什么 · 归哪根轴 · canon 章节在哪 · 谁管 · 声明源在哪。

        `query` 可以是概念名(carrier / WorkItem)、别名、目录路径
        (`brain-mcp/kernel/oc_store.py`)、或节点 id(`axis.storage`)。
        **认不出就说认不出**,不做模糊猜测 —— 猜错一个节点比说「没找到」更坏。"""
        return await io(_api().locate, query)

    @mcp.tool()
    async def architecture_impact(query: str) -> dict:
        """改 X 要动哪些地方 —— 同轴的邻居 · 该更新的 canon 章节 · 谁管它 · 依赖关系。

        给的是**该看的清单**,不替你判断改不改。只走一跳:两跳之后几乎连通全图,
        那等于没有信息。"""
        return await io(_api().impact, query)

    return {"architecture_map", "architecture_locate", "architecture_impact"}
