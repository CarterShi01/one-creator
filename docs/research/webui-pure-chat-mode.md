> ⚠️ **历史调研档(去锚定,无权威)。** 一次性调研/落地记录/被取代的旧设计;系统现状以 docs/design/ 为准。

# WebUI 纯聊天(pure-chat)维度 — 落地记录

在 hermes-webui 聊天框加一个**正交第 4 维度「对话模式」**:默认 `agent`(走 Hermes 大脑+工具),
选 `pure-chat` 则**绕过大脑**、直连计量 router 流式 chat,只带本会话历史 —— 满足"日常纯 ChatGPT 式聊天"
而不必把整个 agent 转起来。

## 合法性底线(务必守住)
pure-chat 走的是 **计量 API key + OpenAI 兼容 router(cli-proxy-api:8317)**,= 业界 wrapper 合法的那一类。
**绝不可把 `HERMES_WEBUI_PURE_CHAT_*` 指向订阅 OAuth token** —— 那就是封号的 shim 模式。
合法与否看「凭证+客户端」,不看"纯聊天"。详见记忆 `oauth-haiku-shim-caused-account-ban`。

## 设计要点
- **正交、置首**:`chat_mode` chip 排在 composer 第一个,默认 `agent`,只有选中 `pure-chat` 才切;与 Profile/Workspace/Model 互不影响(可"gpt-4o + 纯聊天")。
- **带本窗口历史(choice a)**:gateway 模式靠网关服务端 session 续上下文;router **无状态**,所以 pure-chat worker **自己**把 `s.context_messages` 拼进 `messages[]`(裁剪到最近 N 条,默认 30)。多轮像 ChatGPT,但**只记本对话**,不带大脑记忆/SOUL/notebook/工具。
- **成本**:多轮重发历史,token 随对话变长;`HERMES_WEBUI_PURE_CHAT_HISTORY_LIMIT` 控上限。
- **干净**:默认不注入 system prompt(可用 `HERMES_WEBUI_PURE_CHAT_SYSTEM` 设一句)。

## 改了哪些文件(vendored,经 overlay/rebuild 生效)
> `vendor/hermes-webui` 在 one-creator 里是 gitignored 的独立 checkout;改动留在其工作树,`scripts/up.sh`
> 主体已经进入当前 pinned WebUI HEAD；仍需重放的 4 行 callsite overlay 在
> [`hermes/build/webui/patches/0001-pure-chat-wire-callsites.patch`](../../hermes/build/webui/patches/0001-pure-chat-wire-callsites.patch)。

| 文件 | 改动 |
|---|---|
| `api/pure_chat.py`(**新增**) | `_run_pure_chat_streaming` worker:克隆 gateway 流式/SSE/落库契约,去掉大脑 prefill,端点指 8317,自拼本会话历史 |
| `api/routes.py` | import worker;`_normalize_chat_mode()`;`_start_chat_stream_for_session(..., chat_mode)` 加第 3 分支;`_handle_chat_start` 读 `body.chat_mode` 并透传两处调用点 |
| `static/index.html` | composer **第一个** chip:`chatModeChip` |
| `static/ui.js` | `getChatMode/toggleChatMode/renderChatModeChip` + localStorage(`hermes-webui-chat-mode`)+ 初始渲染 |
| `static/messages.js` | `/api/chat/start` body 加 `chat_mode` |
| `docker-compose.yml` | webui 服务加 `HERMES_WEBUI_PURE_CHAT_BASE_URL/API_KEY/HISTORY_LIMIT` |

## 配置(env)
| env | 默认 | 说明 |
|---|---|---|
| `HERMES_WEBUI_PURE_CHAT_BASE_URL` | `http://cli-proxy-api:8317` | **只能是计量 router**,不可订阅 token |
| `HERMES_WEBUI_PURE_CHAT_API_KEY` | `local-router-key` | router 的计量 key |
| `HERMES_WEBUI_PURE_CHAT_HISTORY_LIMIT` | `30` | 每轮携带的最多历史消息条数 |
| `HERMES_WEBUI_PURE_CHAT_SYSTEM` | (空) | 可选的简短 system prompt |

## 部署 / 验证
1. rebuild + 起 webui(base 从 vendor 重建):`scripts/up.sh`(或 `docker compose build hermes-webui && docker compose up -d hermes-webui`)。
2. 打开 webui,composer 第一个 chip 应显示「脑」;点一下变「纯聊天」(绿色高亮)。
3. 选「纯聊天」发一句 → 应秒回、**无工具调用/无大脑记忆**;连发多轮验证它记得上文。
4. 切回「脑」→ 恢复 agentic(默认)。
5. 反验底线:`docker exec oc-hermes-webui env | grep PURE_CHAT` 确认指向 8317、非订阅 token。

## 已知限制(v1)
- 仅 `/api/chat/start` 主路径接了 `chat_mode`;**regenerate/continue/steer 等旁路默认回落 agent**。
- `runtime_adapter` 的 **runner** 路径不支持 pure-chat(回落 agent);legacy adapter 与默认路径支持。
- 同一会话混用两种模式时,pure-chat 会把之前 agent 轮也当历史发出(可接受)。
- B 方案(纯聊天走 Max 订阅经 `claude -p` 官方二进制)未做,留待以后。

## webui 降为仪表盘(ADR 0020,P3,分期)
ADR 0020 把主交互翻到手(CC)上,**webui 降为仪表盘 + 审批屏**:默认视图应从 chat 切到
**看板 + DAG 依赖图 + block/审批队列**(看 plan_commit 落的卡、审升级门),roster/skill/memory 面板辅助;
chat 保留但降级,pure-chat(本页)即其兜底。**此项分期**:默认视图调整 + DAG 视图随上游 kanban
dep-graph PR(记忆 `kanban-dep-graph-pr-pending`)落地;webui fork 改动走 `oc-deploy` 分支(记忆
`webui-fork-branch-topology`)。代码未落本支,先以文档 + ADR 0020 记录方向。
