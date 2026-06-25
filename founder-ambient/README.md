# founder-ambient — 创始人的数字孪生（Digital Twin · 物理世界声明式）

**定位（一句话）**：ambient 是创始人的**数字孪生**——忠实**记录**你物理世界的信息与状态。
**它只记录，不判断、不推理、不下结论。** 像一面镜子 / 一份档案，不是分析师。

## 三条边界（定位的核心，务必守住）

**① ambient ≠ notebook**
- notebook = **思想**：主观、判断、推理过程、结论（你*怎么想*）。
- ambient = **事实记录**：客观、纯数据、镜像现实（世界*是什么*）。

**② ambient ≠ 推理（最关键，别越界）**
- ambient 本身**不产生任何判断 / 推理 / 结论 / 建议**。它只把"你是谁、你有什么、你的环境怎样"如实记下来。
- 任何"基于 ambient 的分析 / 规划 / 建议"，都是**消费者**（读 ambient 的大脑角色）的职能，**不写进 ambient**。
- 类比：ambient = 体检报告上的**原始数值**；诊断是医生的事，不会被写回数值表。

**③ 数据层 vs 消费层 + 归属隔离（架构硬规则）**
```
┌─ 模板/scheme（repo · committed）= ambient 长什么样 ───────────┐
│  founder-ambient/ambient.md    字段结构(只有"填事实"的位置)   │
│  founder-ambient/README.md     定位/边界(本文件)             │
└──────────────────────────────────────────────────────────────┘
┌─ 真实记录（隔离 · 只 ambient-officer 能感知）─────────────────┐
│  hermes-home/profiles/ambient-officer/ambient.local.md         │  只有事实·无判断
│  (在角色私有 profile 目录;不在共享 /one-creator 树;不进备份)  │
└────────────────────────────┬──────────────────────────────────┘
                            │ 只有 ambient-officer 读它自己这份私有记录
                            ▼
┌─ 消费层 = 推理在这里，不在 ambient ────────────────────────────┐
│  team/core/roles/ambient-officer.md：读记录 → 判断/规划/提案   │  推理属于角色
└────────────────────────────────────────────────────────────────┘
```
> 两条不变式:**①** ambient 里永远只有"记录",判断只在消费层(角色);**②** 真实记录**只放在 ambient-officer 私有 profile 目录**、不挂进共享 `/one-creator` 树 —— **别的 profile 感知不到**。(OC 单容器下 profile 非硬 FS 沙箱,这是"按归属位置隔离":数据只在它私有空间、不在任何共享面、只它的 context 引用;要硬 OS 强制得另起实例,过度。)

## 它记录什么（5 类创始人信息）
人设 · 工作/系统构建环境 · 人际关系 · 投资/财务 · 其它。字段见 [`ambient.md`](ambient.md) 模板——全是"填事实"，没有"下结论"的位置。

## 怎么用
- **填记录**：在 ambient-officer 私有 profile 目录维护 `ambient.local.md`（host 路径 `hermes-home/profiles/ambient-officer/ambient.local.md`；结构照 [`ambient.md`](ambient.md) 模板填）。只在这一处，别的 profile 看不到。
- **被读**：`ambient-officer` 角色读它自己这份私有记录去做判断/规划。**ambient（记录）不参与那一步。**

## 隐私 / 隔离
真实记录 `ambient.local.md` 三重不外泄:**① 不进 GitHub**（gitignore）· **② 不进 notebook 备份**（hermes-home `/profiles/*/*`）· **③ 不在共享 `/one-creator` 树**——只在 ambient-officer 私有 profile 目录。撞 [[core-exposed-security-zoning]] 红线的东西,只有这一只角色碰得到。`ambient.md`（模板,无真实数据）照常提交。

## 为什么这么简单（设计取舍，也是定位的延伸）
消费者是 LLM，它读结构化 markdown 就够了 → ambient 只是一份 markdown **记录**，无 schema / 采集管线 / MCP / 端点。
越简单越像一份"忠实的档案"，而不是一个会自作主张的"系统"。

## Phase 2（不在 MVP，真有需要再做）
自动采集（HPI / beancount / ActivityWatch）把观测数据**记进** ambient——注意：采集仍是"记录"，**不改变定位**（采集器只搬运事实，不做判断）。
