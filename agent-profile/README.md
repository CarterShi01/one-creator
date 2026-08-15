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

7 个 System Profile 的 policy/skill 正文由 `agent-profile/system/` 持有；Team public API 只提供
Business Profile 输入。两路正文都复制为 content-addressed blob，下游只读 release，不读取源目录。
