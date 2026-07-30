# panel — Cockpit 面板服务

ADR-0064 定的**一机两服务**里的第一个(另一个是 `gateway/`)。两者**同仓平级、互不 import**,
只共用 `contract/`(read-model 与意图契约)与 `shared/`(准入)。

分法是**按受众**:`panel` 服务创始人及显式授权合作伙伴的浏览器,`gateway` 服务任意机器上的手。
名字就是这条轴——**旧名 `api` 只说了自己是什么、没说服务谁**,2026-07-26 改正。

## 它是什么 / 不是什么

- **是**:面板的取数、Semantic 检索与 scoped Function Orchestrator。本地组装一份 Catalog，按认证
  principal、当前页面/对象和意图编译 Tool Manifest；经专用 Brain Bot Surface 执行业务工具，Web 执行 UI Effect。
  隧道断了就 **503**—— 不再有 bus 兜底(ADR 0072 终态):陈数据对一台做决策的面板比报错危险。
- **不是**:真相源或第二个 Task 系统。模型选择工具但不能授予权限；目标 validator/authority 与 Receipt
  继续由 Brain 和五域真相源负责(ADR 0079)。

零运行时依赖(只用 `node:` 内置)。这台是公网机,少一个包就少一片供应链攻击面。

## 接口(brief §8)

| | | |
|---|---|---|
| `GET /api/cockpit` | → `CockpitSnapshot` | 经隧道向私域要;`?refresh=1` 跳过 60s 缓存 |
| `POST /api/bot/runs` | `{question, context, intent}` → `BotRunView` | 创建 Panel-owned native Function Calling run |
| `GET /api/bot/runs/:id/events` | SSE `BotRunView` | owner-scoped 进度流 |
| `POST .../:id/observations` | Web Effect 结果 → `BotRunView` | 将真实页面 Observation 回灌模型 |
| `POST .../:id/decisions` | approve/reject → `BotRunView` | 对冻结的 preview ToolCall 作决定 |
| `DELETE /api/bot/runs/:id` | → canceled `BotRunView` | 取消活动 run |
| `POST /api/work-items` | typed form → Brain Task receipt | 确定性 WorkItem 表单入口 |
| `POST /api/projects` | typed form → Project receipt | create-only Project 表单入口 |
| `POST /api/intent` | `{target, op, slug, content, …}` → `{id, state:"applied", result}` | 收 memory/team/project;经隧道即时生效,私域拒绝则 422 透传理由 |
| `POST /api/records/retry` | 签名绑定的 pending Record → audit | 只重试原 metadata payload |
| `GET /api/health` | 探活,免准入 | 供 doctor / nginx 用 |
| `GET /api/me` | → `{login_required, authed, user, principal}` | 免准入;partner scope 不回浏览器 |
| `POST /api/login` | `{user, password}` → `Set-Cookie: oc_session` | 失败节流:同一来源 5 分钟 8 次 |
| `POST /api/logout` | → 清 cookie | |
| 其余 `POST /api/*` | → 501；其它路径 404 | 不保留旧 ask/compile 双栈 |

## 准入:两条腿

**人走登录会话(cookie),机器走准入 token(Bearer)** —— 并列,谁通过都放行。

分开不是洁癖:token 注定要被写进配置文件、被 curl 带在命令行里;而面板的受众是一个人和一个浏览器。
硬把人塞进机器的锁里,结果一定是那串 token 被存进 localStorage —— 那时它两头不靠。

会话是 **HMAC 签名的 HttpOnly cookie**,服务端**不存会话表**(`session.ts`):不存就没有表可被读走,
重启也不用考虑持久化。代价是单个会话无法定点吊销;**全部吊销 = 改密码**(默认签名密钥由密码派生)
或改 `OC_SESSION_SECRET`,即时生效。

⚠️ **"一把锁都没配"才是开发模式**。只开登录、不发 token 是合法部署(`config.guardedElsewhere`
会阻止 `shared/admission.ts` 因为 token 清单为空而退回不设防)。

密码是**可爆破**的凭据,这是 token 没有的弱点,所以 `/api/login` 自带失败节流。它只数**失败**、成功即清零,
且**不设全局上限** —— 全局闸会让攻击者拿注定失败的请求把创始人锁在门外(限流器反过来成了 DoS 面)。

