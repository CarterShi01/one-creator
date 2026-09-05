# Cockpit「助理」与 Resident Hermes 收口执行计划

> 状态：W0–W6 已实现；W7 离线 Gate 已通过，生产 full-mode Gate 待部署环境签署。
>
> 目标设计：[`cockpit-resident-hermes-assistant-detailed-design.md`](cockpit-resident-hermes-assistant-detailed-design.md)。
> 本计划按纵向可验证切片推进；阶段内可以拆小提交，但不得用 UI mock 代替 Provider 证据，也不得原样恢复
> 已退役的 OC Conversation authority。

---

## 0. 实施纪律

1. 每一阶段先补合同/测试，再接实现，最后更新 canonical design；
2. 保持 Omnigent Workbench 直连路径不变；
3. 不恢复 `oc-cockpit` profile、第二个 Resident 或 Panel LLM；
4. 不把 transcript/session 复制进 OC Object DB；
5. 不把 shared Substrate 依赖因 UI 收口搬进 `hermes/`；
6. 所有身份、target 和工具边界由服务端产生，浏览器只提交消息和 opaque id；
7. 默认 founder-only，未完成 delegated credential 前不开放 partner；
8. 每次提交前检查 worktree，只暂存本计划文件，保留并发 Session 的无关修改。

## 1. 阶段总览

| Wave | 结果 | 主要 Gate |
|---|---|---|
| W0 | 决策、文档、回归保护 | 设计与 ADR/现状差异清楚，旧错误终态不能继续被测试固化 |
| W1 | Hermes native Session/run 合同可用 | 上游 patch 可重复应用；session/turn/replay/control 合同测试通过 |
| W2 | OC App Assistant facade | 鉴权、founder-only、ownership、错误投影和 SSE 无第二事实 |
| W3 | Cockpit Panel + Web 对话竖切 | 普通 Resident Session 多轮、刷新、approval/clarify 浏览器 E2E |
| W4 | 导航与自动化收口 | 一级「助理」完成，旧 URL 迁移，Schedule 行为零回归 |
| W5 | 能力与连接投影 | Hermes-owned/shared 由声明计算，不硬编码复制库存 |
| W6 | 历史资产与运行合同收拢 | misplaced/stale assets 有明确去向；runtime descriptor 完整 |
| W7 | 生产与端到端验收 | OC MCP 真读写、外部事件、cron、Cockpit 三路证据齐全 |

## 2. W0：冻结决策与现状保护

### 2.1 产出

- 新增本详细设计与执行计划；
- 更新 `docs/design/30-interfaces/cockpit.md`：恢复 Resident Assistant 路径，同时保留 Workbench 直连；
- 更新 `docs/design/40-runtime/runtime.md`、`00-system/flows.md`、`topology.md`；
- 修正 `hermes/README.md` 和 `provider_contract.py` 中“只负责 connector/schedule”的漂移；
- 将 `check_resident_hermes_topology.py` 从“禁止 Session runtime”改为验证唯一 Resident Action Chat；
- 增加静态 gate：禁止 `hermes-cockpit` 服务和 `oc-cockpit` profile，要求 Assistant route/contract。

### 2.2 Gate W0

- 文档 lifecycle 校验通过；
- contract/test 不再把正确目标判为错误；
- `git grep` 只允许历史 ADR/归档中出现“Session runtime retired”的陈述。

### 2.3 回滚

仅文档和静态合同；可逐文件回退，不触碰运行数据。

## 3. W1：恢复 Hermes Provider-native Session/run seam

### 3.1 先确认上游能力

在固定 `vendor/hermes-agent` commit 上记录：

- `/v1/runs` 是否原生创建/继续 native session；
- session list/get/history 合同；
- SSE event id/cursor/replay；
- approval、clarification、messages steer/queue、stop；
- title/usage/tool events；
- API key 验证和 bounded metadata；
- Provider 重启后的 run/session 可恢复范围。

### 3.2 Patch 所有权

恢复 `hermes/patches/agent/`，但只保留 Resident 需要且上游缺失的最小 patch：

- session continuity / follow-up turn；
- approval/clarification/message controls；
- bounded metadata，不进入 prompt；
- cursor/replay 和稳定 run status；
- server-side fixed workspace/tool ceiling；
- 对应 upstream tests。

`ops/deploy/up.sh` 在构建 agent base 前幂等应用 patch，并在 drift 时 fail closed；不得像 WebUI patch 当前逻辑
一样“失败后继续构建”。`hermes/selftest_layout.py` 验证 tracked patch、apply loop 和禁止旧 Kanban overlay。

### 3.3 Provider client

新增 `hermes/api/assistant_client.py`：

- typed request/response normalization；
- connect/read timeout；
- API key header；
- JSON body size、event frame size和 cursor 限制；
- upstream 4xx/5xx/unreachable 的稳定错误分类；
- 不落盘、不缓存 transcript。

