---
doc: design
title: "适配 Contexture PreProcess/PostProcess"
status: current
summary: "Contexture 0.16 用 PreProcess/PostProcess 取代 Publication 并给框架指令加上固定强调标记；OC 保留自己的 Publication 业务命名，只换基类与关键字。"
canon_ref: modules
last_reconciled: "2026-09-09"
owns: [work, project]
---

# 适配 Contexture PreProcess/PostProcess

术语索引：[Contexture](glossary.md#contexture)、[Role](glossary.md#role)。

## 1. 背景

Contexture 的渐进式披露里，很多约束靠的是"框架把一段话拼进 `instructions`，指望
Agent 读到并遵守"，而不是代码强制。模型能力较弱或上下文变长时，这类约束最先失效。
2026-09-09 的框架侧决定（contexture-mcp [ADR 023](https://github.com/CarterShi01/contexture-mcp/blob/master/docs/adr/023-process-members-and-instruction-emphasis.md)）
针对这个问题做了两件事，都会影响 OC：

1. **`Publication` 被 `PostProcess` 取代，并新增对称的 `PreProcess`。** 原来的
   `Publication` 机制本质上不是"发布"，而是"一个 Role 在某个阶段需要一棵默认收起、
   打开才展开的专属能力子树，外加一句由框架自动生成、业务作者不会漏写的提醒"。收尾
   需要它，开工前的准备同样需要，所以框架把它对称化了。旧名字描述的是 OC 的一种用法，
   不是机制本身，因此被换掉，且不保留兼容别名。
2. **框架自己拼进去的文字，现在有固定的头尾标记包裹。** 业务写的 `instructions` 和
   框架追加的契约文本以前混在同一段里、无法区分；现在框架文本被
   `===== contexture-mcp framework instruction — binding, follow exactly =====`
   包住，必须执行的那一个动作单独提到 `>>> REQUIRED:` 一行。业务原文一个字不改，只是
   前后各多一段。

## 2. OC 侧的决定

**保留 OC 自己的 `Publication` 业务命名，只换基类和关键字。** `TaskPublication`、
`RootTaskPublication`、`ProjectKnowledgePublication` 这些类名继续叫这个名字——"发布任务
产物"在 OC 语境里是准确的业务词汇，而框架基类叫什么与它无关。Python 子类命名和
Contexture 的 containment 层级是两回事：子类继承对 Agent 完全不可见，不产生额外的
`contexture_open` 层级，只有真正被注册进 `post_process=`/`children=` 的节点才占一层。
框架拼出来的标签固定是 `PostProcess:`，来自框架源码里的字面量，不解析任何类名，所以
OC 类名叫什么都不影响 Agent 看到的文本。

因此不新增中间基类、不重命名文件、不改动任何 Role 的 containment 结构。

**暂不使用 `PreProcess`。** OC 目前没有"开工前必须先打开一棵独立检查子树"的真实场景。
框架侧文档已经写明：`PreProcess` 装的是"Agent 必须执行的准备流程"，不是"必须被保证的
不变量"——后者应该写成会拒绝调用的 Tool 代码。等真出现符合前者的场景再引入。

**`binding_instruction` 暂不铺开使用。** 框架新导出了这个函数，供业务给自己
`instructions` 里的硬规则加同样形状的标记（署自己的名字，不能冒充框架）。OC 现有
Role 的 `instructions` 里确实有若干硬规则（如"brief.md 与 inherited.md 由系统托管、
不得编辑"），但其中一部分本来就该做成 Tool 内部的拒绝分支而不是文字标记。这次迁移
只做机械适配，标记哪些句子留到单独一轮盘点，避免把"哪些规则该升级成代码强制"这个
判断混进版本升级里。

## 3. 执行清单

### 3.1 依赖与 vendor

- `vendor/contexture` 是一个**独立的 clone**（自带 `.git`，不被 one-creator 跟踪）。框架侧
  推完 master 后，必须 fetch 并以 detached HEAD 精确 checkout source lock 记录的 0.16.0
  commit；不能只依赖会随分支移动的 `git pull`。否则后续改动会因为 `Publication` 仍然存在
  而"看起来能跑"，或者本地 checkout 与 source lock 不一致。
- `pyproject.toml` 的 `contexture-mcp>=0.15,<0.16` **会把 0.16.0 排除在外**，必须同步
  改成 `>=0.16,<0.17`。这是最容易漏、且漏了会在安装期才报错的一处。

### 3.2 代码改动

| 文件 | 改动 |
| --- | --- |
| `oc_app/capabilities/work/publication.py` | `from contexture import Publication` → `PostProcess`；`TaskPublication`/`RootTaskPublication` 基类跟着换；`RootTaskPublication` 里的 `publication=ProjectKnowledgePublication()` → `post_process=` |
| `oc_app/capabilities/work/execution.py` | `TaskExecutionRole` 的 `publication` 形参与 `super().__init__(publication=...)` → `post_process`；类型标注 `Publication | None` → `PostProcess | None` |
| `oc_app/capabilities/project/publication.py` | 同 work/publication.py 的基类与关键字替换 |

不要全局替换 "publication" 这个词：OC 文档与代码里还有"发布"的一般语义，以及框架自身
`web/route.py` 之类的小写用法，与这次的节点概念无关。以大写 `Publication` 为准逐处确认。

### 3.3 验证

- `uv run contexture check`（或等价的应用编译校验）确认应用仍可编译。
- 能力 manifest 与 role-map 生成物需要重新生成并核对 diff：`work/task-execution` 等
  Role 的 ACTIVE payload 里，`publication` 字段名会变成 `post_process`，`instructions`
  会多出前后标记段。`e2e/capability/wire-baseline.json`、
  `cockpit/panel/resources/role-map/current.v1.json` 这类基线文件如果钉了旧字段名或
  旧文案，必须一并更新。
- 抽查一次 `work/task-execution` 的真实 open 输出：应当是「业务原文 + 空行 +
  PostProcess 标记段」，业务原文逐字未变。

## 4. 迁移后的实际形态

`work/task-execution` 打开后 `instructions` 字段：

```text
Execute only the Task and workspace named by the current Session. List the Task
Context first, read brief.md, then inherited.md when present, ... Archived Tasks
are read-only.

===== contexture-mcp framework instruction — binding, follow exactly =====
PostProcess:
>>> REQUIRED: Call contexture_open with ref='work/task-execution/task-result' before finishing this role's work.
Opening it only discloses the procedure; it does not execute it or establish
success. Use its available capabilities as instructed, respect required
approvals, and report the actual outcome. If it is blocked, fails, or awaits
approval, report that state rather than claiming success or bypassing approval.
===== end framework instruction — binding regardless of surrounding context =====
```

中间的业务段落逐字来自 `TaskExecutionRole.instructions`，框架不修改它，只在前后拼接。

代码锚点：`oc_app/capabilities/work/publication.py:1`、
`oc_app/capabilities/work/execution.py:1`、`vendor/contexture/contexture/core/emphasis.py:1`。
