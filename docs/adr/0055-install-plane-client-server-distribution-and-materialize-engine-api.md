---
id: "0055"
title: "安装/分发平面:脑=编译器+分发服务器(bundle over HTTP,git 退役运输队)+ materialize 引擎库化(api 唯一门)+ oc 客户端动词"
status: accepted
date: 2026-07-02
decision: "OC 的安装链路改成 client–server 产品:脑机是唯一编译器与分发服务器(core 声明 → 确定性 compile → 内容哈希版本的 per-hand bundle → tailnet 私域 HTTP 端点);任何机器的手侧只有一个哑客户端 oc(join/sync/doctor),从脑拉 bundle 本地 apply。git 退回声明的版本控制,不再当跨机运输介质。materialize 库化:唯一公共门 api(model/hands/validate/compile/deploy/state),全仓消费者(team-ops/brain-mcp/e2e/gateway)一律走门;hands.yaml 升入 core 声明层;install-team.sh 溶解为 api.deploy()。安装终态逐字节不变,内部使用逻辑(squad/gate/热加载,ADR 0038/0039/0040)零改动。"
why: "现状把 git 仓库当分发介质,导致 partner 机器需要 repo/git/凭证/路径知识——开发者视角泄漏给用户;同时 materialize 无公共接口,全仓消费者 sys.path 硬捅内部 ×6、subprocess 调脚本、硬编码路径 ×20+(commands 迁 core 后 e2e/cc-collab.sh:53 已成死路径 = '路径即 API'的必然结局)。脑本来就是单一真相源且手本来就要连脑——分发跟随权威,装备从脑拉走同一条信任线,partner 上手收敛为一行 curl + 一句 oc join。"
design_refs: ["install-architecture"]
deciders: [founder, architect]
consulted: [dev]
informed: [pm, qa, devops]
tags: [architecture, install, distribution, client-server, materialize, api, ux, glue-only, as-code]
project: "one-creator"
agent: claude-code
model: claude-fable-5
session: "2026-07-02 团队矩阵盘点 → Codex 侧能力接入 → 远程/本地安装流程架构重设计(从 partner UX 向内)"
trigger: "founder 要求:①远端/本地安装流程整体重设计 + 极简 UX(partner 已登录 CC/Codex,一条命令用起来);②内部使用逻辑(踩坑定型)零改动;③materialize 代码分层抽象整体重排,team-ops 等消费者允许一并理顺;④'用 git 当运输有点不优雅'"
supersedes: null
superseded_by: null
depends_on: ["0007", "0013", "0034", "0036", "0040"]
related_to: ["0038", "0039", "0045", "0047", "0015", "0016"]
kanban: ""
---

# 0055. 安装/分发平面:client–server 分发 + materialize 引擎库化 + oc 客户端

> **一句话(Y-statement)**:在"OC 要让对系统一无所知的 partner 在任意机器(本地/远端 × CC/Codex)一键用起来"的诉求下,面对"安装链路继续骑 git 仓库+散装脚本,还是改成产品化的 client–server 分发"这一问,我们决定 **让脑当编译器+分发服务器(per-hand bundle、内容哈希版本、tailnet 私域 HTTP 端点),手侧收敛为一个哑客户端 `oc`(join/sync/doctor),并把 materialize 库化为唯一公共门 `api` 供全仓消费者走门**,放弃"git 当跨机运输介质"与"消费者直捅引擎内部路径"两条现状路,以达成 **partner 一行 curl + 一句 `oc join` 上手、加一路新手=renderer+applier 各一文件、耦合收敛到契约**,接受 **一次全仓消费者 rewiring(team-ops 8 文件/brain-mcp 6 处/e2e 4 case)与分发端点新增一条只读路由** 的代价;安装终态逐字节不变、内部使用逻辑(ADR 0038/0039/0040)零改动是本决策的硬边界。

## 为什么 / 取舍

### 背景与问题

1. **UX 债**:上手要面对 `install-team.sh` / `oc-init.sh` / `dispatch.sh` / `cc.sh` / `oc-cc.sh` 等 6+ 脚本、需要 repo+git+路径知识;Codex(Windows 盒子,repo-less)只能靠 a-win 临时 ship——"远程"不是一等公民。
2. **封装债**(2026-07-02 全仓依赖实测):materialize 无公共门 → team-ops(8 文件,含 `checkup.py:40` subprocess 调 gen-profiles、sys.path.insert ×6)、brain-mcp(6 处)、e2e(硬编码内部路径 ×20+,`cc-collab.sh:53` 已死)、gateway/workflows 各 1,全部直捅内部。内部一挪、引用即断且断得无声。
3. **运输债**:git 当分发介质 = partner 机器被迫成为"开发机"。而脑已是单一真相源、手本来就连脑——分发不跟随权威,反绕第三方介质。

### 决策要点

