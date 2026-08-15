---
doc: design
title: "安装与分发平面 — Team 编译 · distribution 分发 · oc 客户端动词"
status: current
canon: install-distribution
adrs: ["0094", "0055", "0040", "0013", "0007", "0034", "0036", "0064"]
last_reconciled: "2026-08-15"
---

# 安装与分发平面(install plane)

> **本章 = "OC 怎么装到任何一台机器的任何一只手上"的单一真相源。**
> 覆盖三件事:① 极简 UX(`oc` 客户端动词);② client–server 分发模型(Team 编译器 + 顶层 `distribution/`,git 退役运输队);③ `team/materialize/` 引擎库化(api 唯一公共门 + 全仓消费者走门)。
> 与邻居分工:接入语义(锚/两动词/惰性前置)→ [`onboarding.md`](onboarding.md)(**语义不变,本章只换壳与运输**);平台投影机制 → [`platform-projection.md`](platform-projection.md);目录级结构 → [`team-layout.md`](team-layout.md)。决策史:ADR 0055(本章主 ADR)、0040(锚驱动接入)、0013(跨机物化+版本戳)、0007(per-platform adapter)。

---

## 0. 一页结论

- **心智模型:client–server 产品,不是"仓库+脚本"。** 脑 = 编译器 + 分发服务器(装备从脑拉,与手连脑同一条信任线);手侧 = 一个哑客户端 `oc`(单文件,零 repo 依赖)。**git 退回它该在的位置——声明的版本控制(创始人侧),不再兼职运输队。**
- **UX 契约:partner 已登录 CC/Codex 桌面端为前提,则上手 = 一行 curl 装 `oc` + 一句 `oc join`。** 日常接入仍只有三个主动作:`join`(接入项目)/ `sync`(声明变了刷新)/ `doctor`(自检)；另有可选、默认关闭的 `oc run` 服务命名空间管理自动化Runner。founder本机走同一流程(脑=localhost),**无本地/远程分支**。
- **引擎库化:materialize 变成真正的库,开一扇门 `api`,全仓消费者(team-ops/brain-mcp/e2e/gateway)一律走门**,杀掉 `sys.path.insert` 硬捅 ×6、subprocess 调脚本、硬编码内部路径 ×20+ 这三类病灶。
- **安装终态逐字节不变(铁律)**:本次只重构"怎么送达、怎么封装",**不动内部使用逻辑**(squad/gate/热加载/enable-disable = 踩坑定型方案,ADR 0038/0039/0040 语义原样继承)。验收 = apply 产物 `diff -r` 为空。

## 1. UX:两条命令,完(从用户向内设计)

**前提:partner 已在自己机器登录 CC 或 Codex 桌面端**(自己的账号)→ 登录环节整个消失,`oc` 只做检测。

创始人发给 partner 的全部内容就一行:

```bash
curl -fsSL http://<脑>/oc | sh        # 装 oc(单文件,秒级)
```

partner 在项目目录里:

```text
$ oc join
  ✓ 检测到 Claude Code(已登录)
  ✓ 连上大脑 · 拉取装备 v3f8a12
  ✓ 装好:/do /next /learn /brain + 团队机制
  ✓ 项目已接入:my-project(board 已建)
  → 打开 claude:/do 提事,/next 处理轮到你的事
```

| 动词 | 干什么 | 语义来源(不变) |
|---|---|---|
| **`oc join [slug]`** | 接入本项目:建锚 + registry + board + 惰性确保机器前置(拉 bundle → apply) | = `oc-init`(ADR 0040 动词一) |
| **`oc sync`** | 声明变了刷新 env(对比脑端 manifest 版本,已最新则 no-op) | = `oc-init --fresh`(动词二) |
| **`oc doctor`** | 自检:脑连接 / 手检测 / 版本戳漂移 / MCP 注册 | 新增(收拢散装验证) |
| **`oc run <install|start|once|status|logs>`** | 安装/运行可选手侧pull Runner；复用这台机器自己的登录态、workdir与Driver，默认`enabled:false` | ADR 0094 · [`automation-runner.md`](automation-runner.md) |

