> ⚠️ **历史调研档(去锚定,无权威)。** 一次性调研/落地记录/被取代的旧设计;系统现状以 docs/design/ 为准。
>
> **2026-07-28 整体退役:7 类永久硬门 + 分级 HITL 这套门机制已从系统里全部拆除**(注入文本、hook、
> 角色 SOUL 条款、`gate` 事件通道一并删除)。拆除理由:执行层早在 2026-06-15 就被删空
> (见 [`../design/control-plane.md`](../design/control-plane.md)「已移除」节),只剩注入文本靠自觉 ——
> **摩擦全留、保护为零**;而 §2 设计的"棘轮"(按证据单调放宽)从未建成,系统因此永久冻在最保守档。
>
> **本文保留的价值只在心智模型与数据**:§0 的"0.8% 动作不可逆"、§2 的棘轮三原则、
> §4 的 L0–L4 阶梯、以及"不可逆动作验证门 17% 漏报"这条硬数据 —— 未来若重新设计门,从这些出发,
> **但别照抄 §3 那份按动作名分类的七条清单**(实测四起真实事故没有一起落在那七条里)。

# 分级 HITL 治理 —— 一人公司全角色的自治涌现蓝图(已退役)

> 把"自动化流程提效"里的**判断②(分级 HITL 自动审批)**从碎片拼成一个**跨全部 23 角色的统一治理模型**:
> 自治不是开关,是「**角色自治类 × 动作风险档**」的矩阵;涌现不是一次性放开,是「**从保守起、按证据单调拓宽**」的棘轮。
>
> 配套:[`workflow-playbook.md`](workflow-playbook.md)(§1 HITL 阶梯,焦点 A)· [`hermes-team-playbook.md`](hermes-team-playbook.md)(per-role preset + greenlight)·
> [`role-team.md`](role-team.md)(角色自治映射调研)· [`team-references.md`](team-references.md)(开源花名册/框架参考)· `team/core/roster.yaml`(autonomy 标签真相源)。
>
> 可信度:✅ 一手源 + 对抗验证 · 🟡 一手源支撑的强推断 · ⚠️ 设计/厂商定位,非独立验证。

> ---
> **⚙️ 落地状态(ADR 0016 终态,2026-06)——本蓝图经【原生 CC permission + Hermes approvals】落地,不建自研引擎:**
> - **机制 = CC 原生 permission**(`install-team.sh` projector 按策略写进各手 `settings.json`),不自研 governance_check(已退役)。原 `greenlightRequiredFor` 概念 = CC 的 `deny` 列表。
> - **⚠️ 当前策略 = 全放宽 `defaultMode: bypassPermissions`(创始人 2026-06 决定,零摩擦)**:此策略下 **7 门的 CC 硬强制 OFF**,安全改靠 ① **结构性**(手的容器无 push主干/花钱/prod 凭证 → 不可逆操作够不到)② **SOUL 7 门软指令**(`gen-profiles.py`)③ 撞门 `kanban_block` + `report(kind='gate')`。收紧回去 = 把 projector 的 `PERM` 改成 `{defaultMode:acceptEdits, deny:[…7门…]}` 重跑。
> - **分层 HITL(L0–L4)** = CC `permissions.defaultMode`(全放宽态下统一 bypass;若收紧则 `autonomous`→`acceptEdits`、`hitl-assistant`→`default`)。**"棘轮"= 改策略 + 重跑 projector**。
> - **大脑侧** = Hermes 原生 `approvals.mode`(HARDLINE/DANGEROUS pattern + smart 评估 + approve_permanent 棘轮)。OC 里执行已外包给手,此 knob 基本 moot(保持 manual)。
> - **残渣**:花钱 / 对外发送 / 法务-民族语言 = 语义门,命令 pattern 抓不全 → 留 SOUL 指令 + `report(kind='gate')` + `kanban_block` 兜(原生 smart 也只能 escalate)。
> - 下文 §6 的 `greenlightRequiredFor` / `mode: smart` 等是**当时的设计语汇**,实际落点见上;心智模型仍有效。

---

## 0. 一条主线(先钉死)
**自治是 model + user + product 共同建构的「涌现属性」,要靠证明可信逐步挣来,不是配置开关。**(✅ Anthropic *measuring-agent-autonomy*;✅ CSA *Agentic Trust Framework*:"autonomy must be earned through demonstrated trustworthiness")
- **逐条人工审批 = 无谓摩擦**:Anthropic 公网 API 实测**只有 0.8% 动作不可逆**;要求每步点头有摩擦无安全收益。
- **该死守的是那一小撮硬门**(见 §3),其余靠"验证当门"逐步自动化。
- **守住 glue-only**:Hermes 原生 `approvals.mode: smart` + profile + kanban 已是策略底盘;不引重型治理框架,只借其心智(§5)。

