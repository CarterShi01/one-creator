# `agent-profile/` — Agent 身份发布层

本模块把两类不同的源真相编译成同一份目标无关 Profile Release：

- DomainSurface 的 `operator` → System Profile；
- Team 公共 API 的 Business Role/Skill/Resource/Hand view → Business Profile。

它不注册 MCP、不保存 endpoint/secret、不决定目标 Runtime 文件路径，也不安装任何东西。
Distribution 只消费这里发布的 `oc.agent-profile-catalog/1` 与 Brain 发布的
`oc.mcp-client-manifest/1`。

```bash
python3 agent-profile/ops/compile.py
python3 agent-profile/ops/validate.py
python3 agent-profile/ops/check_drift.py
```

迁移期 7 个 System Profile 的 policy/skill 正文只读旧 Team source，以便与现有 44 个 Runtime
profile 精确对账；Release 已复制为 content-addressed blob，因此下游不再读取 Team。Wave 5 将这些
system source 移入 `agent-profile/system/`，Profile ref 与 Release schema 不变。