## 配置(全部经环境变量,密钥不进仓库)

| 变量 | 默认 | 说明 |
|---|---|---|
| `OC_PANEL_HOST` | `127.0.0.1` | 本地只绑 loopback;生产 compose 显式设 `0.0.0.0` |
| `OC_PANEL_PORT` | `8787` | |
| `OC_PANEL_BRAIN_URL` | 空 | Compose 外部配置：必须指向核心机 `brain-mcp-cockpit-bot :8933`；映射为容器内 `OC_BRAIN_URL` |
| `OC_BRAIN_URL` | 空 | 直接运行 Panel 时的 tunnel 根；生产不要指向 Founder `:8932` 全控制面 |
| `OC_BRAIN_TOKEN` | 空 | 本地 live 联调经公网 Gateway 时使用的 admission token;生产 Panel 直连 tailnet,不配 |
| `OC_ACCESS_TOKENS` | 空 | 逗号分隔。机器面的锁。**与登录双双留空 = 开发模式不设防** |
| `OC_LOGIN_USER` | 空 | 面板用户名。**与密码同时非空才启用登录**(只配一半 = 没配) |
| `OC_LOGIN_PASSWORD` | 空 | 面板密码。明文只存在这台机的环境变量里,不进仓库/快照/私域 |
| `OC_SESSION_SECRET` | 空 | cookie 签名密钥;留空则由 用户名+密码 派生 —— 改密码 = 全部会话作废 |
| `OC_SESSION_TTL_SEC` | `604800` | 会话有效期(7 天) |
| `OC_COOKIE_SECURE` | 开 | 置 `0` 才去掉 `Secure`。**只该发生在本机 http 调试**;公网去掉 = 密码明文过网 |
| `OC_LOGIN_BYPASS` | 关 | 置 `1` 关掉登录鉴权(**测试环境专用**)。只认恰好等于 `1` |
| `OC_PARTNER_USERS` | 空 | JSON 数组:`[{"id":"alice","password":"...","projects":["shared-project"]}]`;最多 20 账号,启动时严格校验 |
| `OC_SEMANTIC_RESOURCE_DIR` | 自动探测 `panel/resources/semantic` | core/surfaces 资源目录覆盖路径；生产镜像无需设置 |

### Partner scope(P6)

Partner 账号不是 founder 的 UI 别名。Panel 在返回 JSON **之前**重新构造 read-model:

- 可见项目 = `OC_PARTNER_USERS[].projects` 与私域声明 `exposure=public` 的交集。
- 只投同 board 的 Runs/消息/Records;全局目标、团队、基建、内部实例与 memory 指针不出境。
- 会话 cookie 只签名账号 id;project scope 每请求从当前环境配置重算,不信 cookie 里的权限。
- Partner 可创建 BotRun，但其 Manifest 构造式排除声明、WorkItem、私域 profile 和基建管理 Function。
- `/api/intent`、`/api/work-items`、`/api/projects`、Records 重试等直接写端点统一 403。

写权限没有用前端隐藏冒充。未来若开放 partner 提交,必须先有独立的“partner 提交 → founder 审批”
权威状态机;当前 `/api/intent` 是即时应用,不能直接借给 partner。

### `OC_LOGIN_BYPASS` —— 测试阶段的绕过开关

大量联调时每次都登一次是纯消耗,所以留一个显式开关:

```bash
OC_LOGIN_BYPASS=1 OC_LOGIN_USER=founder OC_LOGIN_PASSWORD=... node dist/panel/src/server.js
```

它把**登录整条腿关掉**,而不是"要登录但不校验" —— 后者会造出矛盾态:`/api/me` 说要登录、
闸却放行,前端弹出一个登不登都一样的登录页。测试环境里最害人的不是"不设防",是"说法和行为不一致"。

### 本地 Web → 公网 Gateway → 线上 Brain

人工调试统一从 Web 包执行一条命令:

```powershell
cd web
npm run dev
```