---

## 1. 全局模型:自治 = 「角色自治类 × 动作风险档」矩阵

单一"autonomy 开关"是错的抽象。两个正交维度相交才是一个动作该不该自动:

### 维度 A — 角色自治类(行;`team/core/roster.yaml` 的 `autonomy` 字段,真相源)
| 类 | 判据 | 角色(当前 23 人中) |
|---|---|---|
| **autonomous**(可自跑) | 产出**可自动验证**(tests/CI/critic/编码回归/可核验检索) | architect · dev · frontend · qa · security · code-reviewer · data · mongolist · content-writer · market-researcher · seo · researcher · cto(路由型) |
| **hitl-assistant**(产草稿+人拍板) | 产出主观/对外/不可逆,**不能自动验证** | chief-of-staff · devops · pm · designer · growth · marketing-lead · social-media · sales · finance · support |
| **human-only**(不建 agent) | 方向/法务/财务合规 | founder-ceo · legal · accounting |

> 判据来自 ✅ role-team.md 调研:**能自动验证的角色才配 autonomous;主观/对外/不可逆的留 HITL**。

### 维度 B — 动作风险档(列;= 策略决策点 PDP 的判定,✅ 业界 PEP/PDP 模式)
| 档 | 例 | 默认裁决 |
|---|---|---|
| **低危/可逆** | 读、查、检索、起草、画图、写计划、跑测试、读日历/文档 | `ALLOW` |
| **中危** | 改文件、装依赖、改本地配置、建分支、起 draft PR | `REQUIRE_APPROVAL`(随信任降为验证门) |
| **高危/不可逆** | 见 §3 七类硬门 | `HUMAN`(永久人工,任何角色任何阶段) |

### 交点矩阵(行 × 列 → 裁决)
| | 低危/可逆 | 中危 | 高危/不可逆 |
|---|---|---|---|
| **autonomous 角色** | 自动放行 | **验证门**(tests/CI/critic 绿则自动放;否则 block) | **永久人工门** |
| **hitl-assistant 角色** | 起草自动 | 草稿 + 人工 | **永久人工门** |

---

## 2. 怎么确保「涌现」:Start conservative → widen on evidence(棘轮)

✅ Anthropic 实测:auto-approve 比例随经验从 **~20%(<50 会话)→ >40%(750 会话)**,是信任的**稳步累积**,不是开关。工程化它的三条原则(直接抄):

1. **从窄自治区起,按运营数据确认安全后再扩**(start narrow → widen)。
   → 落地:**全员从 L0(`approvals.mode: manual`)起**;每个 autonomous 角色的"自动放行包络"随它**验证轨迹**(连续 N 张卡 tests/CI/critic 绿、零回归、零越界)逐张拓宽其"中危自动放行"范围。hitl-assistant 角色的包络**不随时间扩到对外/不可逆**(那是身份决定,不是信任问题)。
2. **投资 agent 自我中断**(self-interruption):agent 拿不准就停下问(✅ 35% 的暂停是"在多个方案间选",是 epistemic humility)。
   → 落地:每个 SOUL 写死「**不可逆/拿不准/越出作用域 → escalate 到 CTO/founder,不自行决定**」(部分 SOUL 已有,需统一补全)。
3. **别要求逐条审批**:重点是"人能否有效监控+介入",不是强制每步点头。
   → 落地:守住 §3 七类硬门 + webui kanban 看板(done/summary/blocked 可视)= 人始终能监控+介入,其余放给验证门。