- **配团队不在安装里**:`oc join` 只铺 substrate(命令/hooks/机制/连接),角色/能力由 `/do` 流程按项目需要顺手开启(command-surface §1)——**install ≠ configure**。
- **装Runner也不等于开Runner**:`oc join/sync`可随bundle无条件铺Runner制品，真正自动领卡仍要求本机`runner.yaml enabled:true`与WorkItem自动化门禁同时成立。
- session-start hook 对比脑端 manifest 版本(替代对比 git HEAD),落后 → 提示 `oc sync`。
- 登录纪律不变:**永远用自己账号,绝不拷他人 `.credentials.json`**(封号线,见 [[oauth-haiku-shim-caused-account-ban]])。

## 2. 分发模型:脑 = 编译器 + 分发服务器(为什么不用 git 运输)

```text
┌─ 脑机(唯一有 repo、唯一"聪明"的地方)──────────────────┐
│  team/core/(声明,git 管)                                │
│    ↓ compile(确定性:resolve → render → validate)        │
│  team/.gen/bundles/<hand>/bundle.tar.gz + manifest.json    │
│    ↓ distribution/(分发端点,只读 GET /bundle/<hand>)    │
└──────────────┬─────────────────────────────────────────────┘
               │ HTTP(tailnet 私域,与手连脑同一条信任线)
┌──────────────▼─────────────────────────────────────────────┐
│ 任意机器(founder 本机 / partner Mac / Windows Codex 盒子) │
│  oc CLI:join → 检测手 → 拉 bundle → applier → 自检        │
└─────────────────────────────────────────────────────────────┘
```

git-as-transport 的不优雅,和 HTTP-from-brain 为什么对:

| 维度 | git 运输(现状) | 从脑拉 bundle(目标) |
|---|---|---|
| partner 机器需要 | repo + git + GitHub 凭证 + 知道路径 | **只需能连一个端点**(私域手走 tailnet;公网手走公网端点 + 应用层准入,见 §2.1) |
| 权威一致性 | 分发绕经"第三方介质" | **分发跟随权威**(脑=单一真相源/单写者) |
| 版本 | repo SHA(源码≠制品) | **制品内容哈希**(`oc sync` 天然"已最新 no-op") |
| repo-less 机(Windows Codex 盒) | a-win 临时 ship(拓扑外) | 同一条正路(`oc join`) |
| 信任分区 | 需另行约束 | 私域端点在 tailnet;**公网端点靠应用层准入**;bundle **secret-free**(不变式,两端都守) |

**已决(2026-07-02 创始人拍)**:分发端点 = **brain-mcp 加一条只读 GET 路由**(手↔脑既有信任线、零新组件);agentgateway 备选弃(多一跳,bundle 请求本质是手↔脑契约的一部分)。

**同机 fast-path**:founder 本机(=脑机)上,`oc` 直读 `team/.gen/bundles/`(免 HTTP)——同一 bundle 契约,零网络依赖。**本地与远程是同一管线的近/远两端,不是两条管线**;远程 = 同一 bundle 送得更远。

### 2.1 公网端点(ADR-0064):同一条管线更远的一端

team 资源今天困在私域,**不是因为它本该私密,而是因为它与 Hermes 绑定**——上面那句"只需能连脑
(tailnet,本来就要)"对**公网上的手**不成立。故在私域端点之外**新增一个公网只读端点**,让任意机器
的手(CC/Codex 等)不必进 tailnet 也能 `oc join/sync`。

**切法:物化出去,治理留下。**

```text
私域(大脑)                                    公网(北京机)
  team/core/*.yaml   声明 = 真相源
  四类资源的治理 / meta Role(hand:hermes)
  一切【裁决】                    ──compile──▶  内容哈希 per-hand bundle ──▶ 只读端点 ──▶ 任意机器的手
                                  (物化产物)                                  ▲ 应用层准入
  ◀── 推荐(.oc-suggestions.json 台账)────────────────────────────────────────┘
```

- **不破"不做第三真相源"**:公网那份是**确定性编译的派生物**、内容寻址,不是声明源。
  真相与治理一寸未让(同 ADR-0062"投影不持真相"一条线)。**一份资源两个地方:真相在私域、产物在公网。**
