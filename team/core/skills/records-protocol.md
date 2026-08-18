---
name: records-protocol
description: OC 文档协议的读面纪律(tier:0):按 Backlog Card brief 中的 WorkItem/work refs 读取 Storage Work Unit 共享 Context,区分执行状态与长期正文,遵守单写者与积分边。
version: 1.0.0
license: MIT
metadata:
  hermes:
    tags: [system, records, protocol, tier-0]
---

# records-protocol(文档协议读面纪律)

OC 的持久文档是共享 Context，不是 Card 运行状态。**WorkItem 是业务/Context 边界，Storage Work Unit 内的 Backlog Card/DAG 是执行内容 authority，principal `oc.db` 持 lease/run-event；长期正文也住同一 Work Unit**。Card body 是从 WorkItem + Context refs 编译出的任务切片，不反向成为文档主键。

## 1. 两面一协议(先分清在读哪面)

| 面 | 回答 | 住哪 | 生命周期 |
|---|---|---|---|
| **知识面**(存量) | 系统的状态:题(product)/解(design)/为什么(adr)/探索(research)/怎么操作(runbook)/心智模型(reference) | `docs/{product,design,adr,research}/` + 顶层 | 0057:status + canon,design 永远最新 |
| **工作面**(流量) | 一次业务改变的共享 Context:要做什么(spec)/怎么做(plan)/整体接受(acceptance)/正式产出与报告 | `work://<project>/<unit>/`（Storage `work.unit`） | Project × WorkItem;active→accepted/canceled 后整体归档 |

判据:**任务结束后这份文档还成立吗?** 成立=知识面;使命随任务完结=工作面。
推理"系统现在怎样"**只从 design + 代码**;adr/research 是档案,不当 live 约束(去锚定,ADR 0023/0027)。

## 2. 领 Card 开工的固定动作

1. 读 Card body 中的 `WorkItem ref`、当前 Task 目标、Role、成功判据、硬约束、context refs、期望输出与验证标准；缺任一关键项就 blocked，不猜。
2. Card brief 应自足；只有它明确给出 `work://<project>/<unit>/...` 时才读取相关 `context/spec.md`、`context/plan.md` 或上游角色产出，不把整个项目文档灌进上下文。
3. Card 内容/结果写 Backlog，lease/run-event 写 principal `oc.db`；只有需跨 Card/时间/人审复用的正文，才按 owner 写 Work Unit 的 `outputs/<role>/` 或 `reports/<role>/`，并回传 `work://` refs。
4. WorkItem 创建路径会创建 `context.sources` 中唯一 required `work-unit` ref；若显式修复，使用 `project/workitem/workitem-ops/create_context.py` 并指向已激活 Storage，不得按 Card 号另开目录。

## 3. frontmatter 速查(读到就懂)

- 工作面:`doc/title/status/owner/workitem_ref(+spec: prd_ref;done: harvest)`；地址由 Work Unit 决定，不接受 repo 目录或 Card 号充当身份；
- 知识面 design:`status(draft|current)/canon(本域真相源)/canon_ref(附属)/adrs(provenance)/last_reconciled`;
- 查户口:知识面看 `docs/design/README.md` 生成索引(=canon 注册表)；单期档从 WorkItem `context.sources` 的 required `work-unit` ref 寻址，文种闭集看 `project/workitem/api.py::document_kinds()`。

## 4. 单写者纪律(硬)

每份文档一个 `owner` 角色。**你不是 owner 就不改正文**——意见走 Card 评论或自己 own 的 Work Unit `reports/<role>/report-*.md`。绕开这条 = 制造异步共改冲突。

## 5. 积分边(工作面退役,谁收尾谁负责)

done → integrated 前,残余必须收割:**决策→ADR(write-adr-from-decision)· 现状变化→design 章节(write-design-doc)· 教训→/learn · 活 TODO→docs/TODO.md**,收割清单记 frontmatter `harvest:`。integrated 后同 PR 归档 `docs/research/` 或删(历史在 git)。**工作面文档永不直接死。**

## 6. 自检命令(写完/改完就地跑,别等 CI)

```bash
python3 project/documents/ops/validate-adr.py         # 产品仓长期文档标准
python3 project/workitem/workitem-ops/selftest_workitem_docs.py # Work Unit 文档形状与生命周期
```
