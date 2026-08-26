# founder-ambient — 创始人的数字孪生（Digital Twin · 物理世界声明式）

> 🧭 架构/现状见 [`docs/design/70-operations/operations.md`](../docs/design/70-operations/operations.md)。**本文只讲怎么填、怎么用。**
<!-- design-ref: operations -->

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

**③ 数据层 vs 消费层（架构硬分离）**
```
┌─ 数据层 = ambient（数字孪生 · 纯记录 · 不推理 · 跟项目一起维护在 repo）──┐
│  founder-ambient/ambient.md        模板/字段结构(committed)            │  只有事实
│  founder-ambient/ambient.local.md  你的真实记录(已 track,跟项目走)     │  无判断
└────────────────────────────┬────────────────────────────────────────────┘
                            │ 它就是一份档案;ambient-officer 读它
                            ▼
┌─ 消费层 = 推理在这里，不在 ambient ────────────────────────────┐
│  team/core/roles/ambient-officer.md：读记录 → 判断/规划/提案   │  推理属于角色
└────────────────────────────────────────────────────────────────┘
```
> 关键不变式：**founder-ambient/ 里永远只有"记录"，没有一行"判断/结论"**；推理只允许在消费层（角色）。

## 它记录什么（5 类创始人信息）
人设 · 工作/系统构建环境 · 人际关系 · 投资/财务 · 其它。字段见 [`ambient.md`](ambient.md) 模板——全是"填事实"，没有"下结论"的位置。

## 孪生：system（OC 系统的数字孪生）
同一套声明式机制，多一个**孪生主体**：[`system.md`](system.md) / [`system.local.md`](system.local.md) 记录 **OC 系统的物理世界**（机器 / 角色 / 安全区 / 服务落点），无 IP。
- **主体不同**：ambient = 创始人；system = OC 系统（基础设施）。
- **消费者不同**：ambient → `ambient-officer`（读人）；system → `oc-revolution`（读架构，出演进/提效提案）。
- **同样只记录不推理**；IP/ACL 等运维细节归 [`../docs/core-zone-firewall-baseline.local.md`](../docs/core-zone-firewall-baseline.local.md)（gitignored），两层用指针互链、不重复。

→ 它是 `oc-revolution`（自我进化架构师）做架构级推理时的事实底座 —— 与软件架构（`docs/design/`）合起来构成它的全架构视野。**与 `/brain` 命令无关**：`/brain` 是 per-hand 的手↔脑视角解释器（只读、不推理），不消费这份事实，两者别绑。

## 怎么用
- **填记录**：直接编辑 `founder-ambient/ambient.local.md`（跟项目一起维护、版本化；结构照 [`ambient.md`](ambient.md) 模板）。
- **被读**：`ambient-officer` 角色读这份记录去做判断/规划。**ambient（记录）不参与那一步。**

## 隐私（创始人决定:跟项目一起维护）
`ambient.local.md` 现**已 track 进 repo**（创始人 2026-06-25 决定跟项目一块维护/版本管理）。
⚠️ 它含人设/人脉/财务——**仅在 OC repo 私有的前提下提交**;若 repo 改为公开,务必先把它移出（撞 [[core-exposed-security-zoning]] 红线）。

## 为什么这么简单（设计取舍，也是定位的延伸）
消费者是 LLM，它读结构化 markdown 就够了 → ambient 只是一份 markdown **记录**，无 schema / 采集管线 / MCP / 端点。
越简单越像一份"忠实的档案"，而不是一个会自作主张的"系统"。

## Phase 2（不在 MVP，真有需要再做）
自动采集（HPI / beancount / ActivityWatch）把观测数据**记进** ambient——注意：采集仍是"记录"，**不改变定位**（采集器只搬运事实，不做判断）。
