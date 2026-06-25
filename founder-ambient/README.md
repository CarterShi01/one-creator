# founder-ambient — 我的物理世界，声明式（MVP）

**一句话**：一个你手写的 markdown 文件（[`ambient.md`](ambient.md)）记下你的物理世界——
人设 / 工作环境 / 人际 / 系统构建环境 / 投资——大脑的 `ambient-officer` 角色读它，帮你规划应对。
*Everything is code* 最朴素的样子。

## 就两样东西

```
founder-ambient/
├── ambient.md          # 模板:你的物理世界(5 段)。复制成 ambient.local.md 填真实内容
└── README.md           # 本文件
team/core/roles/ambient-officer.md   # 读 ambient 的大脑角色(已入 roster)
```

- **填**：`cp ambient.md ambient.local.md`，编辑 `ambient.local.md`。
- **用**：让大脑切到 `ambient-officer`，问它"按我现在的 ambient，帮我规划/判断 X"——它读文件给你带依据的建议。

## 边界与隐私

- **ambient ≠ notebook**：ambient 记"世界是什么"（事实/状态，思考的*输入*）；notebook 记"我怎么想"（思想/观点，思考的*产出*）。
- **隐私**：`ambient.md` 是模板（提交、可上 GitHub）；`ambient.local.md` 是真实数据（**gitignore，本地**，绝不进 git 历史，撞 [[core-exposed-security-zoning]] 红线）。数据长大了再按 notebook 先例毕业成独立私有 repo。

## 为什么这么简单（设计取舍）

消费者是**大脑（LLM）**，它读的接口就是**结构化 markdown**——不需要 schema 校验、数据管线、采集器。
所以 MVP 只有"声明的文件 + 读它的角色"，今天就能 run。

## Phase 2（不在 MVP，真有需要再做）

自动采集 + 态势感知：用现成开源件把"观测数据"自动喂进 ambient——
**HPI**（通用人生数据）· **beancount**（投资）· **dogsheep/github-to-sqlite**（系统环境）· **ActivityWatch**（活动），
经 Hermes cron 周期归约 + 阈值提醒。glue-only：那时也是复用现成件，不自研。
> v1 曾把 Phase 2 整套先写了（schemas/管线/采集/MCP），评估后判定**对 MVP 过重**，已回收（仍在 git 历史里）。
