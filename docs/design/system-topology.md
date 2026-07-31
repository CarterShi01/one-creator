---
doc: design
title: "系统拓扑 — 五层异构模型 + Infra core/API/ops + doctor 体检 + 裸机恢复"
status: current
summary: "系统由什么组成怎么恢复:五层期望态 + Machine/Hand/Component 协议 + Infra 运维闭环 + 穿透分级"
canon: system-topology
adrs: ["0058", "0055", "0056", "0057", "0068", "0077", "0082"]
last_reconciled: "2026-07-31"
---

# 系统拓扑(system-topology)

> **本章 = "OC 这个脑由什么组成、怎么在一台新机器上重新长出来"的单一真相源。** 决策史 ADR 0058;
> "实际怎么跑"以 `infra/core/` 声明 + 代码为准;所有消费者只经 `infra/api.py` 读取。
> **本域 canonical**;无同域附属。

## 0. 一句话

OC 是**异构胶水**:同一系统混五种生命周期完全不同的东西,期望态本来散在五处。管理有效 = 把层次显式化
(五层模型)+ 把已在 team/docs 赢过两次的 **声明(`infra/core/`)→ 公用读边界(`infra/api.py`)→
生成(全景一页)/校验(`doctor` 漂移体检)** 第三次用到 Infra。各层保留原生管理机制,声明只存指针——
**联邦引用,不吞并**。

## 1. 五层异构模型(每层一个期望态权威)

| 层 | 里面是什么 | 期望态权威 | 原生管理机制 |
|---|---|---|---|
| **L0 宿主** | Machine · docker daemon · tailscale · host crontab(心跳/notebook 备份/watchdog)· socat systemd · nginx | `infra/core/{machines,components}.yaml` + crontab | 宿主 systemd/cron |
| **L1 常驻栈** | ~19 compose 服务(Brain MCP/看板/router/MCP/桥/otel);Task runtime 复用 Brain MCP,不新增服务 | `docker-compose.yml`(主栈)+ external 各功能区 compose(副栈,自持网络) | docker compose |
| **L2 容器内动态** | hermes per-profile gateway(s6)· 原生 cron(`hermes-home/cron/jobs.json` 7 job)· kanban dispatcher | `gateway_state.json` + `jobs.json`(原生已有) | s6-overlay / hermes gateway |
| **L3 跨机节点** | L3 承载机 · 北京暴露机 · Windows 开发机/VPS · 各机上的具体 Hand | `infra/core/{machines,hands}.yaml` + 各 runbook + tailnet ACL(gitignored `.local`) | tailscale ACL / 各机 |
| **L4 数据/状态** | hermes-home(git✓)· notebook(git✓)· kanban.db(**无备份**,TODO 在案)· Task Store · router config · creds | git 备份白名单 + `infra/core/components.yaml` | git / SQLite / 各自 |

> **关键洞察**:大部分层**已有原生期望态声明**(compose/jobs.json/gateway_state/ACL);缺的从来只是
> ① 一份跨层总清单 ② 对照清单查现实的医生。2026-07-03 Phase 0(gateway-default 停 9 天无人知)=
> 缺 L2 doctor 的直接代价。

## 2. infra/ 桶(形态 = 让系统跑起来)

按 OC 桶公理"形态进目录",Infra 把标准对象声明、公共读门与 build/compose/deploy/operate 分开:

```
infra/
  README.md                 桶说明 + 自动生成的五层全景
  api.py                    ★唯一公共读边界:校验、解析、统一资源投影
  core/                     ★标准协议声明
    machines.yaml           Machine:具体计算节点
    hands.yaml              Hand:某 Engine 在某 Machine 上的具体执行席位
    components.yaml         mechanism / hardware / account
    *.schema.json           三类声明的 Draft 2020-12 schema
  build/                    build:镜像 overlay(← 旧 docker/)+ patches/(← 旧 hermes-patches/,vendor 补丁同属 build 期)
  compose/                  run(副栈):derper.yml · happy.yml(独立生命周期,不进主 compose)
  deploy/                   run(公网面):nginx(← 旧 deploy/)
  infra-ops/                operate:up.sh · validate.py · doctor.py · gen-system-view.py · ensure-api-server.sh
  .state/                   doctor 等运行态缓存(gitignored)
```

**没有 `materialize/`**:三份 core 声明已经是可直接读取的运行协议,不存在 compile/apply 后才生效的第二形态。
`infra/api.py` 只做 schema/跨引用校验、深拷贝与统一投影,不生成另一份权威数据。