仓库根 `dev-live.ps1` 会用可整串粘贴的密码框读取 token,值不写文件或命令历史;随后经
`https://mcp.enjoyapier.cloud` 预检并启动本地 Panel/Web。开发机不加入 Brain tailnet ACL。
本地 Panel 只绑 `127.0.0.1`,页面显式标记线上联调。退出后脚本会清理子进程与 token 环境变量。

Fixture 只供 Playwright 自动化回归(`dev:vite + VITE_OC_OFFLINE=1`),不用于日常人工调试。

⚠️ 它会连带关掉 `guardedElsewhere`:没配 token 时就真的全放行。这类开关的死法从来不是"有人滥用",
而是"**测完忘了关**",所以它在三处都喊:启动日志的警告横幅、`/api/me` 的 `bypass` 字段、
顶栏一个抹不掉的 warn 色"免登录"角标。公网部署必须拿掉。
| `OC_LLM_BASE_URL` | 腾讯 tokenhub 兼容层 | OpenAI 兼容端点;换后端只改这里(不锁死) |
| `OC_LLM_API_KEY` | 空 | 空则 BotRun 创建失败；只读 Cockpit 页面不受影响 |
| `OC_LLM_MODEL` | `hy3` | 必须用**上游真名**,不能用 router 里的 alias(`tc-code` 之类只在 router 内部有效) |
| `OC_LLM_MAX_QUESTION_CHARS` | `500` | 问题原样进 prompt,长度即成本 |
| `OC_LLM_MAX_ANSWER_TOKENS` | `700` | 答案上限;同时是成本闸与"压到能决策为止"的设计约束 |
| `OC_BOT_PER_MINUTE` | `6` | 每身份每分钟 BotRun 上限 |
| `OC_BOT_PER_DAY` | `300` | **全机**每 24 小时 BotRun 总上限(账单闸) |

### LLM 后端(2026-07-26 实测)

这台是公网机并持自己的 provider key；它与 Brain 内部模型路由相互独立。

| 后端 | `OC_LLM_BASE_URL` | `OC_LLM_MODEL` | 实测 |
|---|---|---|---|
| 腾讯 tokenhub | `https://tokenhub.tencentmaas.com/v1` | `hy3` | ✅ 端到端跑通(当前默认) |

**只列跑通的一条**,不列试过但没通的 —— 没通的后端写在文档里,下一个人会照着配、照着踩,
文档就成了陷阱。要换后端就现测现加。

换后端只改环境变量，但 provider 必须支持 OpenAI-compatible `tools/tool_calls`；能力探测不通过就拒绝部署，
不回退 JSON prompt compiler。可用模型列表查 `GET {BASE_URL}/models`。

### BotRun 为什么单独有配额

只读端点被刷,代价是流量；BotRun 会调用公网 LLM，代价是钱。这台机持有**可计费凭据**，准入 key 可能泄漏，
所以必须有一道**不依赖"key 没泄漏"**的防线 —— 那就是全局日闸。

两道闸(`quota.ts`)分工明确:每身份每分钟把爆炸半径锁在泄漏的那把 key 上;全局每日什么都不假设,
直接封顶账单。被限流的请求**不消耗**全局额度,否则限流器自己就成了额度放大器。

窗口是"首次请求锚定的 24 小时",不是自然日 —— 账单关心的是"任意 24 小时内不超过 N",与时区无关。
纯内存、进程重启清零:重启不是攻击者能触发的动作,而日闸防的是**持续**消耗。

### 本地语义目录与动态正文

系统概念和后台 trace 的权威在 `one-creator`，但普通问答不运行时穿透核心机。发布前由 Brain MCP
Semantic Projection 编译带 revision/hash 的 core export，并同步为 Panel 的单一运输副本；Panel 启动时与
Cockpit Surface metadata、Tool Registry 自动动作语义组装一份内存 Catalog，再按请求 principal 投影。

```bash
python ../one-creator/brain-mcp/projection/semantic/compiler/build.py
# 将 one-creator/brain-mcp/projection/semantic/dist/cockpit-core.v1.json
# 同步为 panel/resources/semantic/core.v1.json
npm --prefix panel run semantic:eval
```

### Context 平面契约(ADR 0080)

