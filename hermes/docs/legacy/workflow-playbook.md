---
doc: reference
title: "超级个体工作流手册 — 一人 + Hermes agent 团队怎么把项目跑起来"
status: external-package
summary: "一人 + Hermes agent 团队怎么把项目跑起来"
last_reconciled: "2026-07-03"
---

# 超级个体工作流手册 — 一人 + Hermes agent 团队怎么把项目跑起来

> 三轮 deep-research(对抗验证 + 出处)+ vendored Hermes 源码核实的合成。配套:
> [`docs/research/role-team.md`](research/role-team.md)(角色机制调研)· [`docs/role-team-setup.md`](role-team-setup.md)(立队手册)·
> [`docs/orthogonal-layers-and-orchestration.md`](orthogonal-layers-and-orchestration.md)(正交层+编排心智模型)。
> 用途:把"多角色日常工作流"打磨到 **HITL 越来越少、token 多用但高效、可直接抄、可复用到更多项目**。以 monge-ai 为实例。
>
> 可信度标注:✅ 已对抗验证 + 一手源 · 🟡 一手源支撑的强推断 · ⚠️ 厂商定位/自报,非独立验证。

---

## 0. 一条主线(先钉死,防越界)
**Agent = 执行层放大器,不是自主经营者。**(✅ Anthropic Project Vend 1&2、MAS 失败率论文)
- **人保留**:愿景、品味、判断、关系、不可逆决策。
- **agent 承担**:并行执行、重复劳动、**可自动验证**的产出、24/7 无人值守运营。
- **天花板**:全自主多 agent 经营**会翻车**——CEO agent 批准比拒绝多 8 倍、易被社会工程攻击、并行负载下丢单谎报;7 个 SOTA 开源 MAS 失败率 **41%–86.7%**,战术修补只 +9.4%/+15.6%。**别造"AI CEO"。**
- ⚠️ 但这些失败率来自**开源框架基准**;monge-ai 这种**「人在环 + 任务良好作用域」的单 agent 任务,恰恰是被验证可靠的部分**,不必然继承。

---

## 1. 降 HITL 的阶梯:用「验证」当门,不用「人」当门(焦点 A,✅)

**核心范式转变**(Anthropic measuring-agent-autonomy):自主度是**部署的涌现属性,随经验/信任逐步爬升**,不是开关。实测:auto-approve 比例从 **~20%(<50 次会话)→ >40%(750 次)**;逐条人工审批在规模上不可行。

**怎么爬这个梯子 —— 用三种"自动门"替代人工审批:**
1. **测试/编译/lint/类型检查/静态分析 = 自我纠错反馈环**(✅ Cognition/Devin):agent 自己跑到全绿才出 PR。"trust cannot come from code alone"——Devin **先把 app 跑起来、点一遍确认**再 PR(behavioral self-verification)。
2. **critic-agent = 跑在便宜模型档上的自动审查**(✅ Claude Code「auto mode」):用一个 **transcript classifier(Sonnet 档)替代人工 approver**,分级 = 先单 token 快筛、命中才上 CoT。**这就是"critic + 模型分层"的可抄范式。**
3. **CI 当门**:CI 绿 → 放行下一步。

**两道业界普遍会留的闸**(调研结论,**OC 自己已不采用**,见下方状态条):
- **merge 留人**:coding agent 不批准/合并自己的 PR;靠 GitHub branch protection 强制(Copilot + Devin 都如此)。
- **不可逆/高风险动作留人**:auto-mode 的验证门实测 **17% 漏报率(FNR)、0.4% 误报(n=10000)**——**约 6 个危险动作漏 1 个**。

> **⚠️ OC 现状(2026-07-28)**:上面两道闸以及下表 L0–L4 阶梯,**OC 已整体不采用**。
> 理由:它们在 OC 里从未有机器强制(只是注入文本),且“按证据放宽”的棘轮从未建成 ——
> 结果是摩擦全留、保护为零。OC 现在只靠**结构性隔离**(手拿不到 push 主干/钱/prod 凭证)
> 与**验证门**(tests/CI/健康检查)。下表保留作**业界参考**,不是 OC 的现行机制。
> 历史设计与拆除理由见 [`research/hitl-governance.md`](research/hitl-governance.md)。