**根一级目录 11→9**:`scripts/`(杂物抽屉,解散)· `docker/` · `deploy/` · `hermes-patches/` · 副 compose · `.bak` 全消失。
**根留 `docker-compose.yml`**:业界标准发现位(prefer-standard-names)——任何人/agent 在根 `docker compose config` 零知识可用。

### 2.1 scripts/ 为什么解散(四种身份归位)

`scripts/` 按"是脚本"这个**文件类型**攒 = 轴错(OC 桶轴是形态)。它是 team 早立的"永不再有 scripts 筐"公理在根上没治的另一处。拆开三/四种身份各归正主:

| 旧 scripts/ 内容 | 真实身份 | 归位 |
|---|---|---|
| up.sh · ensure-api-server.sh · learning-heartbeat.sh | infra operate 动词 | `infra/infra-ops/` |
| notebook-{backup,fold-now,public-up}.sh · notion-import.py · mac/ | notebook 功能区宿主侧 glue | `external/notebook/` |
| lark-refresh.sh | lark 功能区 glue | `external/mcp/lark/` |
| oc | 产品前门(见 §4) | 并入 ADR 0055 `oc` 客户端 |

### 2.2 为什么不做 compose `include`(代码核验修正)

设计初稿曾拟用 compose `include:` 把 external 各功能区 compose 聚进主栈"一键起停"。**2026-07-03 核实各 compose 后否决**:agentgateway 把 `hermes-net` 声明为 **external 网络**(期望预存),rsshub/dmz-proxy/langbot 各自默认网络隔离——`include` 合进同一 project 会**改运行网络语义**(external-net 变自建、独立栈落进主 project 默认网),违反本章"联邦不吞并"不变式。故:
- **拓扑声明 = `infra/core/` 三类对象**(不是合并 compose);各功能区 compose **原地不动、自持网络**。
- **一键起停 = `infra/infra-ops/up.sh` 编排**(起主栈,按需起副栈),各栈保留自己的 `docker compose -f` 与网络拓扑。
- 这与"联邦记忆引用不吞并"、materialize 的 api 门"聚合不搬家"同构:门做索引,不改被索引者的运行语义。

## 3. Infra 协议与运维闭环

与 team(roster→gen→validate_roster)、docs(frontmatter→gen 索引→validate-adr,ADR 0057)同一模式,
但多一道强制公共读边界:

- **① `infra/core/`(声明)**:Machine、Hand、Component 各自有 schema。共享恢复字段仍是
  `name/layer/area/declared_in/critical/doctor/recovery`;真 IP、凭证与登录态不入库。
- **② `infra/api.py`(读门)**:验证三份 schema、全局名称唯一、Hand→Machine、Hand→Engine、
  Component 依赖和 Task backend surface;对外提供 `machines/hands/components/resources/resolve/task_backend_specs`。
  Brain、Cockpit projection 与 infra-ops **不得深读 YAML**。
- **③ `gen-system-view.py`(生成)**:`infra.api.resources()` → 按五层分组的全景表,等价 TEAM.md 之于 team。
- **④ `infra/infra-ops/doctor.py`(校验)**:对统一资源逐条查现实(`docker ps`/`crontab -l`/
  `hermes gateway list`/备份 commit 年龄/端口探活/env-map 对照),漂移即红 + lark 告警。
  **Phase 0 的 9 天停摆,在此设计下 = doctor 首日一行红。**
- **⑤ `infra-manager`(人机管理入口)**:创始人通过 profile 管理 Machine/Hand/Component;
  profile 编辑 core 声明并调用上述确定性工具。`infra-ops` 是工具层与 break-glass,不是另一套管理入口。
  founder 可在 Cockpit 显式管理模式直接调用,也可在 Hermes WebUI 使用;普通问答不会自动路由到它。
  它不取代 devops 的生产部署/事故执行。

> 与学习环心跳(ADR 0056)的分工:心跳保持独立(看门狗不与被看者同调度器);doctor 是更宽的日常全层体检。

## 4. 一个 oc 前门(消除同名冲突)

系统曾有两个 `oc`:旧 `scripts/oc`(docker exec 透传 hermes CLI,宿主聊天)+ ADR 0055 `oc` 客户端(join/sync/doctor,partner 安装)。合一:0055 客户端加 **`chat` 动词**(仅脑宿主 fast-path:docker 可用 + hermes-agent 在跑时透传;远端无脑处不提供)。用户面从此只有一个 `oc`。

## 5. 裸机恢复 = 清单投影

恢复 runbook 不是独立长文,是 **`infra/core/` 的投影**:按 L0→L4 逐层恢复,每层验收 = doctor 对应段落转绿。
**doctor 全绿 = 恢复完成**(可机检,不是"感觉装完了")。演练 = 一次性 VM 跑一遍、把缺步补回清单。

