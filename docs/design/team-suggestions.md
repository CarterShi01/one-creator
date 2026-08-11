---
doc: design
title: "团队治理建议 — team-builder 判断、Storage 托管、人审后执行"
status: current
summary: "team-builder 定期检查 roster/边界/装备/scope/执行，建议写 Storage team.operations，座舱只读浮现；机器不自动改 Team truth，定时 Workflow 经统一 Backlog graph writer 执行。"
adrs: ["0113", "0112", "0110", "0019", "0025"]
last_reconciled: "2026-08-11"
---

# 团队治理建议

## 1. 正确分工

```text
team-builder(LLM 判断)
  → Storage team.operations/.oc-suggestions.json
  → gen-portal-view(只读投影)
  → Cockpit Team/Health(浮现)
  → 创始人审批
  → team_apply / as-code diff
```

Python 规则可提供客观信号,但不代替 team-builder 的语义判断。Cockpit 不生成建议,
更不从投影回写 Team truth。

## 2. 检查维度

| 维度 | 要回答的问题 |
|---|---|
| 完整性 | 项目是否缺角色,是否有长期空转/孤儿资源 |
| 边界 | 角色是否重叠、吸走别人的活、description 是否可路由 |
| 装备 | skill/MCP 是否重复、缺失或配错角色 |
| 编制/scope | division 与 project squad 是否膨胀/失衡 |
| 执行 | hand/provider 覆盖是否足够,派卡是否与 role 对齐 |

建议常用 `type`: `merge` / `disable` / `sharpen` / `scope` / `describe` / `add`。
同一根因合并为一条,按影响×紧迫度排序。

## 3. 台账协议

规范落点是 Storage `team.operations` 容器内 `.oc-suggestions.json`。写方与读方都经
`team/materialize/state/oc_paths.py`,激活后由其要求 Storage activation 并调 Catalog;
激活前 legacy Provider 路径只是可回滚 fallback。

```json
{
  "id": "sug-01",
  "type": "merge",
  "priority": "high",
  "title": "research 和 deep-research 语义重叠",
  "targets": ["research", "deep-research"],
  "reason": "<team-builder 的证据与判断>",
  "handoff": "<交给 team-builder 执行的指令>"
}
```

文件是 Team 运营建议的中心真相,portal JSON 与前端卡片都是可再生投影。

## 4. 触发现状

目标 Workflow 为 `survey → diagnose → prescribe`,由 Hermes Provider cron 定时触发;
三个节点都由 `team-builder` 执行。但 ADR 0112 后 `workflow.py` 仍引用已删除的
`instantiate_template_graph`,因此定时实例化当前**尚未恢复**。

在该缝合上前,可人工调用 team-builder 执行同一套检查并写规范台账;
不得宣称 cron 闭环已 live。缝合时应转向 Backlog graph create,不恢复 Hermes Kanban。

## 关键不变量

- 建议由 team-builder 判断,不由机械映射器代替。
- 建议只举手,绝不自动改 roster/catalog/role truth。
- 台账只经 Storage `team.operations` 寻址,不自拼 Provider Home 路径。
- Cockpit/portal 只读浮现,不持第二份建议真相。
- Workflow 未缝合前明确 fail loud,不静默假成功。
