# Agent Chat parity matrix

更新时间：2026-08-13。权威目标见
[`docs/design/cockpit-operations-hermes-backend.md`](../../docs/design/cockpit-operations-hermes-backend.md)。

这张表是 Action Tab 与 Hermes WebUI/Gateway 的实施账本。Cockpit 可以有自己的视觉样式，
但不能把 Gateway 已经表达的 run 语义压扁或另造一套语义。

状态含义：`done` 已有并有验收；`adapter` 当前 Gateway/relay 尚无足够契约，
必须先补 adapter，不能在浏览器私自模拟。

| 能力 | Hermes WebUI / runtime 事实 | 合并前 Action Tab | 本轮目标 | 验收入口 |
|---|---|---|---|---|
| token/reasoning/progress | SSE 增量与完整 reasoning | done | 保持 | relay selftest + web build |
| tool lifecycle | started/updated/completed，按 call id 合并 | done | 参数非字符串时仍保真展示 | reducer fixture |
| approval | WebUI 显示 command/description/pattern keys；当前按钮 once/session/always/deny | 只保留 summary，三层裁掉 always | done：事件 choices 原样显示并回传；展示受信任字段；失败可重试 | reducer + panel + brain selftest |
| clarification | `question + choices_offered`，N 个选项、Other、自由输入 | 只剩 question + textarea | done：完整选项卡、Other、自由输入、input mode 保真 | reducer + browser E2E + adapter tests |
| pending ownership | WebUI 按 session 保存 approval/clarify | 只有当前组件内的一轮 | done：run/session 绑定；切换后从事件 journal 重放恢复 | session E2E |
| cursor/replay | 至少一次投递，cursor 续传 | seq 去重已有；`onerror` 错误地关闭且不再重连 | done：Brain 单消费者 journal + 浏览器带最新 cursor 自动重连 | relay + browser E2E |
| terminal | transport 断开不等于 run terminal | relay error 与 run error 已分开 | 保持并覆盖 cancelled/failed/completed/expired | relay selftest |
| composer control | send/stop/queue/interrupt/steer | send/stop/steer | done：原生 steer + 同 agent follow-up queue；stop 走 stop endpoint | component + adapter tests |
| draft protection | pending clarify 时保留 composer 草稿 | 组件重挂会丢 | done：按 session 存浏览器草稿，pending 时锁定主 composer | component E2E |
| session/history | WebUI 持久 session 和跨 session run | OC 已有 session 索引，但 AgentChat 未接线 | done：start 传 session id、保存 turn/run 指针、打开会话重放最近 run | session E2E |
| title/usage | title 与 metering/usage 事件 | relay 接收后 reducer 静默丢弃 | done：折叠并展示 | reducer fixture |
| Markdown/code/copy | WebUI 完整 Markdown/code renderer 与复制 | 安全纯文本 | done：安全 React renderer、不执行 HTML；提供全文复制 | component E2E |
| completion notification | 后台 session 完成提示 | 无 | done：页面后台且已授权时使用浏览器 Notification | component inspection |
| attachments/media | WebUI upload + multipart content | start contract 无上传引用 | adapter：先补 Gateway upload/reference contract，再接 relay/UI | contract backlog |
| model/workspace/toolsets | WebUI 使用 runtime options；Gateway `/v1/runs` 已校验并绑定可用的绝对 workspace | 当前固定 backend 只显示固定 workspace/toolset；身份与运行配置字段按 ADR 0088 禁止浏览器自由字符串 | done（固定 backend）：显示构建期固定值且不伪装可切换；未来若开放选择，model/profile/toolset 必须来自受信 options/构建期闭集 | Gateway workspace tests + boundary selftest |
| voice | 浏览器录音/转写 | 无 | adapter：需要正式 upload/transcription contract | contract backlog |
| retry/regenerate | WebUI 可重试 turn | 只有重新手输 | done：对已存问题一键发起新 run，不复用已终结 run | session E2E |

## 固定样例

实现与测试至少覆盖下列 Gateway 事件 payload；字段均来自现有 WebUI/Gateway 适配语义，
不是从 agent 正文反解析：

```json
{"type":"approval.requested","payload":{"approval_id":"ap_1","description":"Run command","command":"oc cron create ...","pattern_keys":["oc cron *"],"choices":["once","session","always","deny"]}}
{"type":"clarify.requested","payload":{"clarify_id":"cq_1","question":"使用哪个时区？","choices_offered":["Asia/Shanghai","UTC"],"input_mode":"single"}}
{"type":"title.updated","payload":{"title":"创建日报 Cron"}}
{"type":"usage.final","payload":{"input_tokens":120,"output_tokens":45,"total_tokens":165}}
```

约束：事件 `choices` 不存在时只能使用兼容默认值；事件明确给出 `choices` 时，一个也不能自行增加或删减。
用户回传的 approval choice 必须是安全 token；最终语义仍由拥有 pending approval 的 Gateway 校验。
