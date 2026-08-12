# team/materialize/compile — per-Hand 投影适配层

本目录把 `team/core/` 的中立 Role/能力声明编译为各 Hand 的原生配置：

- `hermes/`：Hermes profile、SOUL、MCP 与 toolset 收窄。
- `cc/`：Claude Code agent/command/hook/tool-policy 投影。
- `codex/`：Codex 适配位（按需扩展）。
- `views/`：仅供 UI/分发消费的可重建视图。

Role 与 Hand 是两个维度。Hermes 是与 Claude Code/Codex 平级的 Hand，同时拥有
Resident Agent Provider lifecycle；这不赋予它 Brain、Card/DAG 或 Storage authority。

Hermes 投影器对每个 `hand: hermes` Role 统一注入
`agent.disabled_toolsets: [kanban, ...]`。Hermes 原生 dispatcher/bridge/decompose 接缝已退役；
Role 需要读写 WorkItem/Card 时，与其他 Hand 一样调 Brain MCP。

主要验证：

```bash
python3 team/materialize/compile/hermes/gen-profiles.py
python3 team/materialize/model/validate_roster.py --regen
python3 team/materialize/model/manifest.py --selftest
```

`.gen/` 是可重建产物，不是第二真相源。
