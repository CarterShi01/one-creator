"""brain-mcp · projection/adapters — 各真相源的【只读】适配器。

每个模块只做一件事:把既有公开读面的产出取回来。**一律不写、不 patch、不改被调方**。
所有 import 都是**懒加载**且允许抛错——裸 host(无 hermes/docker)上抛错是预期,
由 `snapshot.probe()` 兜成该源 `ok:false`,其余源照常产出(可用性不做乘法)。
"""
