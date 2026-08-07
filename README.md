# One-Creator — glue-shell

**超级个体的上下文操作系统**(一人公司只是它的一个场景):自己不造轮子、不具体执行,
只在协议三角(AG-UI/MCP/A2A)上做一层薄 glue,把 **Brain MCP**(业务/身份/Context/投影入口)+
**Hermes**(资源管理脑 + 本地 Task/DAG/Run 内核)+ **hermes-webui**(Kanban 原生工作面)+
**CLIProxyAPI**(推理 router)+ **开源的手**(Claude Code 等)+ **联邦记忆**(`hermes-home` 原生 home,
git 备份到 oc-brain-bus)缝起来。工作原则见 `CLAUDE.md`。

> 设计现状看 `docs/design/`:[命令面](docs/design/command-surface.md) · [/ask](docs/design/ask-command.md) · [/result](docs/design/result-command.md) · [存储拓扑](docs/design/repo-topology.md) · [存储面](docs/design/storage-plane.md) · [Memory 面](docs/design/memory-plane.md)
>
> 操作手册都在 `docs/`:[升级跟进上游](docs/upgrading.md) · [远程访问](docs/remote-access.md) ·
> [接 Claude Code](docs/claude-code.md) · [接订阅省钱](docs/subscription.md) · [CC 踩坑](docs/hermes-claude-code-pitfalls.md) · [并行 Agent 并发](docs/parallel-agents-concurrency.md) · [角色团队架构(调研)](docs/research/role-team.md) · [角色团队落地手册](docs/role-team-setup.md) · [超级个体工作流手册](docs/workflow-playbook.md) · [方法论与角色能力管理](docs/research/pattern-management.md) · [正交层+编排+自动化(心智模型)](docs/orthogonal-layers-and-orchestration.md) · [嵌套:subagent vs profile](docs/nesting-subagent-vs-profile.md) · [角色能力与决策记录(落地约定)](docs/role-capability-and-decision-records.md) · [远程手桥:大脑驱动远程机(计划·已推迟)](docs/remote-hand-bridge.md)

> 🚀 **要部署公网面板(隧道方案 · ADR-0072)?两句话:**
> **核心机看这里 →** [docs/tunnel-gateway-deployment-runbook.md](docs/tunnel-gateway-deployment-runbook.md)(Part A)
> **北京机看这里 →** [cockpit/DEPLOY.md](cockpit/DEPLOY.md)(贴了就能跑的速查版)
> ⚠️ 动手前先存一份 Tailscale ACL 快照 —— 现在的手是靠 tailnet 直连的,改 ACL 可能把它们切断。

---

## 本质:一台上下文编译器(两个接收者 × 两个算子)

**一切最终落在上下文管理。** 第一性:AI 会把单点专精**完全稀释** —— 任何"专精"都能被 agent
按需复现。唯一没被稀释的轴,是**在人与 agent 协作的每一道边界上管理上下文**的能力。

超级个体的上下文无界膨胀,而它必须同时喂给**两个吸收力有限的接收者**:

- **人** —— 带宽固定,要「**少**」:压到 exception-first、一眼可决。
- **agent** —— 给太多会在海量信息里**捞不到核心意图**,给太少会跑偏,要「**意图保真**」。

同一个操作(裁到匹配接收者的吸收上限、且意图最显著),**两种目标分辨率**。
命令面就是这台编译器的四个入口:

|  | **编译**(保真 · 翻译) | **收敛**(压缩 · 落地) |
|---|---|---|
| **人 → agent** | [`/ask`](docs/design/ask-command.md) 把一句话放大成 agent 吃得下的输入 | `/do` 落成 WorkItem + DAG |
| **agent → 人** | [`/result`](docs/design/result-command.md) 翻译成人听得懂的边界 | `/next` 压成现在该你处理的可决项 |

`/learn`(回流)与 `/brain`(问脑)是横切,不进本表。完整命令面见
[`docs/design/command-surface.md`](docs/design/command-surface.md)。

### 两个方向各有两道病,四格一一对应

| 方向 | 病 | 谁治 |
|---|---|---|
| agent→人 | **带宽有限** —— 该看哪几条 | `/next` · cockpit · exception-first |
| agent→人 | **理解力有限** —— 看了但心里那张图没变 | **`/result`** |
| 人→agent | **问错了问题** —— 落点/顺序/视角错,而 agent 会埋头实现 | **`/ask`** |
| 人→agent | **输入到理解的信息熵** | team 切细 + 严格 instruction + 验收反例 |