## 6. 能力注册表:产能视角(ADR 0068)

`infra/core/` 除了五层拓扑,还是**超级个体的产能存量清单**(ADR 0065 §4.4:基础设施 =
资源/产能能力的存量清单,只回答"我能调动什么",不回答"现在几个在跑")。标准对象边界:

- **Machine**:`machine://<name>`,具体计算节点;保存 platform、trust zone 与恢复方式。
- **Engine**:执行平台类型,例如 `claude-code/codex/hermes`;当前键由 `team/core/hands.yaml` 管理。
- **Hand**:`hand://<name>`,一个 Engine 在一台 Machine 上的**具体可调度执行席位**。同一 Codex
  装在两台机器上就是两个 Hand。Hand 通过 `machine_ref` 联邦引用 Machine,不复制机器身份。
- **Agent**:`agent://<name>`,Team/A2A 的逻辑执行者身份;它不是 Hand。Task 分派给 Agent,
  `TaskAttempt` 才记录 `executorRef + handRef`,Machine 再由 Hand 推导。
- **Component**:`infra://<name>`,只含 `mechanism/hardware/account`;Task backend provider 也是 Component。

`infra.api.resources()` 把三类协议投成 Cockpit 的五个读面:`machine/hand/mechanism/hardware/account`。
同一对象只声明一次,不为树形 UI 复制。

- **`category`**:Machine/Hand 由对象类型派生;Component 的封闭集是 `hardware/mechanism/account`。
- **`domain`**(仅 `category: mechanism` 填,机制内功能域,前期写死不做可配置):`scheduling`(调度·编排)·
  `knowledge-storage`(知识·存储)· `io-access`(接入·IO)· `routing`(路由·调用)· `runtime-substrate`
  (运行时基底——brain 核心运行时/宿主容器引擎,其余机制隐式坐落其上,不强塞进前四域)。
- **`presence`**(仅 `doctor.check: declared` 且无自动化手段核验的条目,自由文本人读,doctor 不解析):
  表达"在不在手上 / 还有没有额度"这类存量状态。承重硬件/账号直接进对应 Component 声明(不开 companion),
  非容器项用 `declared`,doctor 对 `declared` 返回 `skip`,不会误报。

**毕业门不变**:能力建设中 = 项目,建成承重 = 基建(§2 入选判据"换机必重建、坏了会疼"照旧是闸,
  硬件/账号也只登记承重项,防灌水)。

**`infra/infra-ops/infra_view.py`(声明读面,产能视角)**:经 `infra.api.resources()` 按
`category`(+`domain`)分组产出 Cockpit 基础设施 tab 的 read-model,两组同构字段——
说明书(`what/category/domain/layer/declared_in/recover_how`)+
管理指标(`presence/health/critical/freshness`)。`health` 直接 `import doctor` 复用 `run_check`,
零逻辑分叉;不改 `doctor.py` 的漂移检测与 `gen-system-view.py` 的拓扑全景(新条目自然出现)。
这是 cockpit 侧读取产能存量的**唯一入口**;dumper 侧接线不在本设计范围。

### 6.1 Task backend provider(ADR 0077)

Task 只定义 `TaskBackendPort`;具体 provider 的存在、健康与容量属于本域。provider 以
`infra/core/components.yaml` 的共享组件信封 + `task_backend` 专属块声明:

```yaml
- name: hermes-kanban
  provides: [task-backend]
  task_backend:
    driver: hermes-kanban
    protocol: oc-task-backend/v1
    capabilities: [submit, cancel, dependencies, attempts, events]
    surface_ref: hermes-webui://kanban
    depends_on_refs: [infra://hermes-agent, infra://kanban-db, infra://hermes-webui]
```

- `driver` 选择 Brain MCP adapter,不把 adapter 代码放 infra;
- Task 实例只存 `infra://hermes-kanban`,不复制本段配置;
- `hermes-kanban` 是逻辑能力 provider,不是新服务;它联邦引用现有 `hermes-agent`、`kanban-db`
  与 `hermes-webui`,不把三者配置再抄一份;
- AgentCard endpoint 仍由 Team 声明,Infra 不复制逻辑 Agent 身份;
- provider 校验统一由 `infra.api.validation_errors()` 执行,`infra-ops/validate.py` 只是薄 CLI。

## 7. 穿透分级:哪个界面允许被谁够到(ADR 0082)

