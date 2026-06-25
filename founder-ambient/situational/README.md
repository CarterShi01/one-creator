# situational/ — 态势感知 digest

`scripts/reflect.py`(骑 Hermes cron + reflect 范式)把 `declared/` + `derived/` 跑过
`policies/` 阈值，产出 `situational.local.yaml`：`alerts` + `digest` + `context_for_brain`。
这份 digest 是喂给 `ambient-officer` role(及 `amb://situational` MCP resource)的态势 context。

- `situational.template.yaml` — 样板(提交,看格式)
- `situational.local.yaml` — 真实产物(**gitignore**,本地)

校验 `../schemas/situational.schema.yaml`。