### 两个裁剪算子是对偶的

- **给人:exception-first** —— 按「**需不需要你动手**」筛。
- **给 agent:decision-first** —— 按「**会不会改变这次某个决策**」裁。相关但不改变任何决策的
  一律不进,哪怕它是背景、是好知识。

**放大的新定义 = 降低边界熵。** 算力/agent 廉价充裕后,瓶颈从"能不能做完"移到"人机边界上的熵";
压住这道熵,有效带宽才在别人溺水时还涨。

### 两个方向共用一份中间表示

```
/ask 列出关注点 ──▶ /do 写进 WorkItem.ask ──▶ /result 逐条给四态判定 ──▶ broken 上浮 /next
```

**一份清单,两个方向都从它导出** —— 给人的 = 只有需要你定的;给 agent 的 = 只有会影响这些决定的。
编译器缺的从来不是更多 context,是一份「**这次要定哪几件事**」的清单。

> ⚠️ **落地状态(2026-08-06)**:契约、锚定校验、四态闭集、陈旧检测都已落地且 CI 守着,
> 但**真实闭环一次都没跑过**(106 件 WorkItem 中带 `ask`/`ledger` 的为 0)。
> 且 `/result` v1 是**纯查询** —— 人不敲它就不记录,按 OC 自己"靠人记得 = 必漏"的判据,
> 在 v2(随 `work_signal` 自动写)之前它会漏。`/ask` 的**视角维**目前也只是 prompt 文本,
> 没有强制的制度性对抗。别把设计文档当成已验证的现状。

---

## 顶层抽象(概念轴)

> **五海拔(注意力链) × 能力层(团队 × 基建) + 横切承载**

三者正交,别混:

- **五海拔 = 注意力链**,回答「**工作怎么分配**」:
  `使命 → 领域 Area → 目标 Goal → 项目 Project → WorkItem`;
  再往下的 Task/Card **下沉 Hermes 看板**,不占业务海拔。
- **能力层 = 资源池**,回答「**谁 / 靠什么执行**」:**团队(谁替我做)× 基建(靠什么做)**。
  它**不在注意力链上** —— 能力是通用的(`architect` 同时服务创业与放大器;一台机器不属于任何生活域),
  所以七个内容域不强推到这一层。两者在 **WorkItem 处相交**:`WorkItem ──调用──▶ 能力`。
- **横切承载 = 上下文怎么流动**,回答「**每一层的上下文用什么装、给谁看**」。按**方向**分:
  向上(消息 · 给人现在看)· 向下(记忆 / 运行日志 · 给未来编译用)·
  横向(记录 / 产物 · 给同期其他角色)· 向内(语义卡 · 系统自描述)。
  **承载不持真相,只声明指回老家。**

声明目录与概念的对应:

| 概念位置 | 目录 |
|---|---|
| 注意力链 · 领域 + 目标 | `goal/`(`areas.yaml` + `goals.yaml`,刻意两个文件) |
| 注意力链 · 项目 · WorkItem | `project/` · `workitem/` |
| 能力层 · 谁 | `team/` |
| 能力层 · 靠什么 | `infra/` |
| 横切承载 · 注册与物化 | `context/` |
| 横切承载 · 记忆实例 | `hermes-home/memories/` |

**canon 是 [`docs/design/concept-hierarchy.md`](docs/design/concept-hierarchy.md)**,本节只是它的索引;
座舱那一路的投影见 [`docs/design/opc-cockpit.md`](docs/design/opc-cockpit.md),
agent 那一路的编译产物见 [`docs/abstraction-layers-overview.md`](docs/abstraction-layers-overview.md)。

> ⚠️ **这根「概念轴」与下面「目录」一节的「形态轴」是两根独立的轴,不冲突。**
> 概念轴回答「**它在系统里是什么**」(海拔 / 能力 / 承载);
> 形态轴回答「**它怎么被消费、该进哪个桶**」(第三方源码 / 预构建服务 / 大脑运行时 / 系统拓扑)。
> 同一个目录同时在两根轴上有位置。

---

## 钉死的版本(glue-only:不改上游,只 build/pin)