上下文承载(records / memory / runlog / artifact / semantic)的**权威在私域**
`one-creator/context/core/carriers.yaml`,生成物是 `one-creator/context/.gen/context-protocol.v1.json`;
本仓的 `contract/context.ts` 是它的 TS 镜像(同 `intent.ts` / `consult.ts` 的镜像范式,不引 codegen)。

```bash
python3 ../one-creator/context/materialize/compile/gen-contracts.py --check
# 比对产物里的 contractSha256 与 contract/context.ts 的 CONTEXT_CONTRACT_SHA256
```

**部署顺序恒为 core 先、Cockpit 后。** 新增承载会先出现在核心的生成契约里,Cockpit 这一侧
在镜像更新前只会“认不出”那个 scheme 并把 ref 当普通引用平铺 —— **降级不报错**,不会阻断页面。
`SEMANTIC_DOMAINS` 里的 `context` 同理:它只是 TS 类型,**无运行时校验**,核心先发不会炸线上。

Memory/runlog/Artifact 正文不烘进静态目录。模型需要正文时显式调用 `context.read`；Panel 从认证会话构造
audience/Project refs，核心再与 exposure、对象 authority 和预算求交。正文只作为活动 run 的 tool message，
不进入公开 `BotRunView`、Records、Catalog 或 sessionStorage；终态立即清除内部 messages、Snapshot 与 Manifest。
当前 Brain 身份是进程级，故 Panel 是终端用户认证边界；核心负责继续收窄委派范围，不独立重验登录会话。

不再维护 Founder/Partner/runtime 三份 `.gen` 或独立 lock；可执行 Action 的 Schema/权限/executor 只在
Tool Registry/MCP 契约中维护，不与语义卡双写。

`GET /api/health` 返回 `semantic:{ok,revision}`。`ok:false` 时只读页面仍可用，但 BotRun 拒绝在缺失语义目录时
假装完整回答；生产发布不得把这一状态当健康完成。

准入的**权威清单在私域**:`brain-mcp/gate/admission.py` 生成/保存 hash,
panel 经隧道 `GET /admission` 读取。本服务只拿 hash 比对—— **公网机被攻陷也拿不到可用 key**。

## 跑起来

```bash
npm install && npm run build
OC_BRAIN_URL=http://100.x.x.x:8933 OC_LOGIN_USER=founder OC_LOGIN_PASSWORD='<强密码>' node dist/panel/src/server.js
```

启动日志会直接报出守的是哪几把锁(`准入=登录+token` / `开发模式(未设准入)`)——
“以为配了其实没配” 是这类闸最常见的死法,所以它必须在第一行日志里就能看到。

## 验证

```bash
# 投影层 + bot 层冒烟(不需要 bus、不需要私域、**不需要真 LLM key**)
python3 ../../../one-creator/brain-mcp/projection/snapshot.py --dry-run > /tmp/snap.json
node dist/panel/src/smoke.js /tmp/snap.json
```

冒烟盯的是契约不变式(字段齐全 · severity 预排 · category 已归一 · **投影不放大权限**),
不是像素。最后一条尤其重要:它实测抓出过 `sources[].error` 把宿主绝对路径带出私域,
已在 `brain-mcp/gate/egress.py:error_text()` 从源头修掉。

bot 那几条同源:送进 LLM 的上下文是**这台公网机唯一主动外发的内容**,所以它自己要被测,
不能只靠"快照本来就干净"。`ask` 全链路用**本地 stub LLM** 跑通 —— 比拿真 key 跑一次更可靠:
key 会过期、会被吊销、会让验证依赖外部服务,而契约不会。要验的是我们的请求形状与错误分支,
不是供应商今天在不在线。

## 两条别忘的边界

1. **公网写的是意图,不是真相**。本服务的 `intents.ts` 那道白名单是**早失败**用的,
  **私域 `brain-mcp/intent/control/appliers.py` 那道才是权威**。任何"公网校过了就该放行"的想法都是错的。
2. **读一律 `git show <ref>:<path>`,不 checkout**。两条流在同一个 checkout 里走两个分支;
   若读依赖工作树在哪个分支,写意图就会把读快照搞坏(已实测踩过)。