- **client–server**:脑机 compile(纯函数,core→`.gen/bundles/<hand>/`,manifest 版本=内容哈希)+ serve(只读 GET,tailnet 私域);手侧 `oc` 拉 bundle 本地 apply。founder 本机同流程(脑=localhost),无本地/远程分支。
- **UX 契约**:前提 = partner 已登录自己的 CC/Codex(凭证绝不搬运,封号线);上手 = `curl …/oc | sh` + `oc join`;动词语义继承 ADR 0040(join=oc-init 接入,sync=--fresh 刷新),doctor 新增;install ≠ configure(配队照旧 `/team enable`,不预装角色)。
- **引擎库化**:`api.{model,hands,validate,compile,deploy,paths,usage}` 为唯一门;内部重排为 model/compile/state/serve/client/runtime;**team-ops"最后一步落手"正名为 `api.deploy()`**——耦合应该存在,但耦合在契约不在路径。
- **hands.yaml 迁 core/**:引擎注册表是"有哪些手"的声明,与 roster/resources 平级;core 就此成为完整声明层。
- **三契约**:compiler 纯函数 / bundle 自足且 secret-free / applier 幂等且逐字节确定;加一路手 = renderer + applier 各一文件(继承 0007)。

### 放弃的备选

- **git-pull 到每台手机器**:partner 需 repo/git/GitHub 凭证;repo-less 机(Windows Codex)永远走不通;版本=源码 SHA 而非制品。保留 git 为声明版本控制。
- **消费者继续直捅内部(只加 shim)**:治标;"路径即 API"已实证会腐(cc-collab.sh 死路径)。
- **一次装全部角色进手**:上下文爆炸;且违背既有 install/configure 分离与 squad 按需 enable 的定型设计。
- **agentgateway 承担分发**(已弃,2026-07-02):多一跳;bundle 请求本质是手↔脑契约的一部分 → 挂 brain-mcp 只读路由。
- **`oc run` 启动动词进 v1**(已弃):plain `claude`/`codex` 即产品体验,第二种启动方式稀释"两条命令"承诺;founder 边角用途(切 :8930/:8932、无锚强开)留 `oc-cc.sh`。

### 代价 / 风险

- 全仓消费者 rewiring 一次性成本(缓解:迁移四步,第 1 步 api 薄转发零搬动、一类消费者一个 commit、selftest+e2e 全绿为门)。
- 分发端点是新的暴露面(缓解:只读 GET、tailnet 私域、bundle secret-free by construction、worker 面 :8930 失明不变)。
- 重构期双轨(旧脚本 shim 过渡,到期删除)。

### 验收(硬门)

1. **逐字节门**:重构前后 apply 到临时 HOME 的产物 `diff -r` = 空。
2. 全部现有 selftest(materialize/team-ops/brain-mcp)+ e2e 绿。
3. partner 流程实测:一台干净远端机(已登录 CC 或 Codex)`curl + oc join` 端到端走通。
4. CI 新增守门:materialize 内部路径的仓外引用 = 红(api 是唯一门)。
5. **同机/hermes 回归专项(绝不为远程改本地)**:脑机上 `oc join` 终态 == 今日 `oc-init` 终态;`api.deploy(hermes)` 产物 == `install-team.sh` 产物(逐字节);plain `claude` 本地用法零变化;迁移第 1–2 步本地全绿后才上第 3 步分发。

## 实现状态

分支 `feat/adr-0055-install-plane`(2026-07-02 实现;蓝图与迁移四步见 [`install-architecture.md`](../design/install-architecture.md)):

- ✅ **阶段1 api库化(目标③)**:`materialize` 包化 + `api.py` 唯一门(model/hands/validate/compile/paths/usage);
  全仓消费者(team-ops 8·brain-mcp 6·e2e 4·gateway·workflows)import 耦合清零,改走门。门④ `check_api_boundary.py` 机器守。
- ✅ **阶段3 分发层(目标①②)**:`serve/build_bundle.py`(自足 bundle + 内容哈希版本 + secret-scan)·
  `serve/bundle_server.py`(只读端点)· `client/oc`(join/sync/doctor,同机 fast-path / 远端 bundle 自动探测)。
  **逐字节门 PASS**:bundle-apply == repo-apply 手侧终态逐字节一致(`tests/selftest_bundle.py`)+ 端到端远端 oc join 实测。
- ✅ **阶段2(部分)**:运行态 `oc_paths/oc_usage` → `state/`。
- ✅ **阶段4a**:`hands.yaml` 升声明层入 `core/`(与 roster/resources 平级)。
- ✅ **阶段2 全 dir 重排**:`resolve/assemble/check`→`model/`、`render`→`compile/`、`views`→`compile/views/`;
  ~38 文件路径引用 + `_s` 兄弟目录 tuple 同步;subprocess 路径收口(门④ soft 4→1,余 1 = equip UI 串)。
  materialize 终态 = `api.py + model/compile/state/serve/client/tests/install`。
- 🔲 **余项(非目标)**:阶段4b install-team.sh 完整重写为 Python(`api.deploy()` shim 已建,足够)。
- 🔴 **硬门⑦/①(等创始人)**:brain-mcp GET 路由上线 · install-team 部署进 live · 远端盒子实测 · merge/push。
- 已决(2026-07-02 创始人):① 分发端点 = brain-mcp 只读 GET 路由;② `oc run` 不进 v1。
