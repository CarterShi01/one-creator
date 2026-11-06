# `lark/` — 飞书(C 类·已接)

`Dockerfile` 对固定版本 `@larksuiteoapi/lark-mcp@0.5.1` 应用一处精确、构建时 fail-closed 的
Streamable HTTP 兼容补丁：没有逐请求 Bearer 时回退到 `USER_ACCESS_TOKEN`。Agentgateway 的
`lark` target 同时移除只属于网关入口认证的 `Authorization`，避免它覆盖真实用户令牌。

- **类型**:MCP(HTTP 常驻服务,**用户身份** OAuth + 持久令牌)
- **被哪个 role 用**:chief-of-staff · cto · support · all
- **场景举例**:日报推飞书群;读飞书文档/wiki 当上下文;建日程;写多维表格。
- **状态**:✅已接 · **成本**:OSS 免费(自托管)
> 退出 Core 的旧链路记录见 [`../../../../hermes/docs/legacy/hand-lark.md`](../../../../hermes/docs/legacy/hand-lark.md)；它不是当前 Core runbook。凭证 gotcha 见记忆 lark-mcp-hand-wired。
