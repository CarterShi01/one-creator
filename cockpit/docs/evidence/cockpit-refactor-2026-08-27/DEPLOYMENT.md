# Cockpit 生产部署与真实全链路证据

执行时间：2026-08-27（Asia/Shanghai）

## 发布结果

- 发布提交：`262b04c01a5b78e501a9cc4e0c42e5e05c156862`
- 公网入口：`https://oc.enjoyapier.cloud`
- MCP 入口：`https://mcp.enjoyapier.cloud/mcp`
- 核心唯一入口：Tailnet `:8932` 的 `oc-app`
- 离线门禁收据：`.oc/verification/20260827T052055Z-offline/receipt.json`
- 公网前端主 bundle：`assets/index-DP-T1dOL.js`

核心 `/health/live`、`/admission`、`/oc`、鉴权 REST、Hermes Cockpit、北京
Panel/Gateway、本地 smoke 与公网 smoke 均通过。北京机当前保留部署专用
`docker-compose.override.yml`，Panel 与 Gateway 共用一个 Tailscale sidecar；功能链路已验证，
与仓库默认的双 sidecar 最小权限拓扑差异仍需单独安排安全收敛。

## 真实链路

已验证 Browser → 公网 nginx/static → 北京 Panel → Tailscale → 核心 OC App →
生产 Storage/Kanboard：

- 匿名 Chromium：登录表单可见、主导航不可见、`bypass=false`。
- Owner `carter` 真实登录：HTTP 200，浏览器渲染八个主导航入口。
- 页面 REST：`overview`、`work`、`space`、`automation`、`knowledge`、`desk`、
  `system/status`、`create/options`、`actions`、`hands`、`sessions` 均为 200。
- 公网 MCP：只暴露四个 Contexture 网关工具；认证 discovery 成功，匿名 POST 为 401。
- WorkItem 写闭环：`wi_4466baccae7651e7ae6a9f60897b0e82` 创建为 active，绑定 1 张
  Card，revision `2 → 3 → 4`，更新后重新读取一致，最终取消并再次读取为 canceled。
- 校正验收脚本响应结构时创建的 `wi_79cbf567036a5683b36b11bbd6eebc9f` 也已取消，
  最终 revision 3，无 active 测试项遗留。

## 模型执行臂：被外部凭据阻塞

为覆盖 Browser → Panel → OC App Agent Run → Hermes → Router → 计量模型 → SSE 回传，
额外执行了真实低成本 Run。控制链路均能创建 run、进入 running 并收到终态 SSE，但模型臂未能完成：

- `run_afd5065a71ae40979928b9d23df22648`：Router 没有 `brain-model` 可用 provider。
- 已把 `oc-cockpit` 声明和生产 profile 对齐到 Router 公布的 `tc-code`。
- `run_658e67188e1141bd8cdbf85431ec2036`：发现 Compose 未把 Router client key 传入
  Hermes；已增加显式 `HERMES_MODEL_API_KEY` 白名单并重建容器，容器侧 key 与 Router 匹配。
- `run_b43838728cd34184bf7c036480ed1c4e`：到达腾讯 provider 后返回
  `auth_unavailable`。绕过 Router 的直接探针确认腾讯 key 返回 401 `not authorized`，OpenAI key
  返回 401 `invalid_api_key`，Anthropic key 为空。

因此，Cockpit 部署、认证、数据、MCP、写入和 Agent 控制/SSE 链路已真实验证；“模型返回答案”
这一终段尚未通过，必须由创始人补充一把允许无人值守的有效计量 API key 后重跑，不能宣称模型全链绿。
严格 Storage Doctor 的 Provider 检查只验证本地配置/恢复性，不探测外部计量凭据有效性。

## 退场与恢复证据

- 已精确移除 `oc-private-edge`、`oc-cockpit-backend`、`oc-account-api`、
  `oc-runner-relay`、`oc-distribution`，未加 `-v`，旧卷保留。
- 旧端口 `8941/8948/8950/8970` 无监听；`100.80.85.62:8932` 为唯一 facade。
- 不注入临时 shell 变量再次运行 `docker compose up -d oc-app`，服务保持健康，证明配置可重启。
- 测试后 durable Git 已推送并远端验证到
  `79490b552d180bfd25bed0b51a5b554225b5eb54`。
- 严格 Storage Doctor：`ok=true`、`errors=[]`、`warnings=[]`；Desk 与 Provider snapshot
  均为 verified；模型配置修正后的 Provider snapshot 位于
  `cockpit-release/20260827T055325Z/provider-hermes`。

## 已知性能项

同一生产会话的实测响应：`work` 约 31.2 秒 / 553 KB，`space` 约 3.1 秒，
`system/status` 约 1.3 秒。功能和数据链路正确，但 `work` 的冷加载体积与延迟会导致自动化浏览器
在较短超时下偶发失败，应另行做分页、裁剪或增量加载，不能把它写成部署失败，也不能宣称性能全绿。