拓扑回答「系统由什么组成」,本节回答「**其中哪些面允许被公网够到、经哪条通道**」。它与 ADR 0066 的
`exposure` **正交**:`exposure` 门控**数据 scope**(某项目正文能否出境),本节门控**界面通道**。

### 7.1 判据(三问,取最高命中档)

对**每一个界面 / 端点**(同一系统的不同面可以不同档)顺序问:

1. 能执行代码 / 持可复用凭据 / 能改 agent 未来行为(记忆·指令·skill·工作流)→ **执行档 execution**
2. 能写入会被人或 agent 消费的内容或状态 → **内容档 content**
3. 其余(只读,或写入只影响自身且内容本就已公开)→ **展示档 display**

**只看「被攻破拿到什么」,不看它现在放在哪、也不看它长得像不像后台。**

### 7.2 档位 → 通道 → 权限

| | 展示档 | 内容档 | 执行档 |
|---|---|---|---|
| 通道 | 公网直达 | 公网 + 身份代理(IAP),或 tailnet | tailnet ACL 直达,或私域代理操作(BFF) |
| 身份 | 无 / 单一 Bearer key | IdP 账号带 MFA(或等价登录会话) | tailnet 设备身份,或应用层准入 token |
| 授权 | 全有或全无 | 账号/组 × 路径/项目 scope,每请求重算 | ACL `tag → tag:port` 单端口 + 私域面门(工具白名单) |
| 审计 | 反代日志(无身份) | 带身份的访问日志 | 私域侧逐调用,可追到具体的手 |
| 撤销 | 换 key | IdP 停用即时 | 吊销设备 key 即时;准入清单 ≤10 分钟 |

**Tailscale 本身就是一种身份感知代理**,且已在跑 —— 降摩擦优先级恒为:①把终端拉进 tailnet →
②私域代理操作 → ③才考虑 IAP 上公网。**先把人拉进来,再谈把服务推出去。**

### 7.3 执行档上公网的五条硬条件(AND,缺一不可)

①公网侧只是转发面(执行本体留私域)· ②公网侧零数据副本 · ③到私域单端口 ACL(非网段/通配)·
④应用层准入且公网只持 hash 不持明文 · ⑤私域侧独立面门 + 逐调用审计,撤销 ≤10 分钟。

公网手面网关(ADR 0072)五条**全占**,故其公网存在是通过了显式门,不是先例;`hermes-webui`
**一条不占**(它是执行本体、同机持 hermes-home 全量与工作区写权、单因素静态密码、无面门无审计)
→ **不因跳转需求上公网**。执行档的 agent UI 另有一条不随只读权限消失的风险:**prompt injection**。

### 7.4 跳转纪律(Cockpit → 二级系统)

- 只存**语义 surface ref**(如 `infra/core/components.yaml` 的 `surface_ref`),**不存 href**;
  ref → URL 的映射是**部署期 registry**,不由 LLM 合成。
- 目标 ≥ 内容档时,链接只在该终端可达时点亮;不可达给可复制 URL + 降级说明,**不伪造可达链接**。
- 链接不携带凭据,**token 绝不进 URL**;`target=_blank` 配 `rel=noopener noreferrer`;
  host 与 scheme 走白名单(快照里的 ref 是数据,直接进 href = open redirect / `javascript:` 注入面)。

## 关键不变量 / 边界

- **联邦引用不吞并**:`infra/core/` 只存 `declared_in`/对象引用;各层原生机制(compose/s6/crontab/ACL)是权威,声明是索引。
- **消费者只经 API**:Brain/Cockpit/infra-ops 不深读 `infra/core/*.yaml`;目录拆分不泄漏为消费契约。
- **Agent/Hand 不混**:Agent 是逻辑身份,Hand 是具体席位,Machine 只从 Hand 推导;Task 不复制 MachineRef。
- **doctor 只读不改**:体检报告漂移,不自动修(修是人/runbook 的事;自动修 = 又一个可能坏的执行面)。
- **根 compose 是标准发现位**:`docker-compose.yml` 永远在根,瘦成 include 入口,不搬。
- **不留兼容 shim**:旧路径迁完即删,check_doc_drift deny 防复活(初级阶段拍板)。
- **kanban.db 无备份是已声明的已知状态**(创始人定夺留 TODO),不是遗漏。
- **Task backend provider 归 Infra,backend port 不归 Infra**:需求接口由 Task 域定义,实例由本域声明,运行 adapter 由 Brain MCP 承载。
- **穿透分级按爆炸半径判,不按位置类比**:「某个面已经在公网 ⇒ 另一个面也可以」不成立;执行档要上公网只有 §7.3 五条硬条件一条路。