- **准入换层**:tailnet 提供的是**网络层**准入;公网端点必须换上等价的**应用层准入**
  (客户端 key/token)。**`secret-free` 与准入两条不变式并存,缺一不可**——
  `secret-free ≠ 可公开`:bundle 含 skill/prompt/profile 正文,即思维资产本身。
- **范围**:bundle **全量可读**,不切"可公开子集"——子集边界算不准、随 team 演进不断返工,
  **漏切一次就是泄漏**;准入则是边界清晰、可测试、可吊销的一道机制。
- **写侧只收推荐**:公网不做裁决,建议经 team-suggestions 已有的 `.oc-suggestions.json` 台账回流,
  由大脑/创始人裁决(同 ADR-0063"公网写意图不写真相")。
- **部署**:北京机**一台机、两个独立服务**(Cockpit 面板 / team 资源服务),**代码同仓** `oc-cockpit`。
  不合并成一个服务:载体(git 快照 vs HTTP bundle)、受众(创始人一人 vs 其他的手)、
  内容量级(metadata-only vs bundle 全文)全不同,合并会让消毒边界糊掉。

## 3. 管线五段 + 三契约

```text
core/(声明) → ①resolve → ②render(per-hand)→ ③serve/transport → ④apply → live 手
                └──────── compile(脑机,纯函数)────────┘   (HTTP/本地)  (手机器)
```

hermes 不是特例:= `transport:none、apply:本机` 的退化实例(gen-profiles renderer + 脑机本地 applier),统一进同一管线。

**三个硬契约**(层与层之间的全部约定,可读性的真来源):

1. **compiler 契约**:纯函数、无网络副作用、只写 `.gen/`;同输入必同输出(内容哈希可验)。
2. **bundle 契约**:自足(含该手 applier + runtime 内容),不引用 repo 路径,secret-free by construction。
3. **applier 契约**:`apply(bundle_dir, target_dir)`,幂等,产物逐字节确定;**加一路新手 = 一个 renderer(脑侧)+ 一个 applier(客户侧),各一个文件**(继承 ADR 0007)。

## 4. 引擎库化:api 唯一公共门

### 4.1 依赖图证据(2026-07-02 全仓实测;病灶已修)

> 下表为重构前实测的病灶清单(**已修**,现状:`checkup.py:40` 现走 `api.render_profiles()` 经门;`e2e/cases/cc-collab.sh:53` 死路径已重写为查 `team/core/commands/next.md`)。证据保留作依赖图记录:

| 消费者 | 引用的内部 | 病灶(当时) |
|---|---|---|
| **team-ops**(8 文件) | roster_resolver · oc_usage · oc_paths · projector · gen-profiles · install-team.sh · hands.yaml | `sys.path.insert` ×6;`checkup.py:40` 曾 **subprocess 调 gen-profiles**(已修:现走 `api.render_profiles()`);裸读 yaml |
| **brain-mcp**(6 处非测试) | hands.yaml(team_tools)· resolve(reflux)· install-team.sh(learn-skill/promote)· `_paths.py` 引导 | 路径拼接 + subprocess |
| **e2e**(4 case) | resolve/assemble/render 内部路径 ×20+ · hooks · apply.sh | 硬编码路径;`cc-collab.sh:53` 曾是**死路径**(commands 迁 core 后没人通知它;已修:重写) |
| **gateway / workflows**(各1) | resolve | sys.path |
| ~~reference~~ | —(`materialize-method`/SQL "materialized" = 撞词) | 无代码依赖,不动 |

结论:所有消费者的需求归并后**只有 5 个动词 + 状态**;没人真的需要知道 `render/hermes/gen-profiles.py` 在哪——被迫知道,只因引擎没有门。

### 4.2 公共 API(唯一门)

```python
from materialize import api      # 经单一引导点;杀掉全部 sys.path.insert

api.model()                      # 解析好的团队模型(roster×resources,selector 已压平,已验证)
api.hands()                      # 引擎注册表(core/hands.yaml)
api.validate()                   # 一致性闸(validate_roster + doc drift)→ report
api.compile(hands=[...])         # 声明 → .gen 制品 + bundles;返回 manifest(内容哈希版本)
api.deploy(hands=[...])          # 让变更生效落到手(本机直 apply / 远端等 oc sync 拉)
api.paths / api.usage            # 运行态(oc_paths / oc_usage)
```

