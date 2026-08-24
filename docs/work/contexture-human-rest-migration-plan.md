---
doc: plan
title: Contexture human REST surface and one-creator final cutover
status: done
owner: architect
workitem_ref: workitem://one-creator/wi_contexture-human-rest
harvest: ["design: human REST and MCP share the OC App application runtime"]
date: 2026-08-23
---

# Contexture 人机双暴露面与 one-creator 最终迁移计划

## 1. 目标与结论

Contexture 的 Role/Tool 是唯一应用能力模型。Agent 通过 MCP 调用，人通过 Cockpit 的显式 REST
路由调用；两条协议路线在框架入口处分开，在 `ApplicationRuntime.invoke()` 汇合。授权、参数校验、
Channel 注入、业务用例、Repository 和异常语义只实现一次。

```text
Agent -> MCP Surface -----+
                          +-> ApplicationRuntime -> Role/Tool -> Use Case -> Repository
Human -> Cockpit -> REST -+
```

REST 不是自动公开全部 Tool 的 RPC 镜像。宿主用 `Route(method, path, role, tool)` 明确选择人的看板所需
能力；未列出的 Tool 不存在 HTTP 路由。身份由宿主认证回调转换成 Contexture `Principal`，再由同一运行时
绑定到请求作用域。

## 2. 框架改造

Contexture v0.7.0 提供：

- `ApplicationRuntime`：MCP 与 REST 共用的调用内核；
- `RestSurface` 与显式 `Route`：ASGI、JSON/query/path 参数绑定、body 上限、problem+json；
- 宿主认证回调：HTTP 凭据只在宿主解释，框架只接收 `Principal`；
- ASGI lifespan 与统一错误边界；
- MCP 的 Tool/Resource Surface 改为调用同一个 Runtime，不再各自重建执行逻辑。

框架提交：Contexture `96f1cfb feat(web): add shared REST controller surface`。

## 3. one-creator 落地

Cockpit Backend 编译 `oc_app.app` 一次，并明确发布 44 条 REST 路由，覆盖 WorkItem、Project、
Goal/Area、Receipt、Notebook、Memory、Team Draft、Card 控制、Conversation、Schedule、Desk、
Project Intent 与 Activity。`/v1/snapshot` 和 Card detail 是
Cockpit 专属读模型，留在宿主侧；它们不是业务命令，也不进入 MCP。

运行拓扑：

- `oc-app:8940`：Contexture MCP，供 Agent；
- `oc-cockpit-backend:8948`：私有 REST + Cockpit read model，供 Panel；
- `distribution:8950`：安装包、bootstrap、admission；
- Cockpit Gateway 只反代 `/mcp` 到 OC App，`/oc`、`/bundle` 到 Distribution；
- Panel 不再调用 MCP，也不再持有通用 Tool 代理。

Card `complete`/`block` 补进 WorkExecution Role，并继续使用 run-id/lease fencing；Memory 补进只读
Tool。它们先成为 OC App 能力，再被 Cockpit REST 选择，不在 Cockpit 复制业务实现。

## 4. 最终切换与删除

切换顺序：

1. 框架 Runtime/REST 先发布并通过框架测试；
2. Cockpit Backend/Panel/Gateway 改走新端点并通过契约构建；
3. 定时脚本改为调用 OC App MCP，通知改用 `infra.notifications`；
4. Compose、Infra 声明、发布脚本切到 OC App/Cockpit Backend/Distribution；
5. 删除 `brain-mcp/`、旧 `domain/`、一次性业务迁移器、Bridge/Differential 测试；
6. 用最终架构门禁确认不存在退役根或生产依赖。

Provider Home 是外部执行器原生状态，仍保留独立 Storage 迁移/备份工具；业务数据迁移器在 cutover 完成
后删除，避免被误当成长期双写或回退路线。

## 5. 验收

合入前必须通过：

```bash
uv run contexture check
uv run python tools/verification/agent_interface_gate.py offline
bash storage/storage-ops/run-selftests.sh
uv run python -m cockpit.backend.selftest_snapshot
npm --prefix cockpit/panel run build
npm --prefix cockpit/gateway run build
npm --prefix cockpit/gateway run smoke
docker compose config --no-interpolate
uv run python tools/migration/check_final_architecture_readiness.py --strict
```

线上发布另需真实 token、Storage activation 与目标机器权限，因此不在源码提交中伪造“已部署”证据。
回滚只允许回滚部署版本；不会恢复 `brain-mcp` 双权威。若新 REST 暴露面有问题，先撤下对应 `Route`，
Agent MCP 路线和底层业务权威保持不变。