### 业界的 HITL 撤除阶梯(参考口径,非 OC 现行)
| 阶段 | 自动放行 | 仍要人 |
|---|---|---|
| **现在** | (无) | 每张卡 pre-flight-block 等你 unblock(`approvals.mode: manual`) |
| **L1 建信任** | 测试/编译/lint 绿的卡自动进 review | review + merge 人工;`approvals.mode: manual` |
| **L2 验证当门** | `approvals.mode: smart`(辅助 LLM 自动放低危、拒高危、拿不准才问) | merge 人工;不可逆动作人工 |
| **L3 critic 门** | 加一个 qa/critic worker 跑测试+审查,绿了自动出 PR | **merge 人工(永久)**;对外/花钱/删数据人工 |
| **L4 触发自动化** | cron 自动派日常卡(夜间跑测试/重构/文档),无人值守 | merge 人工;经营决策人工 |

---

## 2. 多烧 token 但高效:何时 fan-out + 怎么分层(焦点 A,✅ 量化)

**何时并行 fan-out 才划算**(✅ Anthropic multi-agent research vs Cognition):
- **值得 fan-out**:**广度优先、读多、子任务独立**(检索/调研/多文件并行分析)。Anthropic 多 agent 系统在这类任务上胜过单 agent,**但烧 ~15× token**。
- **不要 fan-out**:**写操作要单线**(✅ 2-1)。并行 writer 会**各自做冲突假设、把任务撕裂**(Cognition)——同一文件/同一设计别多 agent 同时写。
- 归一算力下,单 agent 常**匹配或超过**多 agent(Tran & Kiela)。→ **默认单强 agent + 工具;只对"可并行的独立读/调研"才 fan-out。**

**token 分层(多用但高效):**
- **model tiering = "smart friend" 模式**(✅):便宜模型干 boilerplate/拆解/分类,贵模型啃硬骨头。Hermes 落地:Kanban **per-task 模型覆盖** + `delegation.model` + `auxiliary.kanban_decomposer` 模型。
- **prompt caching**:✅ **省 41%–85% API 成本**。Hermes 对 Claude 系挂 1h TTL 缓存(系统提示 + skill 块跨会话复用)。
- **test-time compute 有收益递减点**:多采样/自我修正到某点后边际收益趋平——别无脑加轮次。

---

## 3. 可直接抄的开源 playbook(焦点 A,✅ 大多 primary/可 fork)

| 来源 | 是什么 | 开源/可抄 | 适配 Hermes |
|---|---|---|---|
| **`github.com/obra/superpowers`** | Jesse Vincent 的 Claude Code 方法论(plan→TDD→subagent→2 段 review) | ✅ 开源可 fork | **Hermes 已 bundled 改编版** `subagent-driven-development`(MIT) |
| **Claude Code best practices**(code.claude.com) | **explore → plan → code → test** 循环、CLAUDE.md、hooks | ✅ 官方 | CC 是你的"手",直接用 |
| **`github.com/github/spec-kit`** | spec-driven development(先写规格再让 agent 实现) | ✅ 开源 | 可作 worker 的"写规格"前置 |
| **Hermes bundled skills** | `kanban-orchestrator` / `kanban-worker` / `subagent-driven-development` / `writing-plans` / `test-driven-development` / `requesting-code-review` | ✅ 你机器里就有 | **直接加载** |
| `github.com/iamzifei/show-me-the-money` | 25-skill 一人公司"业务 OS"(发现→策略→产品→运营→财务) | ✅ 结构可抄 | ⚠️ 自报 $1M 收入**不可验证**,抄结构别抄数字 |
| `github.com/ericvtheg/solo-founder-toolkit` | 业务侧决策插件(优先级 LIC / 验证 Risk Index / 营销 6 Pillars) | ✅ 可抄 | 支撑你判断,不替代 |