| 组件 | 来源 | 钉法 | 值 |
|---|---|---|---|
| Hermes Agent | fork `github.com/CarterShi01/hermes-agent`（上游 `NousResearch/hermes-agent`） | git commit | `3c231eb3979ab9c57d5cd6d02f1d577a3b718b43`（tag `v2026.6.5`；OC 改动只在 `infra/build/patches/`，build 时打） |
| hermes-webui | fork `github.com/CarterShi01/hermes-webui`（上游 `nesquena/hermes-webui`） | git commit | `c5992af4fed23595b4c3e39896b5115a569b17e3`（`oc-deploy` 分支:upstream/master v0.51.372+ merge OC 改动;详见 `docs/upgrade-2026-06-runbook.md`） |
| CLIProxyAPI | Docker Hub `eceasy/cli-proxy-api` | image digest | `sha256:f204cbf810cf1140bb8cf1fd114ad05306bd78b564a3388891b12a3f18f4afe3` |
| SilverBullet(notebook 编辑器) | GHCR `ghcr.io/silverbulletmd/silverbullet` | image digest | `2.8.1` = `sha256:c5f99879153d9e89025b2a9d6b76a0927935bd71c06d66f3a7ad60fc77621c6d` |
| Playwright MCP(手的浏览器) | MCR `mcr.microsoft.com/playwright/mcp` | image digest | `v0.0.75` = `sha256:d238ec7bc98cc4e22df0696d6031dad5b8a4b46781f4f0abaa3bfadeedb43b9a` |
| Hermes Studio(可选:可视化/crew 工作流,`studio.*` 子域名) | `github.com/JPeetz/Hermes-Studio` | git commit | `c4382cfe7fa4eaf36a773f9c86fb6d269645316a` |

Hermes 与 hermes-webui 从 `vendor/` 下的源码 **build**;CLIProxyAPI、SilverBullet、Playwright MCP 用钉 digest 的预构建镜像。
两个上游已 fork 到自己名下做 durability(上游消失也不影响构建):`origin`=自己的 fork、`upstream`=社区。
**升级 = 改钉子(有意为之,不自动漂移),流程见 [docs/upgrading.md](docs/upgrading.md)。**

> ⚠️ **镜像分两层:`:base`(从 `vendor/<svc>/` 烤,含 webui 的 `static/`、`index.html`)+ 薄 `:cc` overlay(`infra/build/<svc>/`)。**
> **改了 `vendor/` 里的源码(例如给 webui 加面板:`vendor/hermes-webui/static/*.js`、`index.html`)必须用 `infra/infra-ops/up.sh` 重建 base** ——
> `infra/infra-ops/up.sh` 第 1 步 `docker build … ./vendor/hermes-webui` 才会把 static 烤进 `:base`。
> **光 `docker compose up -d --build` 只重建 `:cc` overlay,不会重烤 base → vendor 改动不进镜像、页面看不到变化**(典型症状:加了新 tab 但 UI 不出现)。
> 改完别忘**浏览器硬刷新**(清 `index.html` 缓存)。只改 `infra/build/<svc>/` overlay 时,才可以只 `docker compose up -d --build <svc>`。

### 准备 vendor/(若是新检出本仓库)

```bash
mkdir -p vendor
git clone git@github.com:CarterShi01/hermes-agent.git vendor/hermes-agent
git -C vendor/hermes-agent remote add upstream https://github.com/NousResearch/hermes-agent.git
git -C vendor/hermes-agent checkout 3c231eb3979ab9c57d5cd6d02f1d577a3b718b43

git clone git@github.com:CarterShi01/hermes-webui.git vendor/hermes-webui
git -C vendor/hermes-webui remote add upstream https://github.com/nesquena/hermes-webui.git
git -C vendor/hermes-webui checkout oc-deploy   # 分支:含 OC 改动 + merge 上游(当前 tip c5992af4),见下「两种改上游策略」

# 可选:Hermes Studio(可视化看板 + crew 工作流编排;走 studio.* 子域名,见 docs/remote-access.md)
git clone https://github.com/JPeetz/Hermes-Studio.git vendor/hermes-studio
git -C vendor/hermes-studio checkout c4382cfe7fa4eaf36a773f9c86fb6d269645316a
```

### 两种「改上游」策略:补丁 vs fork 分支(为什么 agent 与 webui 不一样)

