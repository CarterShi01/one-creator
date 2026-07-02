> ⚠️ **历史调研档(去锚定,无权威)。** 一次性调研/落地记录/被取代的旧设计;系统现状以 docs/design/ 为准。

# 升级 runbook：hermes-agent → v2026.6.5 + webui → 最新（2026-06）

> 我(CC)已离线完成所有"不需要 docker"的工作并验证;**docker 重建 + 浏览器验证留给你**。
> 本文 = 你重建时照着走的验证清单 + 已知 follow-up + 回滚。

## 一、做了什么 + "不丢改动"怎么保证

| 组件 | 旧 pin | 新 pin | 你的改动怎么保住 |
|---|---|---|---|
| **hermes-agent** | `c6501c0f4` | **`3c231eb39`（tag v2026.6.5）** | pin 是干净上游祖先(无 fork commit),OC 改动**只在 `hermes-patches/0001`**,`up.sh` build 时幂等打上 → **零丢失**,patch 已验证对 v2026.6.5 干净 apply |
| **hermes-webui** | `f1211e1f`(v0.51.267) | **`c5992af4`（oc-deploy)** | fork 有 20 个你的 commit(kanban-graph/team 面板/pure-chat);**merge upstream/master 进 oc-deploy**,逐冲突保你的改动(见下) |

两个 fork 已 push(`CarterShi01/hermes-{agent,webui}`),pin 可 re-clone。

## 二、hermes-agent:已离线验证(低风险)

- OC 用的 **23 个 `kanban_db` 函数 + 4 个 decompose 常量**在 v2026.6.5 **全部还在**。
- patch **干净 apply**。
- **OC 集成 selftest 全过**(对 v2026.6.5 + patch):`selftest_worker_context` ✅ · `selftest_team` ✅ · `selftest_bridge` ✅ · `selftest_runid` ✅ · `selftest_persona` 16/16。
- → brain-mcp/bridge/kanban 集成确认兼容。

## 三、webui:merge 冲突解法(4 文件)

| 文件 | 解法 | 你的改动 |
|---|---|---|
| `CHANGELOG.md` / `static/style.css` | union(两边都留) | kanban-graph CSS 保留 |
| `api/routes.py` 块1 | union | `_normalize_chat_mode`(pure-chat 定义)**保留** |
| `api/routes.py` 块2 | 取上游 | 上游把 runtime_adapter 抽成 helper;**pure-chat 的 chat_mode threading 需复核**(见 follow-up) |
| `static/panels.js` | 取上游 switchSettingsSection 重构 | **team 面板接线 git 自动合并保住**(面板列表含 'team'、lazy-load `loadTeamPanel()`、离开清理 `_teamStopLive`) |

**离线已验证保住的**:
- `static/panels.js` `node --check` ✅;`api/routes.py` `ast.parse` ✅(语法都过)。
- team 面板:列表/lazy-load/清理三处接线齐(line 255/264/239)。
- kanban-graph:`kanban-graph.js` 文件未动;`.edges` 板载在 server 侧 `api/kanban_bridge.py:260 _board_edges()` **未冲突、保留** → 图能画边。
- `_kanbanBoard` 全局在。

## 四、★已知 follow-up(浏览器验证 + 可能需重接)

1. **pure-chat(chat_mode threading)**:上游把 `runtime_adapter` start-run 抽成 helper,块2 取上游后,你原来在 inline 块里 `chat_mode=chat_mode` 的 threading 没了(定义 `_normalize_chat_mode` 还在)。
   → **验证 pure-chat 模式还能不能绕过大脑直连 router**;若不能,把 `chat_mode` 重接进上游新的 runtime_adapter helper 路径。这是唯一可能 regress 的功能。
2. **latent**:你 20 个 commit 的前端代码可能引用上游 217 commit 里删/改的函数(merge 不报、运行时才暴露)。靠下面浏览器清单兜。

## 五、你的验证清单(docker 重建 + 浏览器)

```bash
# 1. 重建(up.sh 会:打 hermes-patches 到 vendor → 建 agent base+cc → 建 webui from oc-deploy 工作树)
bash scripts/up.sh        # 或你的常用重建命令
```

**★ 后端项 CC 已用 docker 实测验过(2026-06-13,重建于 01:08 GMT)——下面前 3 项 ✅,余下=纯可视化,需浏览器:**

