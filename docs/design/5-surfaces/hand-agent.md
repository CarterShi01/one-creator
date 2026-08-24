---
doc: design
title: "Hand 接入面 — 一个 OC App endpoint"
status: current
canon_ref: surfaces
owns: [distribution/lifecycle]
summary: "Claude Code、Codex 与 Hermes 都只安装一个经 Account 鉴权的 OC App MCP endpoint；生命周期 hook 只注入项目锚，不携带业务 Profile 或内部拓扑。"
last_reconciled: "2026-08-24"
---

# Hand 接入面

交互式[Hand](../glossary.md#hand) 通过 `${OC_APP_BASE_URL}/mcp` 使用 OC。客户端只知道 base URL 与自己的 Account token，
不知道 Prefect、Kanboard、Hermes Gateway 或任何内部 service name/port。

[Distribution](../glossary.md#distribution) 的目标声明位于 `distribution/targets/claude-code.yaml`、
`distribution/targets/codex.yaml`、`distribution/targets/hermes.yaml`。渲染器
`distribution/render/renderer.py` 生成各生态原生的 MCP 注册与 lifecycle hook；安装包不包含 Team
profile、Skill 正文或业务 capability 副本。`distribution/apply/package_applier.py` 只修改 ledger
拥有的文件，支持 no-op、repair、回滚和 leave。

Hand 开始会话时，hook 读取项目的 `.oc/project`/`.oc/project.json` 锚，向 OC App 提供当前项目
范围。真正的 [Project](../glossary.md#project)、[Team](../glossary.md#team)、
[WorkItem](../glossary.md#workitem) 源数据仍由 OC App 按 [principal](../glossary.md#principal) 即时读取和披露。