`vendor/` 全 gitignored、按上面的钉子重 clone,所以 **OC 对上游的任何改动都不能直接写进 `vendor/`(重 clone 即丢)** —— 必须存在 OC 侧、build 时重放。按改动的**大小**分两种工具(不是漏用机制,是给改动配对的工具):

| | hermes-agent | hermes-webui |
|---|---|---|
| OC 改动量 | **1 个补丁,~70 行,1 文件**(dispatcher handoff 钩子) | **21 commit,16 文件,~5400 行**(kanban-graph DAG、team 面板 P1-P4、pure-chat) |
| 存哪 | `infra/build/patches/*.patch`(**进本仓库**) | fork 的 `oc-deploy` 分支(进 `CarterShi01/hermes-webui`,**不进本仓库**) |
| vendor checkout | 干净上游 tag(**无** OC commit) | `oc-deploy` 分支(**含** OC commit) |
| up.sh 怎么做 | build 前 `git apply` 幂等打补丁 | 直接 build `oc-deploy` 工作树(无 patch 步) |
| 升级形态 | patch-only(pin 是干净上游祖先,零冲突) | `git merge upstream/master` 解冲突 |

**判据:少量、微创、单 PR 可提 → 补丁**(pin 保持干净上游祖先,升级 patch-only);**大量、多功能、持续演进的分叉 → fork 分支**(拿到 git 三方合并;升级 = merge upstream 解冲突;还能按 feature 单独提上游 PR,如 kanban-graph)。5400 行塞进一个 `.patch` 每次升级都会大面积冲突、无法维护,所以 webui 走 fork;反之 70 行的钩子不值得养一个分叉。**两者本质一致:改动都在 OC 侧可追踪、可在重 clone 后重放,都不在原地改 vendored 副本。** 迁社区时:agent 补丁一删/一 PR 即净;webui 按 feature 逐个上游 PR 退役。

---

## 关键事实(真实上游行为,曾踩过的坑)

1. **hermes-webui 不走 HTTP API**:它把 agent **进程内**跑起来,靠**共享 home(`./hermes-home`)+
   只读挂载 agent 源码(`hermes-agent-src`)**,没有 `HERMES_API_URL`。三服务的「互通」是共享卷/网络。
2. **没有 `/v1/runs/{id}/approval` HTTP 审批端点**:HITL 不靠它,用 Hermes 原生 `clarify` 工具
   (见 [docs/claude-code.md](docs/claude-code.md))。
3. **推理 router 是个功能区**:`external/router/` 下按组件分目录(`cli-proxy-api/` = 计量 key 路由;
   `oauth-haiku-shim/` = 订阅 OAuth→Haiku 走 Max)。见 [external/router/README.md](external/router/README.md)。
4. **env 消毒**:大脑(`hermes-home/.env`)**绝不带** `ANTHROPIC_API_KEY/BASE_URL` 等会绕过 router 的键;
   所有 provider 凭证只在 router 功能区(`external/router/cli-proxy-api/config.yaml` 等,gitignore)。
5. **大脑记忆 = `hermes-home/memories/{MEMORY.md,USER.md}`**;`hermes-home` 是 Hermes 的原生 home,
   直接挂宿主目录并就地 git 备份。
6. **Infra 协议 = `infra/core/` 声明 + `infra/api.py` 唯一读门**:Machine 是节点,Hand 是具体执行席位,
   Agent 是 Team/A2A 逻辑身份;目录和操作入口见 [infra/README.md](infra/README.md)。

---

## 启动

前置:Docker + Docker Compose。

```bash
cd one-creator

# 1) 大脑 .env(消毒纪律的落点;大脑侧无需真实 key,key 都在 router)
cp hermes-home/.env.example hermes-home/.env

# 2) router 配置(含真实 provider key;config.yaml 已 gitignore)
cp external/router/cli-proxy-api/config.example.yaml external/router/cli-proxy-api/config.yaml
#    编辑 external/router/cli-proxy-api/config.yaml,把 REPLACE_WITH_*_API_KEY 换成真实 key:
#    - brain-model 默认走 Anthropic 计量 key(claude-sonnet-4-6)—— 大脑要可靠调工具,用强通用模型
#    - 腾讯 LKEAP(tc-code)、OpenAI(gpt-4o)、订阅(claude-sub)为备用通道,可选填

# 3) 对齐宿主 UID/GID(让写回 ./hermes-home 的文件归你)
export UID=$(id -u) GID=$(id -g)

# 4) build + 起全部服务(2 个 build:hermes-agent/webui;其余钉 digest 直拉:cli-proxy-api/oauth-haiku-shim/silverbullet/playwright-mcp)
./infra/infra-ops/up.sh        # 取代裸 `docker compose up -d --build`

# 5) 接通 gateway 健康探针(消除 webui 假 "Gateway not running";幂等,缺 API_SERVER_KEY 会自动生成)
./infra/infra-ops/ensure-api-server.sh
```

