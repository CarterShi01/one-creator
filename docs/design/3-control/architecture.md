---
doc: design
title: "Architecture — 系统全景只读索引"
status: current
canon_ref: control
owns: [architecture]
summary: "Architecture Module 把轴声明、OC App capability manifest、Cockpit 语义目录与 design frontmatter join 成可追溯系统图，并只提供 map/locate/impact 三个查询。"
last_reconciled: "2026-08-25"
---

# Architecture

术语：[Capability](../glossary.md#capability) · [Application](../glossary.md#application) ·
[Domain](../glossary.md#domain) · [Cockpit](../glossary.md#cockpit) · [canon](../glossary.md#canon)

## 它解决什么问题

“这个概念是什么、归哪、源在哪、改它影响谁”不应每次靠扫描全仓临时拼答案。Architecture 提供一张
可查询的全景索引，让 Agent 和 Cockpit 先定位，再去 owner 的真相源读取细节。

## 只读派生图

Architecture 只拥有“轴与分类关系”这类模型事实，不拥有被索引对象的事实。每个非 axis 节点必须带
`source_ref` 指回另一个已入 Git 的声明；没有源就不能进入图。运行时没有写口，只有：

| 查询 | 回答 |
|---|---|
| `map()` | 六根轴及其节点 |
| `locate(query)` | 名称、别名、路径或 id 在哪里、源是什么 |
| `impact(query)` | 同轴邻居、相关 canon 与依赖关系 |

公开合同在 `oc_app/modules/architecture/api/facade.py:4`，Domain graph 负责查询语义，Application 从
只读 JSON source 装载当前模型。

## 编译输入

```text
oc_app/modules/architecture/adapters/declaration_data/core/axes.yaml
    轴、module/capability 分类与 semantic domain→axis 映射
.gen/oc-app-capability-manifest.v2.json
    当前 Contexture Role/Tool 公开面
cockpit/panel/resources/semantic/core.v1.json
    当前概念卡、关系与 source refs
docs/design/** frontmatter
    canon 章节及摘要
                 │
                 ▼ tools/architecture/gen_system_model.py
oc_app/modules/architecture/adapters/declaration_data/views/system-model.v1.json
```

生成器只 join 已有声明。节点词汇与 relation 词汇在同模块的 `core/vocabulary.yaml`，schema 验证开放
词汇、引用与分类闭包。Capability 清单、语义卡或 Canon 摘要改变后重新生成；限定生成路径的 Git diff
负责暴露漂移。

运行时 adapter `oc_app/modules/architecture/adapters/json_source.py:4` 只读生成 JSON；
`ArchitectureApplication` 每次把它包装成 Domain graph，不扫描仓库，也不写任何源文件。

## 自检

```bash
python3 tools/architecture/gen_system_model.py
python3 tools/architecture/validate_model.py
git diff --exit-code -- oc_app/modules/architecture/adapters/declaration_data/views/system-model.v1.json
```

实现锚点：`tools/architecture/gen_system_model.py:1`、
`oc_app/modules/architecture/adapters/json_source.py:4`、
`oc_app/modules/architecture/application/service.py:7`、
`oc_app/capabilities/architecture/role.py:4`。
