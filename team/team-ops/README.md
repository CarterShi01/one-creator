# team/team-ops — team-builder 的工具流水线 + 治理闭环

> **一句话**:`roster.yaml` 是"这支队是谁",`team-ops/` 是 **team-builder 管这支队用的一柜子工具**——
> 9 站生命链路(发现→评估→vet→写→装/部署)的节点工具,经 `team-ops-mcp` 暴露成 typed 工具给 team-builder 调;
> 外加一套"养对这支队"的治理闭环(借开源 `harness` 方法论)。
>
> 架构与重构计划见 [`docs/design/team-builder-agent.md`](../../docs/design/team-builder-agent.md);
> 每节点的开源工具选型见 [`docs/design/team-ops-ecosystem-glue-plan.md`](../../docs/design/team-ops-ecosystem-glue-plan.md)。

## 目录(按 pipeline 节点组织)

```
team/team-ops/
├── README.md                本文(team-ops 索引)
├── pipeline/                ← 生命链路的可执行节点工具,一节点一目录
│   ├── discover/discover.py     ③ 搜外部:MCP Registry / OpenAgentSkill / plugin marketplace / awesome-list
│   ├── evaluate/health.py       ④ 评估复用:deps.dev 健康信号(license/stars/forks/issues)
│   ├── vet/vet.sh               ⑥ 第三方安全 vet:链式扫描器(未装→降级 checklist)
│   └── apply/apply.sh           ⑦ 落地:path-scoped 提交 team/ + 脑侧 install-team(立即生效)
├── mcp/                     ← team-ops-mcp(stdio):把 pipeline/* 包成 typed 工具给 team-builder 调
│   ├── server.py                工具装配器
│   ├── tools/                   一文件一工具(discover/evaluate/vet/checkup/apply…)
│   └── schema/                  各工具 I/O 契约
├── methodology/             ← 治理知识层(非工具,借 harness 方法论)
│   ├── binding.md               ★字典:harness 概念 → Hermes + 复用/N/A
│   ├── STEWARDSHIP.md           playbook:加/改/合角色 + 定期体检
│   └── patterns.md              6 模式 → spawn/decompose 绑定
├── checkup.py               ⑧ 体检(横切治理子系统:审计 + 路由混淆;与 routing/ 紧耦合,不拆)
├── routing/                 路由/设计遥测(传感器:score_native[--repeat] · gate · bench · 探针)
└── selftest_lifecycle.sh    生命链路自测
```

## 两半:工具流水线 vs 治理闭环

| | **pipeline/ + mcp/**(工具层) | **checkup + routing + methodology/**(治理闭环) |
|---|---|---|
| 是什么 | team-builder 管队时调的"动作"(发现/评估/vet/写/装) | "把这支队养对"(查重叠/合并/下线的方法论 + 传感器) |
| 暴露方式 | `team-ops-mcp` typed 工具(描述路由,Hermes 自动选) | `checkup.py` 一键体检 + 照 `methodology/STEWARDSHIP.md` 走 |
| 底座 | 各节点开源工具(MCP Registry / deps.dev / 扫描器…)| 借 `team/reference/harness` 方法论(submodule,零成本随上游变好)|

**升级治理判断 = `git submodule update --remote team/reference/harness`**(从不拷贝、只引用)。

## 怎么用

```bash
# team-builder 经 team-ops-mcp 调工具(目标态):team_discover / team_evaluate / team_vet / team_apply / team_checkup
# 体检(横切,直接能跑):
python3 team/team-ops/checkup.py --repeat 5      # 审计 + 路由混淆(过噪声)
python3 team/team-ops/checkup.py --no-run        # 只审计,不打 LLM(proxy 不可达也行)
```
→ 出"该治理什么"报告(空/薄描述、稳定混淆、磁铁角色)→ 据报告走 [`methodology/STEWARDSHIP.md`](methodology/STEWARDSHIP.md)。

## 边界:测团队 vs 测工作(与 team/eval 正交)

| | **team-ops/**(本层) | **team/eval/** |
|---|---|---|
| 交付物 | 一个结构正确、把活派对地方的团队 | 一次任务被手正确执行 |
| 性质 | 团队健康闭环(设计+诊断同一 owner)| 独立核验产出 |

## 核心原则

1. **owns 已退役,全原生**:边界 = `description` 文本,不加结构字段(见 [[routing-surface-is-description-owns-retired]] / `methodology/binding.md`)。
2. **措辞是噪声,合并是杠杆**:`checkup.py --repeat` 过噪声;稳定混淆 → 先想合并,sharpen 次选。
3. **工具是工具,不是文档里的 bash**:节点动作经 `team-ops-mcp` 暴露成 typed 工具(R1),agent 不再从 prose 重构命令。
4. **复用而非吞并**:harness 知识引用不抄;开源节点工具只 wrap 不重造。