看板:打开 http://127.0.0.1:8787 ·
notebook 编辑器(SilverBullet):打开 http://127.0.0.1:3000 ·
公网开放见 [docs/remote-access.md](docs/remote-access.md) · CC 接入见 [docs/claude-code.md](docs/claude-code.md)。

### notebook 编辑器(SilverBullet,Phase 1)

知识中枢 `notebook` 的人用窗口。SilverBullet 把 notebook 当 **space**(`./notebook:/space`),
**纯 md 文件就是唯一真身**——你在 http://127.0.0.1:3000 编辑、手经 `/notebook` 读写、大脑直读,**都是同一份**(真 single-source),
改动随现有备份 cron 进 `oc-brain-bus`。设计与后续(多模态分层、Phase 2)见 [docs/notebook-architecture.md](docs/notebook-architecture.md)。

- **localhost 默认免鉴权**;公网开放走**子域名** `notebook.enjoyapier.cloud`(SB 不支持子路径)+ 安全层(`SB_USER` + IP 白名单/mTLS),见 [docs/remote-access.md](docs/remote-access.md)。
- SB 以宿主 `UID:GID` 运行以读写 notebook → 起栈前照常 `export UID=$(id -u) GID=$(id -g)`。

### 日常入口:手(CC)为主座舱,大脑 webui 为仪表盘(ADR 0020)

**交互以手为核心,决策以脑为核心。** 平时你**在项目目录里开 CC**(主座舱)干活——发起目标、
执行、审批都闭合在手上;`plan_request` 让大脑①草拆出 DAG(不落卡)、你在 CC 里审、`plan_commit`
由大脑落卡;`consult` 随手问"派给谁/有没有这能力"。**大脑 webui 退为仪表盘**:看
看板 + DAG,不再是聊天座舱。

```bash
team/scripts/oc-cc.sh founder   # 一次:把你的 CC 接到座舱面(orchestrator :8932)
cd <你的项目目录> && claude      # 进去 my_work 拉活 / plan_request 发起目标(按目录自动 scope board)
```
接单的打工手/远程手用 `oc-cc.sh worker`(thin :8930,失明、不能 commit)。详见
`docs/inner-outer-loop-contract.md`「两类手」。

### 看板 / CLI:同一个大脑的另两个面

webui 和 CLI **跑的是同一个大脑** —— 都共享 `./hermes-home`(记忆 / profile / session)。
CLI 里聊的,看板里能看到,反之亦然。**换入口,不换脑。** hermes CLI 住在 `hermes-agent`
容器里;`oc chat` 只是免去手敲 `docker compose exec -it hermes-agent hermes …` 的长前缀,
参数原样透传(裸跑 = 进交互对话,默认子命令就是 `chat`)。

```bash
oc chat                 # 跟大脑交互对话
oc chat -p devops       # 指定 profile(角色)
oc chat --tui           # 全屏 TUI
oc chat -c              # 续接上一次 session
oc chat chat "看下今天的待办"   # 一次性问一句(可被管道/脚本调用)
oc chat profile list    # 任意 hermes 子命令:profile / kanban / cron / doctor …
```

有 TTY(人在终端)自动走交互 `-it`,被管道/脚本调用自动走非交互 `-T`。
想用 webui 容器里的 hermes:`OC_SERVICE=hermes-webui oc chat`。

### 记忆备份:Hermes 原生 cron(无自写 daemon)

备份不靠宿主脚本/systemd,而是 **Hermes 原生 cron 的 no_agent 模式**:一个脚本按时跑、零 LLM、零 token。
脚本 `hermes-home/scripts/backup.sh`(有改动就 commit + push,正常静默)和任务定义 `hermes-home/cron/jobs.json`
都随 notebook 版本化 → **换机器恢复 hermes-home,cron 任务自动回来**。

**一次性设置:**

