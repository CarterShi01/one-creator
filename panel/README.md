# panel — Cockpit 面板服务

ADR-0064 定的**一机两服务**里的第一个(另一个是 `gateway/`)。两者**同仓平级、互不 import**,
只共用 `contract/`(read-model 与意图契约)与 `shared/`(准入)。

分法是**按受众**:`panel` 服务创始人及显式授权合作伙伴的浏览器,`gateway` 服务任意机器上的手。
名字就是这条轴——**旧名 `api` 只说了自己是什么、没说服务谁**,2026-07-26 改正。

## 它是什么 / 不是什么

- **是**:面板的取数、语义解释与意图受理。本地加载随镜像发布的 Runtime Semantic Catalog；
  经隧道向私域大脑要 `CockpitSnapshot`，并仅在问题显式携带稳定引用时按权读取
  Memory/runlog/Artifact 正文。
  隧道断了就 **503**—— 不再有 bus 兜底(ADR 0072 终态):陈数据对一台做决策的面板比报错危险。
- **不是**:真相源,也不是**第二道闸**。它不持有数据、不做裁决;
  意图一律转成私域工具调用,准入与校验都由私域说了算,拒绝理由原样透传(ADR-0072)。

零运行时依赖(只用 `node:` 内置)。这台是公网机,少一个包就少一片供应链攻击面。

## 接口(brief §8)

| | | |
|---|---|---|
| `GET /api/cockpit` | → `CockpitSnapshot` | 经隧道向私域要;`?refresh=1` 跳过 60s 缓存 |
| `POST /api/ask` | `{q}` → `{answer, jumps, semantic_refs, dynamic_context, llm_usage}` | 本地目录 + 当前快照 + 公网 LLM；显式正文 ref 才按需调用私域 `context_read` |
| `POST /api/intent` | `{target, op, slug, content, …}` → `{id, state:"applied", result}` | 收 memory/team/project;经隧道即时生效,私域拒绝则 422 透传理由 |
| `GET /api/health` | 探活,免准入 | 供 doctor / nginx 用 |
| `GET /api/me` | → `{login_required, authed, user, principal}` | 免准入;partner scope 不回浏览器 |
| `POST /api/login` | `{user, password}` → `Set-Cookie: oc_session` | 失败节流:同一来源 5 分钟 8 次 |
| `POST /api/logout` | → 清 cookie | |
| 其余 `POST /api/*` | → 501 | 看板动作只在私域控制面执行,给 `action_ref` 指路 |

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
| `OC_BRAIN_URL` | 空 | ★ 私域 brain-mcp 根(隧道另一端)。**不配 = 面板取不到任何数据**(503),因为已无 bus 兜底 |
| `OC_BRAIN_TOKEN` | 空 | 本地 live 联调经公网 Gateway 时使用的 admission token;生产 Panel 直连 tailnet,不配 |
| `OC_ACCESS_TOKENS` | 空 | 逗号分隔。机器面的锁。**与登录双双留空 = 开发模式不设防** |
| `OC_LOGIN_USER` | 空 | 面板用户名。**与密码同时非空才启用登录**(只配一半 = 没配) |
| `OC_LOGIN_PASSWORD` | 空 | 面板密码。明文只存在这台机的环境变量里,不进仓库/快照/私域 |
| `OC_SESSION_SECRET` | 空 | cookie 签名密钥;留空则由 用户名+密码 派生 —— 改密码 = 全部会话作废 |
| `OC_SESSION_TTL_SEC` | `604800` | 会话有效期(7 天) |
| `OC_COOKIE_SECURE` | 开 | 置 `0` 才去掉 `Secure`。**只该发生在本机 http 调试**;公网去掉 = 密码明文过网 |
| `OC_LOGIN_BYPASS` | 关 | 置 `1` 关掉登录鉴权(**测试环境专用**)。只认恰好等于 `1` |
| `OC_PARTNER_USERS` | 空 | JSON 数组:`[{"id":"alice","password":"...","projects":["shared-project"]}]`;最多 20 账号,启动时严格校验 |
| `OC_SEMANTIC_CATALOG_DIR` | 自动探测 `semantic/.gen` | 本地语义目录覆盖路径；生产镜像无需设置 |

### Partner scope(P6)

Partner 账号不是 founder 的 UI 别名。Panel 在返回 JSON **之前**重新构造 read-model:

