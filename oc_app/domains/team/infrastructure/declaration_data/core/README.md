# `team/core/` — Team 业务真相源

本目录只保存 Business Role 与可绑定经验/资源：

| 内容 | 位置 | 语义 |
|---|---|---|
| 角色与绑定 | `roster.yaml` | Role、labels、selector、binding、Hand applicability |
| 资源描述符 | `catalog.yaml` | skill、MCP connector、生态 plugin；不含 command/hook |
| Hand 类型 | `hands.yaml` | 业务适用范围与生态卡片；不含安装路径/落盘格式 |
| Role 正文 | `roles/*.md` | Business Role 身份与领域边界 |
| Skill 正文 | `skills/*.md` | 用户沉淀的可复用业务经验 |

System Profile 正文在 `agent-profile/system/`；用户 workflow、hook 与目标 adapter 在
`distribution/`。`core/` 不保存生成 Manifest、目标文件或安装状态。

修改后运行：

```bash
python3 team/team-ops/validate.py
python3 team/views/gen_roster.py
python3 distribution/profiles/ops/compile.py
```
