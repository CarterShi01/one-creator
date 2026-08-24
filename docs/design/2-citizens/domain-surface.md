---
doc: design
title: "DomainSurface 编译 — 声明怎么变成可核验的公开面"
status: current
domains: [architecture, desk, goal, infra, memory, notebook, project, project-intent, team, workitem]
canon_ref: citizens
owns: []
summary: "domain/compiler/ 四步把每个公民的声明编译成同一份 DomainSurfaceCatalog：discover 找声明不导入消费者模块，reflect 把 Manager 装饰器或 domain.yaml 反射成结构，catalog 做跨公民闭包检查（比如每个 storage:// 引用必须是真实声明的存储位），serialize 出确定性字节。"
last_reconciled: "2026-08-17"
---

# DomainSurface 编译

## 它解决什么问题

[`citizens.md`](citizens.md) 说"两条声明路都收敛到同一个结构"，这一篇讲**收敛这件事本身
怎么做到、编译器怎么保证它不是自欺欺人**。一个公民自称"我拥有 `storage://memory.global`"
是容易的——难的是让系统在编译期就能拒绝一个指向不存在[Storage](../glossary.md#storage)
位置的声明，而不是等运行时才炸。产出物是同一份 [DomainSurface](../glossary.md#domainsurface)——
一份 Surface 只携带 ref、title/summary、[truth](../glossary.md#truth)、objects、operations、
resources 与可选的 [operator](../glossary.md#operator)。

## 四步流水线

`domain/compiler/` 下四个模块各管一步，不共享状态：

```
discover.py   找到每个公民的声明源（manager.py 或 domain.yaml），不导入消费者模块
     ↓
reflect.py    把 Manager 装饰器或 domain.yaml 反射成统一的 Operation/Resource 结构
     ↓
catalog.py    跨公民闭包检查 + 组装成 DomainSurfaceCatalog
     ↓
serialize.py  确定性 JSON 输出（content_digest 稳定，同输入必同输出）
```

`build_surfaces.py --check` 把这四步串成一次漂移门：重编一遍、跟 `.gen/domain-surfaces.v2.json`
比对，不一致就红。

## discover：找声明，不导入消费者

`domain/compiler/discover.py:9` 的 `DOMAIN_DIRS` 是十个公民目录的白名单，`MANAGERS` 字典把
用 typed [Manager](../glossary.md#manager) 的七个公民映射到各自的类路径（如
`"architecture": "architecture.manager:ArchitectureManager"`）。用 `domain.yaml` 的三个公民
（memory、notebook、desk）不在 `MANAGERS` 里，走另一条读 yaml 文件的分支。

**只读声明，不导入消费者模块**——这条边界让 discover 阶段本身保持轻量，不会因为某个公民
的运行时依赖（数据库连接、外部服务客户端）而失败。

### 域名不是目录名

一个域的身份是扁平 kebab-case id（`domain/refs.py:13` 的 `_ID_RE`），**装不下路径分隔符**——
`domain://a/b` 构造不出来。所以一个公民的目录可以搬，而它的 ref、schema、工具名一个都不用跟着搬。

这份自由的前提是**落点只声明一次**：`DOMAIN_PATHS`（`domain/compiler/discover.py:31`）记录
目录与域名不同的那些公民——今天是 `project-intent`，它住 `project/intent/`——
`domain_dir()`（同文件 `:41`）是唯一的解析口，reflect 与
`tools/verification/check_domain_layout.py:14` 都从这里取。在每个用到的地方各写一次
`repo / <域名>`，就等于把「这个域叫 X」偷偷变成「这个域住在 ./X」，搬家时两者必须一起改，
而漏掉哪一处不会有人告诉你。

漏掉的后果是静默的：找不到源文件的公民，`source_digest` 会算成**空输入的哈希**——一个常数，
此后任何改动都不会让它变，漂移门于是永远绿着盯住一个空集合。因此 reflect 在算摘要前先要求
typed Manager 公民的 `manager.py` 真的在它声明的家里（`domain/compiler/reflect.py:229`），
红绿例在 `domain/tests/selftest_surface_v2.py:79`。

## catalog：跨公民闭包检查

`domain/compiler/catalog.py:17` 的 `_declared_stores` 读 `storage/core/layout.yaml` 拿到
所有真实声明的存储位，`_check_storage_closure` 校验**每个公民声明的 `storage://` 引用都必须
在这张表里**——公民不能凭空声称自己写着一个 Storage 从未托管过的位置。

这是编译期能做、运行时该做但更贵的一类检查：**声明之间的交叉引用必须闭合**，
不闭合的声明在编译这一刻就该被挡下，而不是留到某次运行时读写失败才发现。

## serialize：确定性字节

`domain/compiler/serialize.py` 产出 `content_digest` 与 `source_digest`——同样的输入必须
产出同样的字节，这样 `.gen/domain-surfaces.v2.json` 才能被下游
（[Agent Profile](../glossary.md#agent-profile)，见 [`agent-profile.md`](../3-control/agent-profile.md)；
[Brain MCP](../glossary.md#brain-mcp)，见 [`brain-mcp.md`](../3-control/brain-mcp.md)）
当作可信的中间真相，漂移门也才能用简单的字节比对
而不是语义 diff 去判断"变没变"。

## 自检

```bash
uv run contexture check
python3 tools/verification/check_domain_layout.py
python3 -m oc_app.tests.check_application_root
```

实现锚点：`oc_app/app.py`、`oc_app/tests/check_application_root.py`、
`tools/verification/check_domain_layout.py`。
