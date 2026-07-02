---
doc: reference
title: "角色团队落地手册 — 把 role-team 调研变成可跑的团队"
status: current
summary: "把 role-team 调研变成可跑的团队"
last_reconciled: "2026-07-03"
---

> 📌 **活参考(非现状权威)。** 仍在用的菜单 / 仍成立的机制参考;系统**现状**以 [`design/`](design/) 为准,历史调研在 [`research/`](research/)。

# 角色团队落地手册 — 把 role-team 调研变成可跑的团队

> ⚠️ **机制已升级(2026-06-08)**:`scripts/setup-role-team.sh` + `scripts/role-team/{roles.tsv,souls/}` **已退役**,被一级目录 **`team/`(team-as-code)** 取代,花名册也换成 oh-my-hermes 基线(7 角色)。**落地怎么做以 [`team/README.md`](../team/README.md) + [`team/build.sh`](../team/build.sh) 为准**;替换决策见 [`role-capability-and-decision-records.md §7`](role-capability-and-decision-records.md)。
> 本文下方的**正交三轴原则**和**build-vs-buy 角色分类**仍然有效(设计依据),但**资产路径与命令以 `team/` 为准**。

> 配套调研:[`docs/research/role-team.md`](research/role-team.md)(为什么这么设计、铁律、出处)·
> [`docs/orthogonal-layers-and-orchestration.md`](orthogonal-layers-and-orchestration.md)(正交层+编排心智模型)。
> 历史:本文原 = **怎么做**(1 orchestrator + N worker via 看板),以 **monge-ai** 为实例。
> 资产(已迁):~~`scripts/setup-role-team.sh` + `scripts/role-team/{roles.tsv,souls/}`~~ → **`team/build.sh` + `team/{roster.tsv,souls/}`**。

## 0. 一句话原则(先钉死,防反模式)

**profile = 角色(跨项目复用),不是项目。** 三轴正交:

| 轴 | 是什么 | 落地 |
|---|---|---|
| **项目轴** | 在哪干 | **workspace**(`/workspace/<project>`) |
| **角色轴** | 以谁的身份干 | **profile**(architect/backend/qa… 跨项目共享) |
| **协作轴** | 怎么交接 | **看板**(每项目一块 board) |
| **项目上下文** | 这是什么项目 | 各 repo 的 **`CLAUDE.md`** |

→ "给 monge-ai 建角色团队" = 建**全局可复用的角色 profile**,monge-ai 是第一个用户;下个项目复用同一批角色,
只新建一块 board + 一个 workspace。**别为每个项目建专属 profile**(= CLAUDE.md 点名的反模式,且碎片化全局记忆)。

## 1. 完整角色花名册(build-vs-buy,按 role-team 调研判据)

判据:① 可自动验证(测试/编译/客观对错)→ 才考虑自主 agent;② 不可逆/对外/合规 → 必须人在环 + 专业 SaaS;
③ 角色越多 ≠ 越好,默认少而强。下表是 monge-ai(创业项目,角色多)的实例化:

| 角色 | 归属 | 落地方式 | 备注 |
|---|---|---|---|
| **orchestrator** | 编排 profile | Hermes profile(限工具) | 只路由不执行 |
| **architect** | 自主 worker ✅ | Hermes profile | 有产物、可评审 |
| **backend** | 自主 worker ✅ | Hermes profile | 测试/编译可验证 |
| **qa** | 自主 worker ✅ | Hermes profile | 客观对错 |
| **mongolist**(项目特有) | 自主 worker ✅ | Hermes profile(第二批) | 传统蒙古文整形/编码,可对照标准语料验证 |
| 产品经理 / 策划 / UX | HITL 助手 | skill / personality,或你 + AI 起草 | 需求/审美/优先级你拍板,不可自动验证 |
| 运营 / 增长 | HITL + SaaS | MCP 接分析/增长 SaaS | 真实系统操作,可逆性低 |
| 销售 / 商务 | HITL + CRM | MCP 接 CRM | 对外承诺不可逆,不能自动 |
| **法务 / 合规** | 真人 + 专业 SaaS | 不做 agent | monge-ai 高压区:民族语言内容监管、微信内容安全、个人语音数据、ICP/小程序备案 |
| **财务** | 真人 + 记账/合规 SaaS | 不做 agent | 审计红线,不可逆 |
| **创始人 / CEO** | 你本人 | 不做 agent | 定方向、拍板、验收、对外承诺 |

