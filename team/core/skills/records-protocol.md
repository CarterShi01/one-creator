---
name: records-protocol
description: OC 文档协议的读面纪律(tier:0,所有手所有项目):两面一协议心智模型、领卡跟 artifact 指针、frontmatter 语法、单写者、积分边。凡在项目里读写 docs/ 下任何文档、或领卡开工前,先照本 skill 行事。
version: 1.0.0
license: MIT
metadata:
  hermes:
    tags: [system, records, protocol, tier-0]
---

# records-protocol(文档协议读面纪律)

OC 的文档 = 上下文本身(ADR 0061)。**卡是指针 + 状态(控制面),文档是载荷(数据面)**;session 会死,状态活在 git 里的文档上。本 skill 是所有手的公共地板:怎么**读**、怎么**跟指针**、什么**不许做**。(怎么**写**各文种 → 各 write-* skill,owner 角色持有。)

## 1. 两面一协议(先分清在读哪面)

| 面 | 回答 | 住哪 | 生命周期 |
|---|---|---|---|
| **知识面**(存量) | 系统的状态:题(product)/解(design)/为什么(adr)/探索(research)/怎么操作(runbook)/心智模型(reference) | `docs/{product,design,adr,research}/` + 顶层 | 0057:status + canon,design 永远最新 |
| **工作面**(流量) | 一次改变的状态:要做什么(spec)/怎么做(plan)/做到哪(tasks)/验得如何(report) | `docs/work/<卡号>-<slug>/` | 0061:draft→approved→in-progress→done→integrated,退役必经积分边 |

判据:**任务结束后这份文档还成立吗?** 成立=知识面;使命随任务完结=工作面。
推理"系统现在怎样"**只从 design + 代码**;adr/research 是档案,不当 live 约束(去锚定,ADR 0023/0027)。

## 2. 领卡开工的固定动作(工作面指针跟随)

1. 看卡上的 artifact 指针 / 按卡号找 `docs/work/<卡号>-*/`;
2. **必读 `tasks.md` 里自己那个故事的「内嵌上下文」段**(它自足:要动的文件/约束/AC 映射/`[Source:]` 锚点;不必回读全套上游文档——这是设计,不是偷懒);疑问再溯 spec/plan;
3. 干完回填该故事的「完成记录」(完成说明/文件清单/坑)——这是你唯一该写的别人 own 的文档段落;
4. 单元不存在且卡明显要多 session/多角色接力 → 提醒发卡人先建单元(write-spec),别裸干。

## 3. frontmatter 速查(读到就懂)

- 工作面:`doc/title/status/owner/card(+spec: prd_ref;done: harvest)`;`status: done`=活完待积分,`integrated`=不该还在 work/ 里(见到即报);
- 知识面 design:`status(draft|current)/canon(本域真相源)/canon_ref(附属)/adrs(provenance)/last_reconciled`;
- 查户口:知识面看 `docs/design/README.md` 生成索引(=canon 注册表);工作面看 `docs/work/README.md`(gen-work-index 生成)+ 文种注册表 genres.yaml。

## 4. 单写者纪律(硬)

每份文档一个 `owner` 角色。**你不是 owner 就不改正文**——意见走:卡评论 / 自己 own 的 `report-*.md` / tasks 的「完成记录」段。绕开这条 = 制造异步共改冲突(业界未解题,OC 靠 ownership 绕开)。

## 5. 积分边(工作面退役,谁收尾谁负责)

done → integrated 前,残余必须收割:**决策→ADR(write-adr-from-decision)· 现状变化→design 章节(write-design-doc)· 教训→/learn · 活 TODO→docs/TODO.md**,收割清单记 frontmatter `harvest:`。integrated 后同 PR 归档 `docs/research/` 或删(历史在 git)。**工作面文档永不直接死。**

## 6. 自检命令(写完/改完就地跑,别等 CI)

```bash
python3 docs/adr/scripts/validate-adr.py docs/adr     # 全记录类校验(repo 相对路径,零网络)
python3 docs/adr/scripts/gen-work-index.py docs/work  # 动了工作面 → 刷索引(CI 守 diff)
```
