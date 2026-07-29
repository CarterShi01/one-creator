# Semantic Catalog 摸排结论

这张表只留**会影响 Bot 当前回答或动作开放**的矛盾。每项都有 owner 和当前处理结论；没有结论的能力不进入可执行 Action Catalog。

| 事项 | Owner | 当前证据 | 处理结论 |
|---|---|---|---|
| Task Plane 是否已在生产部署 | deploy/operator | 代码与测试已存在，但本地 repo 无生产 deployment receipt | Catalog 标 `deployment_status: unknown`；部署回执上浮后再改 |
| WorkItem 与 Task 命名 | Task/Cockpit | WorkItem 是创建界面，wire authority 是 A2A Task | 分成两张 Concept Card，禁止互作别名 |
| Hermes Card/Run 与 Task/Attempt | Task backend | Hermes 仍有原生 Card/Run，系统级 Task Store 独立 | 分层建卡；Card/Run 只作为 backend detail |
| Area 与 Project category 重叠 | Goal/Project | ADR 0076 明确延后 category 退役 | 同时解释：Area=注意力归属，category=项目类型，不自动迁移 |
| Area 一等对象只有名字、无实例 authority | Goal | `areas.yaml.objects` 与 `objects_backed` 已存在，实例模型未建 | Catalog 只解释语汇和 gap，不开放创建实例动作 |
| FocusFrame 写入口 | Goal/Cockpit | 当前是只读投影，没有签名草案路径 | 保持 read-only，不生成写 Action Card |
| Runlog 统一 authority | Memory | 设计目标存在，CLAUDE.md 明示自动归档尚未落地 | 标 designed/not_deployed；正文 reader 只读已存在文件，当前无文件即统一 not_found，不能伪造自动归档 |
| Artifact 正文 | Task/Context | Task Store 默认只存 URL/ref Parts | 动态 reader 返回 Artifact metadata，并仅解析受支持且授权的 Part ref；不把 ref 当正文 |
| Cockpit Partner 与同机 CC partner | Identity | 前者项目裁剪只读，后者文档定义 founder 等权 | 分成不同 surface/principal；名称不映射权限 |
| Message action endpoint 返回 501 | Cockpit | contract 有 approve/unblock/reject，公网不实现 | 不进入可执行 Registry，只保留 route/guide |