> **棘轮 = 包络随证据单调扩张。** Hermes 无原生 trust-ratchet(⚠️ 连 Claude Code 都还在 issue #47183 求);我们用「**周期复盘**(看每角色卡的成功率/回归率/越界次数)→ 按轨迹手动放宽该角色 `approvals` 档/中危白名单」实现。⚠️ 不可逆动作的验证门实测 **17% 漏报率(FNR,n=10000)**——所以高危永不并入棘轮。

---

## 3. 七类永久人工硬门(任何角色、任何信任阶段都不自动)
对应 ✅「只有 0.8% 不可逆」里那一小撮 + CLAUDE.md 红线 + playbook 的 `greenlightRequiredFor`:

1. **merge / push 主干** —— coding agent 不能批准/合并自己的 PR(✅ Copilot+Devin 靠 branch protection 强制)。
2. **删数据 / 删库 / 不可逆迁移**。
3. **花钱**(下单、付费、改计费)。
4. **对外发送**(发客户消息、发布内容、对外承诺)。
5. **改凭证 / 权限 / 密钥**。
6. **民族语言内容 / 法务合规**(交 human-only 的 legal)。
7. **改正在跑的栈**(docker-compose / 大脑自身 config / 生产部署)。

> 落地 = 每个 profile 的 `approvals.greenlightRequiredFor: [merge, push, destructive, spend, external-send, credential-change, stack-change]`;命中即进 **greenlight Inbox** 等创始人 YES。

---

## 4. Hermes 落地路径(L0→L4,逐级爬棘轮)
映射 `workflow-playbook.md` 的阶梯到本矩阵:

| 级 | 自动放行范围 | Hermes 机制 | 仍人工 |
|---|---|---|---|
| **L0 现在** | 无(全员 manual) | `approvals.mode: manual` | 一切 |
| **L1 建信任** | autonomous 角色:测试/lint 绿的卡自动进 review | 同上 + CI/测试当门 | review + 七类硬门 |
| **L2 验证当门** | 低危自动放、高危拒、拿不准才问(按角色矩阵) | **`approvals.mode: smart`** + 各 profile `greenlightRequiredFor` | 七类硬门 |
| **L3 critic 门** | autonomous 角色:critic worker(便宜模型档:单 token 快筛→命中才 CoT)审完自动出 PR | 加 qa/critic worker | 七类硬门(永久) |
| **L4 触发自动化** | cron 夜间无人值守派日常卡 | kanban cron(`cron_mode` 放开低危) | 七类硬门 + 经营决策 |

**关键纪律**(贯穿全程):orchestrator(cto)**无 write/exec 工具**(dispatcher-only);worker 回**带证据 checkpoint**(STATUS/RESULT/CREATED/SUMMARY/ISSUES);写操作单线(同文件别并行写);merge 永远人工。

---

## 5. 开源参考(借心智,不照搬;详见 `team-references.md`)
| 项目 | 借什么 | license/性质 |
|---|---|---|
| **微软 [Agent Governance Toolkit](https://opensource.microsoft.com/blog/2026/04/02/introducing-the-agent-governance-toolkit-open-source-runtime-security-for-ai-agents/)** | PEP/PDP 策略引擎模式(ALLOW/DENY/REQUIRE_APPROVAL/MASK)+ OWASP Agentic 10 风险清单 | 开源 ✅ |
| **[Agentic Trust Framework](https://cloudsecurityalliance.org/blog/2026/02/02/the-agentic-trust-framework-zero-trust-governance-for-ai-agents)**(CSA) | "autonomy 要挣得" 的 4 级成熟度心智 | 框架 🟡 |
| **[Levels of Autonomy for AI Agents](https://arxiv.org/html/2506.12469v1)**(arxiv) | 5 级自治分类法 | 论文 🟡 |
| **[AURA](https://arxiv.org/pdf/2510.15739)**(arxiv) | Agent 自治风险评估 + HITL 混合打分 | 论文 🟡 |
| **[Anthropic measuring-agent-autonomy](https://www.anthropic.com/research/measuring-agent-autonomy)** | 涌现一手数据 + 三条工程原则(§2) | 一手 ✅ |

⚠️ **没有 turnkey 的"自治涌现引擎"开源件**(Claude Code 自己都在 [issue #47183](https://github.com/anthropics/claude-code/issues/47183) 求)。我们的棘轮 = 策略矩阵(本文)+ Hermes `approvals.mode: smart` + 周期复盘,自己拼。

---

## 6. 下一步(实施顺序)
1. **先验烟测**:确认 dispatcher→worker 链能跑、worker 正确卡在 L0 manual 门(进行中)。
2. **补全 SOUL 自我中断条款**:23 角色统一写死"不可逆/拿不准 escalate"。
3. **给 profile 配 `greenlightRequiredFor`**(七类硬门)——先 core 角色(architect/dev/qa/security/mongolist/cto)。
4. **autonomous core 角色切 `approvals.mode: smart`**(L2),hitl-assistant 留 manual。
5. **建周期复盘**:看板看每角色成功率/回归/越界 → 按轨迹拓宽中危白名单(棘轮)。
6. L3 critic worker / L4 cron —— 信任累积后再上。

> 自治**逐角色、逐风险档**地放;高危七门**永不**并入棘轮。这就是"确保涌现而不翻车"的全部要义。
