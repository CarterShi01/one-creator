# Contexture / OC App 终局迁移：会话交接

日期：2026-08-23

## 当前提交点

- 分支：`master`
- 基线：`4298920c feat(team): add native declaration draft review`
- 本次待提交：Cockpit Team draft 创建与决策改走原生 `oc_app.domains.team.TeamRole`，不再调用 Brain 的 `team_draft_create` / `team_draft_decide`。

## 已完成的方向性迁移

近期 `master` 已包含以下关键切换（以 `git log --oneline` 为准）：

- Distribution 承接私有 hand admission ledger 与 Gateway admission hash 加载。
- Cockpit hand 管理改经 Distribution；Memory evidence refs、Notebook capture、Receipt audit 已改走原生 backend。
- Team declaration draft review 已实现原生 Role；本次将 Panel 的两个剩余调用接入该 Role。

此前迁移的架构结论仍有效：

- `oc_app` 是业务真相与 Contexture 原生能力入口；Runner 只负责外部执行与恢复；Hermes 是 provider 适配。
- WorkItem 保留声明/绑定语义，WorkExecution 保留 Card/DAG/lease/HITL/events 真相。
- Conversation 是跨端会话索引，答案正文仍归 Provider run；Records 仅是跨对象审计。
- Agent Profile 的内容源是 OC App Role/Skill + Team，Distribution 负责物化发布。
- 不以避免重复为迁移准则：若已迁移实现的边界或模型较差，应直接替换。

## 本次代码变更

- `cockpit/backend/http_api.py`
  - 新增 `/v1/team/drafts` 与 `/v1/team/draft-decision`。
  - 由 backend 构造 `OneCreatorChannels`，调用 `TeamRole` 的 `team/create-draft`、`team/decide-draft`。
- `cockpit/panel/src/server.ts`
  - Team intent 改为 `postCockpitBackend("/v1/team/drafts", ...)`。
  - Team draft 决策改为 `postCockpitBackend("/v1/team/draft-decision", ...)`；移除了对 Brain approval/draft tool 的依赖。
- `cockpit/backend/selftest_snapshot.py`
  - 为上述原生调用增加静态契约断言。

## 续接优先级

1. 对 `cockpit/panel/src/server.ts` 的剩余 `callTool` / `fetchSnapshot` / `readResource` 做逐项能力映射。不能删除 Brain 服务，直到每项有等价原生真相源与端到端验证。
2. Hands：确认 Distribution admission ledger 已完整替代旧 `brain-mcp/kernel/boundary/admission.py` 的签发、撤销、导出、touch、Gateway 消费语义；尤其验证明文 token 仅出现一次、owner 隔离、60 秒撤销可见性。
3. Cockpit snapshot：建立原生 Cockpit read projection，聚合 Goal/Project/WorkItem/WorkExecution/Activity/Team/Schedule 等，不可把旧 Brain snapshot 聚合器原样长期保留。
4. 迁移 Board、Memory、审批与 records 的残余调用；保持 Panel 只做浏览器边界与无状态转发。
5. 仅在所有消费者、Docker 服务、发布入口、测试与文档均不再依赖后，删除 `brain-mcp`、旧 `domain`、`agent-profile` 根目录，并用全仓引用审计证明。

## 建议验收命令

```bash
uv run python -m cockpit.backend.selftest_snapshot
npm --prefix cockpit/panel run build
uv run contexture check
uv run python tools/verification/agent_interface_gate.py offline
git diff --check
```

部署前另需使用实际密钥执行根与 Cockpit compose 配置验证；不要将密钥写入仓库。

## 注意事项

- 先检查 `git status --short`；工作树可能由并行会话继续产生改动，不要 reset/checkout 覆盖。
- 不要把浏览器 session 的 `X-OC-Principal` 当成可公开伪造输入；任何窄 Host adapter 必须由私有 token 保护，且业务 scope 必须在 OC App 域内再校验。
- 当前任务尚未达到删除 `brain-mcp` 的条件，不能将部分绿色单测作为终局证据。
