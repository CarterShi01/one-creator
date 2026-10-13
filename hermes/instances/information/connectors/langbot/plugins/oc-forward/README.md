# oc-forward — OC 入站感知哑管(LangBot 插件)

Information Hermes 的飞书传输哑管。它把飞书事件交给 Information Hermes 的 inbound gateway，
并 `prevent_default()` 抑制 LangBot 回复。连接器不调用 OC App，也不运行 LLM。

## 它做什么(只做这点)
- 监听 `GroupMessageReceived`(+ 可选 `PersonMessageReceived`)。
- 抽消息文本 + 链接;按 `group_id` 过滤到目标群(MongoAI 群);空/过短且无链接则跳过。
- 向 Information Hermes `POST /information/inbound` 写传输信封；Hermes 先持久化再启动 Officer Run。
- `event_context.prevent_default()` —— 不回话,不进 LLM。

## 它不做什么(哑管纪律,ADR 0042)
- 不调 LLM、不当 Agent、不创建 Information Event。事件由 InfoInteractionOfficer 经 OC MCP 创建。
- 不开 LangBot 的 box 沙箱/pipeline LLM。

## 配置(LangBot WebUI → 插件配置)
| 项 | 默认 | 说明 |
|---|---|---|
| `information_url` | `http://information-hermes:8646` | Information Hermes 内网入口 |
| `group_id` | `''` | 只收该飞书群 chat_id(MongoAI 群=`oc_e40b25ffbbf3095c54c91dd5af20c4c7`);部署时由 `/run/secrets/oc_lark_group` 注入 |
| `min_text_length` | 4 | 无链接且短于此则跳过 |
| `enable_private` | false | 私聊也转发 |

## 装法
LangBot 插件目录挂 / 复制本目录,WebUI 启用并填配置;或 `lbp` CLI 安装。bot 的 pipeline 不绑 LLM。
Linux 插件子进程不会继承 runtime 环境变量。API key 由 Compose secret
`/run/secrets/oc_information_hermes_key` 注入，不进入插件配置或命令行。