### 3.4 Gate W1

- upstream patch tests；
- client fixture tests；
- create session → first turn → follow-up same session；
- SSE disconnect/replay；
- approval、clarify、queue/steer、stop；
- provider restart 后至少 native session/history 可查询。

## 4. W2：OC App Assistant facade

### 4.1 模块边界

新增 `oc_app/modules/assistant/`：

```text
domain/        opaque refs、状态与错误；不含 transcript entity
application/   actor policy、server-side target/metadata compiler
adapters/      Hermes HTTP Provider adapter
api/           Assistant application facade/types
```

它是 Resident 入口授权 facade，不是新的业务 authority。不得增加 conversation/session transcript table。

### 4.2 Actor policy

- W2 默认 `founder=True` 才可调用；
- principal ref 来自 invocation context；
- session/run ownership 从 Hermes bounded metadata 或等价 provider proof 校验；
- 请求中的 principal、allowed projects、profile、model、toolsets、workspace 字段全部拒绝；
- partner 返回稳定的 authorization error；后续 delegated credential 单独开 Gate。

### 4.3 HTTP adapter

增加专用 `AssistantHttpApplication`，因为 SSE/路径参数不适合通用 `ModuleRouteHttpApplication`：

- 认证复用 Human credential authenticator；
- JSON endpoints 使用统一 `send_json`；
- events endpoint 逐帧转发，支持 disconnect cancellation 和 no-store；
- 上游错误映射 400/403/404/409/429/502/503/504；
- 不把 provider key 或内部 URL 暴露给客户端。

### 4.4 Gate W2

- founder 可创建和继续；partner 被拒；
- 伪造 ownership/profile/toolsets/workspace 被拒；
- A principal 不能读/控 B 的 run；
- SSE 断开不泄漏 task；
- 应用重启不丢 native Session；
- Object DB schema 没有 transcript/session 副本。

## 5. W3：Cockpit Panel 与对话 UI

### 5.1 Panel relay

新增 `cockpit/panel/src/assistant.ts` 和独立 contract：

- 只接受明确 path/method；
- message 上限沿用 Panel input ceiling；
- opaque id/cursor 使用保守字符闭集与长度上限；
- 每次调用显式携带当前 principal credential；
- SSE headers、abort、backpressure 与 upstream timeout 正确；
- Panel restart 不影响 Hermes session truth。

### 5.2 Web state

从历史 AgentChat 只复用安全、仍适用部分：

- event reducer；
- tool/approval/clarify/title/usage 展示；
- cursor 去重和重连；
- stop、steer、queue；
- Markdown/code 安全渲染。

删除/不恢复：

- `/api/sessions` 的 OC Conversation index；
- append turn/run pointer 到 OC DB；
- Panel process-local run journal；
- 浏览器可选 profile/model/workspace/toolsets。

新的 `AssistantChat` 从 Hermes session DTO 渲染历史；URL 使用 `assistant_session=<opaque-id>`。

### 5.3 Gate W3

- first turn 和 same-session follow-up；
- 刷新恢复 transcript 与最近 run；
- pending approval/clarify 恢复；
- unknown event 安全忽略；
- transport failure 与 run failure 分离；
- mobile 390px 完成问答、approval、stop；
- 输入和 tool output 无 HTML 注入。

## 6. W4：导航和自动化收口

### 6.1 Surface contract

- 增加 `assistant` 一级 surface；
- `assistant=chat|automation|capabilities` 为二级 URL state；
- `act` 和 `cron` 从 rail 移除但保留兼容解析；
- 旧 `?v=act` → assistant chat；旧 `?v=cron` → assistant automation；
- mobile bottom bar、command palette、快捷键、标题和可访问性文本同步更新。

### 6.2 页面组合

`AssistantDomain` 组合：

- `AssistantChat`；
- 现有 `CronDomain`，不复制请求/query key；
- `AssistantCapabilities`。

原 ActionFlow：agent runtime 作为 prompt seed；deterministic/direct commit 仍使用原 owner 写路，可在 chat 页
显示快捷动作区。不得让确定性写动作依赖 Hermes availability。

### 6.3 Gate W4

- Desktop/mobile 只出现一个一级「助理」；
- Workbench 仍独立且 browser-direct；
- 所有旧 deep link 有稳定迁移；
- cron list/detail/run/pause/resume/create 零回归；
- direct capture/project create 在 Hermes unavailable 时仍可用。

## 7. W5：能力与连接投影

### 7.1 Contract

在 Operations application 增加 bounded query 或由现有 catalog 在 Panel 侧纯筛选，优先前者：

```json
{
  "resident": {"id":"resident-hermes","status":"..."},
  "owned": [{"ref":"...","owner_ref":"hermes/...","health":"..."}],
  "dependencies": [{"ref":"...","owner_ref":"substrate/...","relation":"consumes"}]
}
```

