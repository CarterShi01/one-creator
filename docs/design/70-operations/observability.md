---
doc: design
title: "可观测性与故障诊断"
status: current
summary: "存活、原生就绪、账户完成、派发可达、业务完成和发布验收分别给证据；请求读收据，缺失或过时信号不推断为健康。"
canon_ref: operations
last_reconciled: "2026-11-12"
owns: [observability]
---

# 可观测性与故障诊断

术语：[Host](../glossary.md#host)、[Telemetry](../glossary.md#telemetry)、
[projection](../glossary.md#projection)、[Task Lease](../glossary.md#task-lease)、
[principal](../glossary.md#principal)、[authority](../glossary.md#authority)。

## 1. 每盏灯只回答自己的问题

| 信号 | 真正含义 | 不是 |
|---|---|---|
| `/health/live` | Service Host 能返回响应，无业务模块调用 | SQL/正文可用、账户完成、模型可执行 |
| 原生 status `live` | supervisor 身份/进程存在 | 所有子进程业务正确 |
| 原生 status `ready` | supervisor 记录的 ready phase | 当前真人已登录或任意任务已验收 |
| `ownerReady` | first-boot 的账户完成回执 | 所有设备/Agent 已授权 |
| `/v1/server-info` compatibility | 客户端 API contract 可兼容 | 供应商凭据、数据完整性 |
| Work presence / reachability | 最近调用和登记探测得到响应 | 模型已正确产出或无人值守整链通过 |
| Task done / lease succeeded | Work 的业务完成判定 | 文件备份完成、外部消息送达 |
| 备份/发布 receipt | 其 manifest、bytes 或指定验证阶段成功 | 全部用户已恢复或真人安装通过 |

原生 default 回环 `8787`、core `8932`、Architecture `8933` 和公网 edge `443`
有不同责任，探测一个不能代替其他入口。证书文件状态与公网 TLS 链也不是同一证明。

## 2. 收据读取与新鲜度

Operations projection 只读取 declarations 和运维状态目录的 `health.json`；
缺失/格式错误转 unknown，保留 observed_at，不在 HTTP 请求执行 Doctor。
它不自动给所有信号套同一 TTL，也不能把任意旧收据当实时现场。

Storage Health 有独立默认 6 小时最大年龄，使用有界数值/布尔指标避免正文或私密字符串进入投影。
缺失、陈旧和 unavailable 各自表达；restore drill 和 derived index 没有可靠统一信号时保持 unavailable。
Resident reported adapter 按自己的 TTL 给出 fresh/stale/unknown，
未来时间或无效时间为 unknown，不据 stale 判定外部对象不存在。
官方 Home 的实例心跳超时只表示官方记录的信号过期，不等于私有机器上进程一定停止。

## 3. 故障定位顺序

1. 确认目标：本机实例、远程实例、core 环境、官方身份或 Agent 本机驱动。
2. 读对应 status/日志与时间，区分 installed/live/ready/ownerReady。
3. 确认 origin、API contract、credential kind 和授权范围；401 不直接等同网络坏。
4. 检查 SQL 激活/版本、内容 readiness、磁盘、回环端口；不要在诊断时重新初始化有数据的根。
5. 对无人值守任务检查分配、unattended 机器/Agent 限制、presence、租约、
   人工问题/控制修订和 Autopilot 本机引擎。会话 idle 不等于完成。
6. 最后按所属恢复/修复命令显式操作；把执行前后证据与失败边界分开。

core Doctor 默认写健康回执并发布/解决 Message 条件，即便 `--no-alert` 也不是严格只读。
原生 doctor 不提供对整个供应商现场的深检；脚本 exit 0 也不是发行用户旅程验收。

## 4. 客户端本机诊断

当前桌面客户端没有持久化操作日志、请求号追踪或诊断包上传。连接界面只保留最近一次原生
`status` / `doctor` 操作返回的结构化结果，并在错误提示或「诊断信息」折叠区允许用户主动复制。
这些信息仍受原生 facade 的有界响应合同约束；它不读取业务正文，也不等于一份跨进程审计日志。

设备凭据留在 Electron 主进程。Renderer 只能通过 preload 暴露的窄 IPC 调用原生操作和受控 API
代理，不能直接取得凭据。主进程对 action、输入和调用来源做校验；原生 facade 对状态、检查、启动、
停止和连接分别返回明确结果。设置页的复制动作不会自动上传，也没有后台遥测可供服务端推断客户端健康。

共享请求层生成 `X-Request-ID`，原生代理校验、透传并回传它；主进程记录完整代理调用的状态与耗时。
Service Host 在认证与路由之前绑定请求号，向响应写回同一编号，并用 `oc.http.requests` 记录
请求号、状态和耗时。缺少、重复或非法编号由服务端重新生成；上下文能跨协程/线程传递，
`InvocationContext` 未显式指定编号时读取当前请求，退出请求后不残留。
跨 `await` 的显式操作链使用 `ApiClient.forOperation()` 保留原操作号，不借用后来点击的上下文。
业务写入统一经 `useOperationMutation`：在用户调用时捕获操作号，而不是等 mutation 的异步函数开始后再猜；
回执后的查询失效继承同一作用域。跨多次读取的视图在入口取得独立 `operationReader`，
异步回调后再发起其他操作时使用其 `run`。查询首次加载继承对应导航，后台重取不复用已经消费的导航号。
原生所有请求、登录和运行时 IPC 显式携带并校验操作号，主进程不再维护“最后一次点击”的窗口映射。

代码锚点：`frontend/workspace/src/platform/diagnostics.ts:1`、
`frontend/client/host/lib/diagnostics.cjs:1`、
`frontend/client/host/lib/diagnostic-request.cjs:1`、
`frontend/workspace/src/app/chrome/DiagnosticsPanel.tsx:1`、
`oc_app/platform/http/diagnostics.py:1`。
验证边界：`frontend/client/host/tests/diagnostics.test.cjs`、
`frontend/client/host/ui-tests/diagnostics.spec.cjs`、
`frontend/client/ui-contract/diagnostics.spec.ts`、
`frontend/workspace/tests/app/diagnostics.test.mjs`、
`frontend/workspace/tests/app/operation-context.test.mjs`、
`frontend/client/ui-contract/operation-logging.spec.ts`、
`oc_app/tests/test_http_diagnostics.py`；这些本地测试不代替签名发布和生产部署验收。

## 5. 发布和验收观察

签名候选、静态站点、公开获取、deterministic native 流程和 interactive native
各自绑定 source SHA、version、origin、artifact digest/run identity。
fixture、测试模式和浏览器自动化不能当普通用户手工完成 OS 安全提示、登录和日常工作的证据。
本次只核验源码/manifest/workflow 与文档门，没有生产健康、签名产物或真人验收回执。

代码锚点：`oc_app/hosts/service/health.py:1`、`deployment/native/control.py:1`、
`oc_app/modules/operations/adapters/health_projection.py:1`、
`storage/health.py:1`、`oc_app/modules/resident/adapters/reported.py:1`、
`oc_app/modules/work/policies/task_lease.py:1`、
`official/identity/src/home/service.ts:1`、
`frontend/client/host/lib/interactive-acceptance.cjs:1`。