1. **限权推送凭证**(不用你的主 SSH key):建一个 fine-grained PAT,Repository 只选 `oc-brain-bus`、
   **Contents: Read and write**;给该库开 **append-only**(禁 force-push/删除)。把 home 的 remote 切成它:
   ```bash
   git -C hermes-home remote set-url origin \
     https://x-access-token:<PAT>@github.com/CarterShi01/oc-brain-bus.git
   ```
   (PAT 落在 `hermes-home/.git/config`,`.git` 不进备份;容器内 cron 推送要用。泄露了吊销重发即可。)
2. **建 cron**:在 webui 跟大脑说一句即可 ——
   > 建一个 no_agent 定时任务 `hermes-home-backup`:每分钟运行,script 参数填 `backup.sh`,deliver 用 local,不用 LLM。

   大脑会调 `cronjob(action=create, schedule="* * * * *", script="backup.sh", no_agent=True, deliver="local")`。
   ⚠️ script 只填文件名 `backup.sh` ——Hermes 自动在 `$HERMES_HOME/scripts/` 下找,带 `scripts/` 前缀会变成
   `scripts/scripts/backup.sh` 报 Script not found。

`hermes-home/.gitignore` **默认 deny**:只跟踪 `memories/`、`cron/`、`plugins/`、`scripts/`、
`config.yaml`/`SOUL.md`;密钥(`.env`)/DB/缓存一律不进 git。

---

## 验证大脑跑起来

1. **看板能 chat**:http://127.0.0.1:8787 发一句话,大脑(Claude Sonnet,经 router)回复。
   - 报模型/认证错 → router 的 Anthropic key 没填或无效,`docker compose logs cli-proxy-api` 看路由。
2. **记忆落地 + 备份**:发"记住:<某事>"。大脑会主动调 memory 工具写入。宿主查:
   ```bash
   cat hermes-home/memories/USER.md             # 应出现刚记的条目
   git -C hermes-home log --oneline             # 应看到 `backup:` 提交(Hermes cron)并已 push
   ```
3. **对话备份**:🚧 **未建** —— `runlog-export` 尚未实现,`memories/runlogs/` 当前**没有落点**,
   别按「已经在自动归档」推理。意图与目标见 [docs/briefs/memory-plane-intent-and-goals.md](docs/briefs/memory-plane-intent-and-goals.md),
   卡在哪见 [docs/TODO.md](docs/TODO.md)。

跑通链条:**webui chat → 大脑推理(经 router → Anthropic)→ 写 memory → Hermes cron(backup.sh)git 提交+推送。**

---

## 目录

**约定:形态进目录,角色进文档。** 顶层按「谁的 + 什么形态(怎么消费)」切,**不**按角色(脑/手/
基础设施)切。原因:角色不物理聚拢 —— 一只「手」天然散在 *源码 + 调用它的 skill + 它干活的 workspace*
三处,装不进一个文件夹;能聚拢的只有「形态」,所以它当目录轴。角色是心智模型,留在 `CLAUDE.md`,不进目录名。

| 桶 | 形态 / 怎么消费 | 例 |
|---|---|---|
| `vendor/` | 第三方 · **源码**(我们 build) | hermes-agent(脑)、hermes-webui(看板) |
| `external/` | 第三方 · **预构建服务**(只配置,不 build),+ 包裹/补足它们的**薄 glue**;按**功能区**分目录 | router 功能区(`cli-proxy-api` + 自研 `oauth-haiku-shim`)、notebook/silverbullet(壳) |
| `hermes-home/` | **大脑运行时**(Hermes 原生 home) | config / SOUL / memories / skills / plugins / cron |
| `infra/` | **系统拓扑**(让系统跑起来:build/compose/deploy/operate)+ `core/` 声明(components/hands/machines)+ `infra-ops/doctor.py` 体检 | Dockerfile · nginx · up.sh · 副栈 compose · 系统体检(ADR 0058) |
| repo 根:`docs/` | **我们写的** 文档(记录四类 + runbook/reference) | 设计/ADR/手册 |
| `oc-hands-workspace/` | **手的产物**(脑之外) | 各项目代码仓 |

> 加新东西时只问一句:**「它是什么形态?」**(源码?预构建服务?大脑运行时?),不问「它是什么角色」。
> 所以不会"来一个三方就建一个一级目录" —— 同形态进同一个桶。

### 放置判据(决策树)