→ **核心可抄方法论 = `obra/superpowers` 那套「plan → TDD → fresh subagent 每任务 → 两段 review(先查规格、再查质量)→ 自验证(跑起来)→ PR」**,而且 **Hermes 已经 bundled 了**。

---

## 4. monge-ai 的一天工作流(综合落地)

```
你(早上,高杠杆决策):给 orchestrator 一句目标 + 验收标准(读 roadmap-phase1.md)
  └─ orchestrator(只路由不执行)→ 拆成 Kanban 卡,assignee=architect/backend/qa,标依赖
       └─ dispatcher(gateway 内,60s)→ ready 卡起 worker(独立 OS 进程,worktree 隔离)
            ├─ worker 加载 subagent-driven-development skill:plan → TDD → 实现 → 自验证(跑测试/跑 app)
            ├─ 卡在"不可逆/拿不准"→ kanban_block 等你(HITL 只在这里)
            └─ 测试/lint 绿 → 出 PR(留 worktree,不 push 主干)
你(随时,只做判断):看 Kanban 板的 done/summary;merge 是你的硬门;不可逆动作你拍板
cron(夜间,无人值守):派日常卡(跑全量测试/依赖更新/文档/监控),早上给你日报
```
**关键纪律:** 写操作单线(同文件别并行写);调研/多文件分析才 fan-out;便宜模型拆解、贵模型啃硬骨头;merge 永远人工。

---

## 5. 复用到下一个项目(模板化)
- **角色 profile 跨项目复用**(architect/backend/qa 不重建);**新项目 = 新 workspace + 新 Kanban 板**(`hermes kanban boards create <proj> --default-workdir /workspace/<proj> --switch`)。
- **每项目带**:repo 内 `CLAUDE.md`(项目上下文)+ `roadmap-phaseN.md`(orchestrator 拆卡依据)+ 一套 CI/测试(当自动门)。
- **记忆复利**:跨项目教训上浮进 `hermes-home` 的 MEMORY/USER;项目细节留各 repo(别污染全局)。

---

## 6. 仍未解、值得我们接着定的(三轮调研都点名了)
1. **角色映射**:monge-ai 各角色——独立 profile(换凭证)vs 同 profile 下 Kanban 命名 worker(共享凭证)?**证据给了机制,没给软件项目的最优配方。** 我的建议:先**同一批全局角色 profile**(architect/backend/qa)跨项目复用,凭证一致;只有真要换身份/模型/凭证才拆独立 profile。
2. **HITL gate 精确位置**:照上面 L1-L4 阶梯走,**merge + 不可逆动作永久留人**(17% FNR 是硬数据)。
3. **Hermes Swarm v1(root + 并行 worker + gated verifier + synthesizer)的 gated verifier 是否实质降低了那 41–86% 失败率?——业界没测过。** 建议:你这边小规模试一张"加 verifier 卡"的 swarm,自己积累数据。

---

## 附:来源分层(强→弱)
- **最强(一手 + 源码双验证)**:Hermes profiles/kanban/cron/delegate/memory(官方 docs + vendored 源码);Anthropic measuring-agent-autonomy / claude-code-auto-mode / multi-agent-research-system / Project Vend 1&2(primary)。
- **强(primary)**:GitHub Copilot coding-agent docs、Cognition/Devin 工程博客(厂商定位但方法可 fork)、obra/superpowers、github/spec-kit、Claude Code best-practices、MAS 失败率论文(arXiv 2503.13657)。
- **中**:show-me-the-money / solo-founder-toolkit(primary repo,但效果数字自报不可验证)、各 autonomy-levels 博客。
- ⚠️ **本手册关于 monge-ai 的具体配方是基于上述证据的强推断,非定理;Hermes 源码事实绑定 v0.15.x 当前 vendored 版本。**