> 这一张表就是用户问的"世界岛角色多"的答案:**该自主化的做成 profile(5 个),其余明确归人/SaaS。**
> 反模式:把 14 个角色全做成自主 agent → 协调崩溃(见 role-team 调研第三部分)。

## 2. 一键搭建(在容器内)

```bash
docker compose exec hermes-agent bash /one-creator/scripts/setup-role-team.sh
#   默认建 orchestrator + architect + backend + qa,并为 monge-ai 建一块看板。
#   --all          连 optional 角色(mongolist)一起建
#   --no-board     只建角色、不建看板
```

脚本做的事(幂等,可重跑):
1. 对 `scripts/role-team/roles.tsv` 里每个角色:`hermes profile create <name> --clone --description "..."`
   (`--clone` 继承当前能用的 router/tc-code 配置 + skills,worker 立即可用),再用
   `scripts/role-team/souls/<name>.md` 覆盖该 profile 的 `SOUL.md`。
2. 为 monge-ai 建一块 board(`default_workdir=/workspace/monge-ai`)。
3. 打印后续步骤。

## 3. 手动步骤(脚本背后 + 你在 webui 要做的)

脚本能做的是 profile/board/SOUL;**有几步是人/webui 的活**:

- **orchestrator 限工具(可选硬化)**:"只路由"已由 SOUL 强约束(prompt 层,确定有效)。要引擎级硬限,
  对话时让它加载 `kanban-orchestrator` skill,或在 `profiles/orchestrator/config.yaml` 配 `toolsets`
  排除 file/code/terminal —— ⚠️ **toolset 名要按你钉的 vendor 版本核实**(默认 `["hermes-cli"]`),别照抄。
- **worktree + review 流**:在 webui 的 board 设置里开(与你已配的其它项目一致)。
- **worker 的脑(模型)**:`--clone` 出来的 worker 用 `tc-code` 驱动 claude-code(偏弱但免费免登录,够证明配线)。
  明天 OAuth 调通后,把各 worker `profiles/<name>/config.yaml` 的 `model.default` 改成 `oauth-opus-4-8` 更稳。

## 4. 跑一轮(派活 → 交接 → 验收)

1. webui 切到 **orchestrator** profile,说一句:**"建 monge-ai 第一阶段。"**
2. orchestrator:`hermes profile list` 发现角色 → 读 `/workspace/monge-ai/docs/roadmap-phase1.md` →
   照 task graph 用 `kanban_create(assignee=..., parents=...)` 派卡(先根任务、依赖未完的挂 parents)。
   ⚠️ **派给不存在的 assignee 会被 dispatcher 静默丢弃** —— 所以先 profile list 核对。
3. dispatcher 每 60s 扫看板,对 ready 卡用 `hermes -p <角色> ... chat -q "work kanban task <id>"`
   起**独立 OS 进程**;worker 走 kanban-worker 生命周期,用 claude-code skill 在 `/workspace/monge-ai`(worktree)落地。
4. worker 收尾 `kanban_complete(summary, metadata)`;阻塞 `kanban_block` + 评论(不打扰人)。
5. **你 review**:代码留 worktree、不 push;过了再合。

## 5. 成本 / 记忆 / 并发(别踩)

- **成本**:每个 profile = 独立 home + 独立 model/凭证;每个 worker = 一个 OS 进程。**N 角色 ≈ N 倍 token/资源**。
  从 4 个起步,跑通再加 mongolist。看板 `max_in_progress` 控并发(现配 2)。
- **记忆**:多 profile 让全局记忆碎片化 —— 角色领域知识放**各自 profile**;跨角色共享靠**看板 + 项目 repo**,
  **不进全局 MEMORY**。worker profile 尽量薄(persona + skill)。本仓库 `hermes-home/.gitignore` 已设成
  **只备份角色定义**(SOUL/config/profile.yaml),不备份 clone 来的 skills/memories/会话/密钥。
- **profile 不是文件系统沙箱**(只隔离状态)。真隔离靠 workspace/worktree 纪律。

## 6. 复用到下一个项目

角色 profile 已是全局的。下个项目只需:① 在 `oc-hands-workspace/<proj>` 建 repo + 写 `CLAUDE.md` 项目上下文;
② `hermes kanban boards create <proj> --default-workdir /workspace/<proj> --switch`;③ 切 orchestrator 派活。
**不新建 profile** —— 这就是"一个脑 / 角色复用 / 每项目一块板"的复利。
