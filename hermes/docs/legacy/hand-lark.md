---
doc: runbook
title: "历史：Lark / 飞书外部工具经 AgentGatewayChannel 使用"
status: superseded
summary: "记录已退出 Core 的 Information Officer 专用 Lark MCP binding；不得作为当前部署手册。"
last_reconciled: "2026-11-06"
---

# Lark / 飞书外部工具

> 本文记录旧链路。`team/info-interaction-officer` Profile 已随 Hermes 迁出 Core，Core 不再声明
> `lark` binding，也不把该 leaf 暴露为 Information Officer 的 typed Tool。外部 MCP runtime
> 的最终退出将在后续瘦身波次处理；在此之前保留容器不等于保留这条产品调用链。

飞书能力使用官方 `@larksuiteoapi/lark-mcp@0.5.1`。它是一个私有 leaf，不是 Hand 直接连接的
MCP。旧产品链路为：

```text
Hand → OC Contexture MCP → team/info-interaction-officer typed Tool
     → AgentGatewayChannel → /bindings/lark → lark-mcp
```

`lark-mcp` 只承载 Agent 主动操作飞书的 B 面（IM、文档、日历、多维表格等工具）。飞书消息入站、
原线程回复和可靠 Outbox 属于 Information 的 A 面：LangBot 长连接把传输信封交给 Information，
`FeishuInformationDispatcher` 消费 Outbox。不要把 A 面改回 Hand 直连或让 `lark-mcp` 代替它。

## 旧组成

- leaf：`substrate/tool_access/providers/lark/compose.yaml`，容器 `oc-lark-mcp`。固定的 0.5.1
  镜像包含一处可审计兼容补丁：Streamable HTTP 请求未携带 Bearer 时，保留进程级
  `USER_ACCESS_TOKEN`；否则上游会用 `undefined` 覆盖该环境变量。
- Team binding：`info-interaction-officer` 拥有 `lark` 的 24 个冻结 typed Tools。
- 路由：`substrate/tool_access/gateway/targets.yaml` 的 `lark` target，由生成器产生
  `/bindings/lark` 单 target 路由和逐工具授权。该 target 必须在转发前移除
  `Authorization`：它只用于 OC App → Agentgateway 的认证，而 lark-mcp 会把任何透传的 Bearer
  误认成逐请求 `user_access_token`，进而覆盖 leaf 的 `USER_ACCESS_TOKEN`。
- 运行连接：OC App 只维护一个 `AgentGatewayChannel`；System → Connections → External Tools
  显示声明合同与运行时合同是否一致。
- 凭据：根 `.env` 的 `LARK_APP_ID`、`LARK_APP_SECRET`、`LARK_USER_TOKEN` 和
  `LARK_USER_REFRESH`。Compose 映射到 lark-mcp 原生 `APP_ID`、`APP_SECRET`、
  `USER_ACCESS_TOKEN` 环境变量。Secret 和用户 token 不得出现在容器启动参数。
- 状态：`lark-data` volume 保留官方客户端的本地状态；它不是 Hand 配置，也不向 Hand 分发凭据。

## 变更与部署

刷新官方合同只在显式 onboarding/升级时执行：

```bash
CONTEXTURE_SRC=$(find .gen/build-sources -maxdepth 1 -type d -name 'contexture-*' | head -n1)
PYTHONPATH="$CONTEXTURE_SRC:." \
  .venv/bin/python tools/team/sync_mcp_contract.py --sync \
  --binding-id lark --url http://127.0.0.1:3001/mcp

PYTHONPATH="$CONTEXTURE_SRC:." \
  .venv/bin/python tools/architecture/generate_gateway_config.py \
  --out substrate/tool_access/gateway/config.yaml
```

必须评审工具增删与 schema 变化，再一起部署 leaf、agentgateway 和 OC App。不得把 upstream URL
写回 Hand 配置。

轮换 App Secret 后，从飞书开放平台取得新值，安全写入根 `.env`，随后强制重建 leaf：

```bash
docker compose --project-name one-creator --project-directory . --env-file .env \
  -f ops/compose/stack.yml up -d --no-deps --force-recreate lark-mcp
```

`docker inspect oc-lark-mcp` 的 `Config.Cmd` 不应包含 `-s`、`--app-secret`、`-u` 或
`--user-access-token`。

## 用户令牌续期

日历等用户身份 API 需要 `user_access_token`。`LARK_USER_REFRESH` 有效时，每小时运行：

```bash
25 * * * * /home/claude-user/workspace/one-creator/substrate/tool_access/providers/lark/lark-refresh.sh >> /tmp/lark-refresh.log 2>&1
```

脚本通过 stdin 发送刷新请求，不把 Secret、refresh token 或新 token 放入 argv/日志；成功后原子
更新 `.env` 并强制重建 leaf。若返回 `20037`，说明 refresh token 已过期，必须重新做一次用户 OAuth；
在重新授权并验证续期前，不能把一次成功的当前 access token 当成长久在线证据。

## 验证门

验收必须同时满足：

1. leaf 完成 MCP initialize/tools/list，固定为 24 个已评审工具；
2. `/bindings/lark` 经 AgentGateway Bearer 可见同一合同；
3. System External Tools 显示 `lark` 为 `ready`，declared/observed 均为 24；
4. 从 OC Contexture ref 调用一次 tenant 身份只读工具，例如
   `team/info-interaction-officer/im_v1_chat_list`；
5. 从同一路径调用一次用户身份只读工具，例如
   `calendar_v4_calendar_primary(useUAT=true)`；
6. 刷新 token 后重建 leaf，再重复 4–5，证明不是短期 access token 偶然有效；
7. A 面另做真实飞书群消息 → Information → 同线程 Outbox 回复验证，不拿 B 面调用冒充。

任何工具合同 drift、网关不可达、用户 token 过期或 A 面未回到原线程，都应保持未验收。