筛选依据来自 declarations，禁止在 React 中维护 `['hermes-agent', ...]` 真相列表。

### 7.2 Gate W5

- 新增一个 Hermes-owned component 后无需改 React 即出现；
- shared dependency 明确标记“共享”，没有移动所有权的写入口；
- 无健康证据显示 unknown，不显示绿色；
- partner 只看到其有权查看的诊断信息。

## 8. W6：历史资产与运行合同收拢

### 8.1 必做审计

- 增加 `hermes/instances/conversation/runtime.yaml`，声明 identity、Home、API、cron、IM、WebUI、Assistant 和依赖；
- `project-intent-dream` 安装器：验证 profile/release 是否存在，迁移或退役；
- `personal-assistant` 默认人格文案与 Resident SOUL 对齐；
- 顶层 `hermes-home/` 生成内容/凭据/数据库清单，不读取或输出 secret；
- Lark credential 的 `.env` custody 与恢复文档一致；
- 空的 `hermes/patches/agent`、`hermes/surfaces/studio` 不作为虚假组件保留。

### 8.2 数据迁移原则

- 不自动覆盖 `${OC_STORAGE_ROOT}/providers/hermes/home`；
- 先做 digest/类型/mtime inventory；
- session、memory、credential、cron 分类别裁定；
- secret 只能原地保留或通过受控 credential migration，不能进入 Git/evidence；
- 迁移后确保正式运行只挂载一个 Home。

### 8.3 Gate W6

- ownership verifier 能发现缺失 runtime descriptor；
- repo 中每个 Resident-only asset 都位于 `hermes/` 或有明确外部 owner；
- 不存在引用未发布 profile 的可执行 installer；
- compose 和 runbook 对唯一 Home 一致。

## 9. W7：最终验证与发布

### 9.1 自动验证

- Python module/domain/HTTP tests；
- TypeScript contract、Panel tests、Web build；
- Playwright desktop/mobile Assistant E2E；
- Hermes upstream patch apply + upstream tests；
- `hermes/selftest_layout.py`；
- architecture/document lifecycle gates；
- release script dry-run/build smoke；
- existing Omnigent Workbench、Schedule、Account、Project、Notebook regressions。

### 9.2 Golden Journey

在 `e2e/golden/resident.py` 恢复 ADR 0120 的三段 Resident 证据：

1. Cockpit 创建普通 Session，询问一个必须调用 OC MCP 才能回答的问题；
2. 同一 Session 执行一次低风险、可回滚 OC 写动作并验证 owner Module 结果；
3. schedule list/create/run-now/status；
4. 一次真实外部消息往返；
5. 对话、cron 和外部事件均来自同一个 Resident identity/Home。

### 9.3 发布和回滚

发布顺序：Hermes API → OC App → Panel → Web。每一步先 health/capability probe，再开放下一层。

回滚策略：

- UI 可暂时隐藏 Assistant chat，但不能静默导向 Omnigent；
- 自动化继续使用原 API；
- Provider patch 回滚前停止新 run，保留 Home；
- OC App/Panel Adapter 都是无 transcript 状态，可独立回滚；
- 不删除 Hermes native Session 数据。

### 9.4 Gate W7 / Done

逐项核对详细设计 §13 的十条完成定义。任何一项只有 mock、静态配置或间接证据都不算完成；
生产凭据/真实外部系统不可用时，保持 Gate 未放行并记录明确证据，不得把局部单测写成“目标已达成”。

## 10. 实施结果（2026-08-31）

| Wave | 结果 | 已落地证据 |
|---|---|---|
| W0 | 完成 | 详细设计、canonical topology/runtime/Cockpit 文档与静态不变量 |
| W1 | 完成 | 三个 Agent patch；固定上游顺序 apply；57 个 upstream tests；bounded client tests |
| W2 | 完成 | founder-only Assistant module、HTTP/SSE adapter、ownership 和 pending-id 校验；无 transcript schema |
| W3 | 完成 | Panel relay、native history、event reducer、approval/clarify/stop/queue；桌面与 390px E2E |
| W4 | 完成 | 一级「助理」与三个二级页；`act`/`cron` deep-link 迁移；Workbench 继续 browser-direct |
| W5 | 完成 | `resident-status` 从 runtime descriptors 投影 owned/shared，React 无硬编码组件库存 |
| W6 | 完成 | runtime descriptor、唯一 Home 裁定、旧资产审计、失效 installer 退役 |
| W7 | 离线通过、待生产签署 | 完整 offline gate 与 contract Golden 已通过；full journey 已实现但不在未授权环境擅自部署或消耗模型/外部凭据 |

生产签署命令为 `bash e2e/run.sh golden --journey resident --mode full`。它会创建并清理唯一标记的测试
Schedule，并验证同一个普通 Hermes native Session 经 OC MCP 完成写入；任何 credential、容器、模型或外部
adapter 缺失都严格失败，不降级为 mock。