- 可见项目 = `OC_PARTNER_USERS[].projects` 与私域声明 `exposure=public` 的交集。
- 只投同 board 的 Runs/消息/Records;全局目标、团队、基建、内部实例与 memory 指针不出境。
- 会话 cookie 只签名账号 id;project scope 每请求从当前环境配置重算,不信 cookie 里的权限。
- 当前 baseline 只允许 scoped GET 与 snapshot 快答。其他 POST、私域 profile 咨询都 403。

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
| `OC_LLM_API_KEY` | 空 | 空则 `/api/ask` 返回 502 + 兜底跳转 |
| `OC_LLM_MODEL` | `hy3` | 必须用**上游真名**,不能用 router 里的 alias(`tc-code` 之类只在 router 内部有效) |
| `OC_LLM_MAX_QUESTION_CHARS` | `500` | 问题原样进 prompt,长度即成本 |
| `OC_LLM_MAX_ANSWER_TOKENS` | `700` | 答案上限;同时是成本闸与"压到能决策为止"的设计约束 |
| `OC_ASK_PER_MINUTE` | `6` | 每身份每分钟问答上限 |
| `OC_ASK_PER_DAY` | `300` | **全机**每 24 小时问答总上限(账单闸) |

### LLM 后端(2026-07-26 实测)

这台是**公网机、持自己的 key**(ADR-0063:bot 不回连私域,自然也不共用私域凭据),
所以**没有必须跟私域 router 同源的理由 —— 谁通用谁**。

| 后端 | `OC_LLM_BASE_URL` | `OC_LLM_MODEL` | 实测 |
|---|---|---|---|
| 腾讯 tokenhub | `https://tokenhub.tencentmaas.com/v1` | `hy3` | ✅ 端到端跑通(当前默认) |

**只列跑通的一条**,不列试过但没通的 —— 没通的后端写在文档里,下一个人会照着配、照着踩,
文档就成了陷阱。要换后端就现测现加。

换后端**只改环境变量**:只要对方的 `/chat/completions` 返回标准 `choices[0].message.content`,
`ask.ts` 一行不用改(这条已在换 provider 时实测过)。可用模型列表查 `GET {BASE_URL}/models`。

### `/api/ask` 为什么单独有配额

只读端点被刷,代价是流量;**ask 被刷,代价是钱**。ADR-0063 让 bot"只吃快照 + 公网就近 LLM",
好处是不回连私域,代价是这台机上第一次出现了一把**可计费凭据**。准入 key 是发出去的、会泄漏的,
所以必须有一道**不依赖"key 没泄漏"**的防线 —— 那就是全局日闸。

两道闸(`quota.ts`)分工明确:每身份每分钟把爆炸半径锁在泄漏的那把 key 上;全局每日什么都不假设,
直接封顶账单。被限流的请求**不消耗**全局额度,否则限流器自己就成了额度放大器。

窗口是"首次请求锚定的 24 小时",不是自然日 —— 账单关心的是"任意 24 小时内不超过 N",与时区无关。
纯内存、进程重启清零:重启不是攻击者能触发的动作,而日闸防的是**持续**消耗。

### 本地语义目录与动态正文

系统概念和后台 trace 的权威在 `one-creator`，但普通问答不运行时穿透核心机。发布前由
`semantic/scripts/sync-core.mjs` 导入带 revision/hash 的核心包，再与 Cockpit 页面/UI Action 卡合并；
Panel 镜像构建会执行 `node semantic/scripts/build.mjs --check`，生成物漂移则拒绝构建。

```bash
node semantic/scripts/sync-core.mjs ../one-creator/docs/handbook/.gen/cockpit-core.v1.json
node semantic/scripts/build.mjs
npm --prefix panel run semantic:eval
```

Memory/runlog/Artifact 正文不烘进静态目录，但它们是正常 Bot 数据。问题中显式出现稳定 ref 时，
Panel 从已认证会话构造 audience/Project refs 后调 Cockpit-only `context_read`；核心机再与进程 scope、Partner
项目的 public exposure 和对象 authority 求交，Panel 按 12KB 总预算定界。浏览器只收到 ref、内容类型、
截断标记和未解析引用数量；正文及未解析 URL 原文不进 Records、Catalog、BotRun 或 sessionStorage。
当前 Brain 身份是进程级，故 Panel 是终端用户认证边界；核心负责继续收窄委派范围，不独立重验登录会话。

`GET /api/health` 返回 `semantic:{ok,revision}`。`ok:false` 时 Panel 仍可从快照降级回答，但系统含义不完整，
生产发布不得把这一状态当健康完成。

准入的**权威清单在私域**:`brain-mcp/gate/admission.py` 生成/保存 hash,
panel 经隧道 `GET /admission` 读取。本服务只拿 hash 比对—— **公网机被攻陷也拿不到可用 key**。

## 跑起来

```bash
npm install && npm run build
OC_BRAIN_URL=http://100.x.x.x:8932 OC_LOGIN_USER=founder OC_LOGIN_PASSWORD='<强密码>' node dist/panel/src/server.js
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