**耦合正名**:team-ops 最后一步"让 team 变更生效落手" = `api.deploy()` —— 耦合是应该的,但**耦合在契约上,不是文件路径上**。

### 4.3 消费者 rewiring

| 消费者 | 现在 | 改成 |
|---|---|---|
| team-ops `checkup.py` | sys.path ×4 + subprocess gen-profiles | `api.model()` / `api.compile(hands=['hermes'])` |
| team-ops `pipeline/apply` | 调 install-team.sh + gen-profiles 两脚本 | **`api.deploy()`** |
| team-ops `mcp/server` `usage/*` `recommend/*` | 裸读 hands.yaml / sys.path | `api.hands()` / `api.usage` / `api.model()` |
| brain-mcp `team_tools` / sourcing | 拼路径读 yaml、subprocess install-team | `api.hands()` / `api.deploy(hands=['hermes'])` |
| e2e 4 case | 硬编码内部路径 | 只打 CLI 动词与 api(死路径类 bug 绝种) |
| gateway `gen-gateway-config` | sys.path 捅 resolve | `api.model()` |

## 5. 目标目录(只动 materialize 内部;兄弟目录零搬家)

```text
team/
├── core/                    # 层0 声明 ★hands.yaml 迁入(引擎注册表=声明,与 roster/resources 平级)
├── materialize/             # Team 专属声明编译与过渡期 apply
│   ├── api.py               #   唯一公共门(§4.2)
│   ├── model/               #   resolve+validate(roster_resolver · manifest · validate_roster · drift)
│   ├── compile/             #   renderers:cc/ codex/ hermes/ views/(emit · projector · plugins · gen-profiles)
│   ├── state/               #   oc_paths · oc_usage(运行态,本就不是"resolve")
│   ├── serve/               #   兼容 shim；canonical 已在 distribution/
│   ├── client/              #   兼容 shim；canonical 已在 distribution/
│   ├── runtime/             #   hooks/ _shared/ launchers(内容,逐字节不动只搬位置)
│   └── tests/               #   selftest 与实现分离
├── team-ops/  eval/  reference/  docs/    # 位置不动;team-ops 只改 import 走 api
└── .gen/                    # 制品位不动(webui/brain 在消费)+ 新增 bundles/<hand>/
```

仓库级客户端与运输边界现为：

```text
distribution/
├── cli/oc                   # curl 安装的唯一 canonical OC 客户端
├── bundle/                  # build_bundle + 只读分发 server
└── tests/                   # repo/bundle apply 等价性门
```

迁移映射(现 → 新):

| 现在 | 去处 |
|---|---|
| `resolve/roster_resolver.py` · `assemble/manifest.py` | `model/`(assemble 并入) |
| `check/*` | `model/validate.py` |
| `render/{emit,projector,plugins}.py` · `hermes/gen-profiles.py` | `compile/renderers/*` |
| `views/*` | `compile/renderers/views.py` |
| `resolve/{oc_paths,oc_usage}.py` | `state/` |
| `install/install-team.sh` | **溶解**(hermes renderer + 本机 applier + `api.deploy()`);过渡期留 shim |
| `install/oc-init.sh` · `compile/dispatch.sh` · `render/cc/{cc.sh,oc-cc.sh,oc-init.sh}` | `client/oc` 动词 CLI |
| `render/{cc,codex}/apply.sh` | `client/appliers/{cc,codex}.sh`(抽成纯 apply,resolve 移回脑侧 render) |
| `render/cc/hooks/` · `render/_shared/` | `runtime/`(**diff -r = 空** 为验收门) |
| `render/cc/selftest_*` 等 | `tests/` |
| `render/hands.yaml` | `core/hands.yaml` |
| Codex a-win 临时 ship | 退役(盒子 `oc join` 拉 bundle) |

## 6. 不变式(防漂移)