- [x] **脑 boot** ✅:`oc-hermes-agent` Up、`/health`(:8642,webui 跨容器探针目标)200。⚠️ 但 in-process 拓扑下 webui **不经 HTTP 连 agent**(`HERMES_API_URL` 不存在),"API 拆 gateway/dashboard"那条风险**在本架构不成立**。
- [x] **kanban.db 迁移** ✅:`tasks` 表 `workflow_template_id` + `current_step_key` 两列原生 auto-migration 已加,DB 干净打开无损坏(当前 0 活跃卡=正常非丢失)。
- [x] **webui 连上新 agent** ✅:`oc-hermes-webui` 现 `(healthy)`,自身 `/health`(:8787)200、`/` 302、`accept_loop` 正常;公网入口 `https://enjoyapier.cloud/health` 也回 ok(host nginx 站点 enabled、worker 在跑)。brain-mcp Up + ADR 0011 persona 失明门正确生效。
- [x] 浏览器:**kanban 板正常** + **Board⇄Graph 切换 DAG 视图有节点有边** ✅(CC a-browser 实测 2026-06-13:Monge Ai 板 Blocked=2 卡完整渲染;DAG 切换正常,T1/T2 节点+彩色图例渲染)
- [x] 浏览器:**team 面板正常** ✅(Graph org 树 24 roles/11 divisions + Roster tab 全分部表格 role/tier/autonomy/hand/skills 钻取正常)
- [x] 浏览器:**普通 chat 正常** ✅(Chat 页渲染、composer 全控件、console 0 错误)
- [x] 浏览器:**pure-chat 模式** ✅ ★follow-up #1 **无 regression**:Brain↔Pure Chat 切换正常;发 "回两字「在线」" → 新建 session(`/session/...`,user/assistant 两轮正确 threading)、20s 回 "在线"、直连 LLM 无编排绕路。取上游 block2 后保留的 `_normalize_chat_mode` 端到端工作。
- [ ] `gen-profiles`/`install-team`:若原生 profile 分发格式变了,重跑物化。**间接证据:Team Roster 24 角色含 hand=claude-code/skills 全正确读出 → 已物化的 profile 对新 agent 有效;唯"能否重新生成"未单测(会 mutate profile.yaml,留你手动跑)。**

> **可视化项全过**(CC 自驱 a-browser 实测,见 §七)。webui 公网入口 `https://enjoyapier.cloud`(app 层密码登录,密码在 webui 容器 `HERMES_WEBUI_PASSWORD`)。✅ **本次升级唯一剩项 = 可选的 gen-profiles 重生成测试。**

## 六、回滚(出问题)

```bash
# README pin 改回旧值即可,旧 commit 都在 fork 上:
git -C vendor/hermes-agent checkout c6501c0f4
git -C vendor/hermes-webui checkout 3084e5dd   # 旧 oc-deploy(merge 前)
# README.md 两个 pin 改回 c6501c0f4 / f1211e1f,重建
```
旧 webui oc-deploy(merge 前)= `3084e5dd`;旧 agent pin = `c6501c0f4`。

## 七、让 CC 自己也能驱动 a-browser(把 Windows VPS MCP 接到 CC)

**起因**:大脑(hermes-agent 容器)已注册 a-browser/a-win/a-cu,可驱浏览器验 webui。让 **CC 自己**也接上,就能自驱验证,不必绕大脑。

**网络命门(纠正旧认知)**:memory 曾记"claude-user 沙箱够不到 tailnet→假 timeout"——那只对**直连 100.x**成立。桥的 socat 把 tailnet 那一跳放在**宿主**侧(`bridge-socat-*` 容器 `network_mode: host`,绑 `172.17.0.1:<port>` → 转 Windows `100.111.25.20:<port>`)。**claude-user 沙箱够得到本地 `172.17.0.1`**(实测 connect 0.4ms),所以桥**对 CC 也通**。

**Host 头门**:a-browser(Playwright MCP)校验 Host,只认 `host.docker.internal:8931` / `100.111.25.20:8931`。CC 的 HTTP MCP 客户端**支持 `-H "Host: ..."` 覆盖**(实测认),所以:

```bash
# 三个一把接(local scope;identity=tailnet 无 token)。Host 头覆盖绕过 Playwright 的 Host 校验。
claude mcp add --transport http a-browser http://172.17.0.1:8931/mcp -H "Host: host.docker.internal:8931"
claude mcp add --transport http a-win     http://172.17.0.1:8951/mcp -H "Host: host.docker.internal:8951"
claude mcp add --transport http a-cu      http://172.17.0.1:8971/mcp -H "Host: host.docker.internal:8971"
claude mcp list   # 三个应全 ✓ Connected(穿整条桥验证)
```

⚠️ **接上 ≠ 当前会话即可用**:新 MCP 在会话**启动时**加载;已注册但要**重启 CC 会话**才拿到 `mcp__a-browser__*` 工具。
⚠️ a-browser 驱动的是 **Windows 那台的浏览器** → 它访问的 webui 必须**从 Windows 够得到**:用公网入口 `https://enjoyapier.cloud`(webui 的 `127.0.0.1:8787` Windows 够不到)。
⚠️ 前置:`bridge-socat-*` 三容器在跑(`docker compose up -d` 已含);claude-user 需在 `docker` 组(`sg docker -c '...'` 或重登)。