```
不是我们写的?
├─ 是,源码要 build          → vendor/(全 gitignore,按上方钉子重 clone)
├─ 是,预构建/只配置          → external/<功能区>/(功能区总览见 external/README.md)
└─ 否(我们写的)
   ├─ 给三方件打的补丁/overlay → infra/build/(patches/ 或 <svc>/ overlay)
   ├─ 包裹某功能区的薄 glue     → 跟功能区住 external/<区>/(如 oauth-haiku-shim 住 router/)
   └─ 其余(域代码)            → 对应域目录(team/ · workflows/ · docs/ …)
```

> `vendor/` 和 `external/` 同轴(**第三方所有权/生命周期**),`infra/` 是另一根轴上的普通域目录
> (**我们写的、让系统跑起来的代码**)——两者并存不是"不正交",是两根独立的轴各管各的事;
> 真正需要盯住不漂移的,是同一件东西只能落在其中一个,靠这棵决策树钉死。

```
one-creator/
  CLAUDE.md                  # 工作原则(每次会话第一道门)
  docker-compose.yml         # 服务:hermes-agent / hermes-webui(均 build)/ cli-proxy-api · silverbullet · playwright-mcp(钉 digest)
  external/                  # 第三方·预构建服务 + 功能区(router / notebook 壳);host 侧 config/状态
    router/                  # ★推理路由功能区★(按组件分目录,可替换);见 router/README.md
      README.md              # 功能区总览 + 各组件职责/来源
      cli-proxy-api/         # OSS·计量 key 路由(eceasy/cli-proxy-api,钉 digest)
        config.example.yaml  #   入库模板(无密钥);cp 成 config.yaml 填真实 key
        config.yaml          #   brain-model→Anthropic · 备用 tc-code/gpt-4o(gitignore)
        auths/  logs/        #   OAuth 凭证 / 日志(gitignore)
      oauth-haiku-shim/      # 自研 glue·订阅 OAuth→Haiku 走 Max(零依赖 py)
        oauth-haiku-shim.py  #   薄代理:注入 Bearer + oauth beta 头
        .shim.env.example    #   入库模板;.shim.env 放真实 token(gitignore)
    notebook/                # notebook「壳」槽位(可换壳);README 讲用法/配置/未来改源码
      README.md              # 当前=SilverBullet(钉 digest);space=notebook
      silverbullet/          # 当前壳的占位(SB 无宿主配置→空;预留未来宿主侧挂载)
    mcp/                     # ★手的 MCP 工具区★(按工具分目录,可替换);见 mcp/README.md
      README.md              # 功能区总览 + 注册法(写进 hermes-home/claude-code)
      playwright/            # OSS·浏览器自动化(microsoft/playwright-mcp,钉 digest;全 flag 配置→空占位)
  hermes-home/               # ★Hermes 原生 home★ 独立 git 仓库 → oc-brain-bus(默认 deny)
    config.yaml              # model→router · approvals.mode · terminal.cwd=/workspace(版本控制)
    SOUL.md                  # 大脑身份 + 路由(编码→claude-code skill)(版本控制)
    .env / .env.example      # env 消毒:.env gitignore · .env.example 版本控制
    scripts/backup.sh        # Hermes no_agent cron 调用:commit + push(版本控制)
    memories/  cron/         # 大脑记忆 + 定时任务(版本控制);runlogs/ 🚧 待建
  infra/                     # ★系统拓扑(ADR 0058)★ 让系统跑起来
    core/                    # 声明源:components.yaml(组件清单)· hands.yaml · machines.yaml(+ schema)
    build/                   # 镜像 overlay(hermes-agent/webui/lark-mcp)+ patches/(vendor 补丁)
    compose/                 # 副栈:derper · happy(独立生命周期,自持网络)
    deploy/nginx/            # nginx 站点配置(模板;conf 宿主侧权威)
    infra-ops/               # up.sh(两层 build)· doctor.py(体检)· gen-system-view.py · ensure-api-server.sh · learning-heartbeat.sh
  docs/                      # 记录(design/adr/research/product)+ 顶层 runbook/reference
  vendor/                    # 上游 fork 源码(gitignore,按上面 commit 检出)
```

> 心智模型(详见 CLAUDE.md):**一个常驻 Hermes / 默认一个 profile / 每项目一个 workspace**;
> 大脑全局记忆在 `hermes-home`,每个项目的代码+记忆在它**自己的 repo**(`oc-hands-workspace/<project>/`)。