- **安装终态逐字节不变**:任意机器 apply 后的手侧终态 == 今天本地 CC 装完的终态。内部使用逻辑(squad 门/oc-gate/全加载+运行期收窄/enable-disable 即时生效)**零改动**——ADR 0038/0039/0040 语义原样继承,本章只管"怎么送达"。
- **接入语义继承**:锚 `.oc/project` 仍是唯一 opt-in 真相;`oc join/sync` = ADR 0040 两动词换壳。
- **api 是唯一门**:engine 内部路径不再出现在任何消费者代码里(CI 可 grep 守:materialize 内部路径的仓外引用 = 红)。
- **bundle secret-free**(不变式,两端都守;公网端点处它是**唯一的内容侧防线**,须有 CI 守);
  分发端点:**私域在 tailnet,公网端点靠应用层准入**(ADR-0064,见 §2.1);worker 默认连 :8930 失明面。
- **登录 = 各机自己账号**,工具只检测、绝不搬运凭证。
- **compile 纯函数**:引擎不碰网络/运行态;deploy 才有副作用。
- **绝不为远程改本地**:同机 `oc join` 终态 == 今日 `oc-init` 终态;`api.deploy(hermes)` 产物 == `install-team.sh` 产物(逐字节);plain `claude` 本地用法零变化。迁移四步中**第 1–2 步只在本地全绿后,第 3 步才上远程分发**——本地(同机 CC)与 hermes(transport:none 退化实例)是管线默认路径,先于远程被验证。

## 7. 迁移四步(每步独立可验)

| 步 | 内容 | 验收门 |
|---|---|---|
| **1 建门** | 新增 `api.py`(薄转发到现有文件,零搬动)→ 全部消费者改走 api(一类消费者一个 commit) | 行为零变;全 selftest + e2e 绿 |
| **2 搬内脏** | materialize 内部按新树重排;消费者零感知 | apply 产物 `diff -r` 空;selftest 绿 |
| **3 上分发** | serve/(bundle+端点)+ `client/oc`(join/sync/doctor) | founder 本机 + 一台远端全流程走通 |
| **4 收尾** | hands.yaml 迁 core;install-team 溶解(shim 过渡);e2e 改打 CLI/api;README 头部旧路径批量修 | validator/CI 全绿;shim 到期删除 |

## 8. 范围 / 非目标

- **非目标**:team-ops / eval / reference 的目录与职责(三者正交,team-layout §2.1);内部使用逻辑(squad/gate/热加载);角色/资源声明协议(team-core-protocol);A2A/投影语法(team-meta-model)。
- **分发端点决策不变(2026-07-02)**:bundle由brain-mcp只读GET路由分发。
- **`oc run`结论已被后续事实取代(2026-08-06,ADR 0094)**:它已经作为可选服务命名空间进入`oc`，但不取代plain `claude`/`codex`交互体验。`join/sync/doctor`仍是接入三主动作，`run`只管理无人值守消费。
- **源码归属与安装归属分开**:Runner Core已在顶层`runner/`，Team materialize仍把它编进同一bundle并装到`~/.oc/runner/`。该迁移保持命令、配置、服务名、默认关闭与本机登录态复用，见[`automation-runner.md`](automation-runner.md) §1.3。
- **本机登录态不进bundle**:用户在哪台已登录CC/Codex的机器启用相应Driver，Runner就复用那台机器自己的程序化凭证与workdir；Brain和分发服务器都不接触凭证。

## 9. 代码锚点

- 现状入口:`team/materialize/install/{install-team.sh,oc-init.sh}` · `compile/dispatch.sh` · `render/{cc,codex}/apply.sh`
- 病灶实证:`team/team-ops/checkup.py:40-45`(subprocess+sys.path)· `e2e/cases/cc-collab.sh:53`(死路径)· `brain-mcp/domains/team/team_tools.py`(裸读 hands.yaml)
- 版本戳先例:`compile/cc/apply.sh:187-203`(git SHA 戳 → 改为 manifest 内容哈希)
- 决策:ADR 0055(本章)· 0040(接入语义,继承)· 0013(跨机物化,升级)· 0007(adapter 范式,继承)
