---
name: records-protocol
description: OC 文档协议的读面纪律(tier:0):按 Hermes Card brief 中的 WorkItem/context refs 读取 Project × WorkItem 共享 Context,区分执行状态与 git 正文,遵守单写者与积分边。
version: 1.0.0
license: MIT
metadata:
  hermes:
    tags: [system, records, protocol, tier-0]
---

# records-protocol(文档协议读面纪律)

OC 的持久文档是共享 Context，不是 Task 运行状态。**WorkItem 是业务/Context 边界，Hermes Card 是 Task/DAG/Run authority，git 文档是跨 Task/时间/人审仍需成立的正文**。Card body 是从 WorkItem + Context refs 编译出的任务切片，不反向成为文档主键。

## 1. 两面一协议(先分清在读哪面)

| 面 | 回答 | 住哪 | 生命周期 |
|---|---|---|---|
| **知识面**(存量) | 系统的状态:题(product)/解(design)/为什么(adr)/探索(research)/怎么操作(runbook)/心智模型(reference) | `docs/{product,design,adr,research}/` + 顶层 | 0057:status + canon,design 永远最新 |
| **工作面**(流量) | 一次业务改变的共享 Context:要做什么(spec)/怎么做(plan)/整体接受(acceptance)/正式产出与报告 | `docs/work/<workitem-id>-<slug>/` | Project × WorkItem;draft→approved→in-progress→done→integrated |

判据:**任务结束后这份文档还成立吗?** 成立=知识面;使命随任务完结=工作面。
推理"系统现在怎样"**只从 design + 代码**;adr/research 是档案,不当 live 约束(去锚定,ADR 0023/0027)。

## 2. 领 Card 开工的固定动作

1. 读 Card body 中的 `WorkItem ref`、当前 Task 目标、Role、成功判据、硬约束、context refs、期望输出与验证标准；缺任一关键项就 blocked，不猜。
2. Card brief 应自足；只有它明确给出 `repo://.../docs/work/<workitem>/...` 时才读取相关 `context/spec.md`、`context/plan.md` 或上游角色产出，不把整个项目文档灌进上下文。
3. 执行进度、重试、完成摘要写 Hermes Run/Card；只有需跨 Task/时间/人审复用的正文，才按 owner 写 `outputs/<role>/` 或 `reports/<role>/`，并回传 refs。
4. WorkItem 的 `context.root_ref` 尚未物化且本 Task 负责共享 Context → 跑 `create-workitem-context.py`;不得按 Card 号另开一套目录。

## 3. frontmatter 速查(读到就懂)

- 工作面:`doc/title/status/owner/workitem_ref(+spec: prd_ref;done: harvest)`;旧 `card` 仅一版只读兼容;`status: done`=活完待积分,`integrated`=不该还在 work/ 里;
- 知识面 design:`status(draft|current)/canon(本域真相源)/canon_ref(附属)/adrs(provenance)/last_reconciled`;
- 查户口:知识面看 `docs/design/README.md` 生成索引(=canon 注册表);单期档看 `docs/work/README.md`(gen-work-index 生成)+ `context/api.py::doc_ids()`(文种在册与否的唯一判据)。

## 4. 单写者纪律(硬)

每份文档一个 `owner` 角色。**你不是 owner 就不改正文**——意见走 Card 评论或自己 own 的 `reports/<role>/report-*.md`。绕开这条 = 制造异步共改冲突。

## 5. 积分边(工作面退役,谁收尾谁负责)

done → integrated 前,残余必须收割:**决策→ADR(write-adr-from-decision)· 现状变化→design 章节(write-design-doc)· 教训→/learn · 活 TODO→docs/TODO.md**,收割清单记 frontmatter `harvest:`。integrated 后同 PR 归档 `docs/research/` 或删(历史在 git)。**工作面文档永不直接死。**

## 6. 自检命令(写完/改完就地跑,别等 CI)

```bash
python3 docs/adr/scripts/validate-adr.py docs/adr     # 全记录类校验(repo 相对路径,零网络)
python3 docs/adr/scripts/gen-work-index.py docs/work  # 动了工作面 → 刷索引(CI 守 diff)
```
