---
doc: design
title: "系统拓扑 — 五层异构模型 + infra/ 桶 + system.yaml 清单 + doctor 体检 + 裸机恢复"
status: current
summary: "系统由什么组成怎么恢复:五层期望态 + infra 三件套(声明/生成/校验)"
canon: system-topology
adrs: ["0058", "0055", "0056", "0057", "0068", "0077"]
last_reconciled: "2026-07-28"
---

# 系统拓扑(system-topology)

> **本章 = "OC 这个脑由什么组成、怎么在一台新机器上重新长出来"的单一真相源。** 决策史 ADR 0058;
> "实际怎么跑"以 `infra/system.yaml` + 代码为准。**本域 canonical**;无同域附属。

## 0. 一句话

OC 是**异构胶水**:同一系统混五种生命周期完全不同的东西,期望态本来散在五处。管理有效 = 把层次显式化
(五层模型)+ 把已在 team/docs 赢过两次的 **声明(`system.yaml`)→ 生成(全景一页)→ 校验(`doctor` 漂移体检)**
第三次用到 infra。各层保留原生管理机制,清单只存指针——**联邦引用,不吞并**。

## 1. 五层异构模型(每层一个期望态权威)

| 层 | 里面是什么 | 期望态权威 | 原生管理机制 |
|---|---|---|---|
| **L0 宿主** | docker daemon · tailscale · host crontab(心跳/notebook 备份/watchdog)· socat systemd · nginx | `infra/system.yaml`(声明)+ crontab | 宿主 systemd/cron |
| **L1 常驻栈** | ~19 compose 服务(Brain MCP/看板/router/MCP/桥/otel);Task runtime 复用 Brain MCP,不新增服务 | `docker-compose.yml`(主栈)+ external 各功能区 compose(副栈,自持网络) | docker compose |
| **L2 容器内动态** | hermes per-profile gateway(s6)· 原生 cron(`hermes-home/cron/jobs.json` 7 job)· kanban dispatcher | `gateway_state.json` + `jobs.json`(原生已有) | s6-overlay / hermes gateway |
| **L3 跨机节点** | L3 承载机 · 北京暴露机 · Windows VPS(Codex/a-win/a-cu/a-browser)· Mac | 各 runbook + tailnet ACL(gitignored `.local`) | tailscale ACL / 各机 |
| **L4 数据/状态** | hermes-home(git✓)· notebook(git✓)· kanban.db(**无备份**,TODO 在案)· P1+ Task Store(计划,须先定备份)· router config · creds | git 备份白名单 + `system.yaml` 声明 | git / SQLite / 各自 |

> **关键洞察**:大部分层**已有原生期望态声明**(compose/jobs.json/gateway_state/ACL);缺的从来只是
> ① 一份跨层总清单 ② 对照清单查现实的医生。2026-07-03 Phase 0(gateway-default 停 9 天无人知)=
> 缺 L2 doctor 的直接代价。

## 2. infra/ 桶(形态 = 让系统跑起来)

按 OC 桶公理"形态进目录",infra = build + compose + deploy + operate 四个生命周期动词(桶内按动词,同 materialize 家法):

```
infra/
  README.md                 桶说明 + 全景指针
  system.yaml               ★declare:五层组件清单(唯一新声明源)
  build/                    build:镜像 overlay(← 旧 docker/)+ patches/(← 旧 hermes-patches/,vendor 补丁同属 build 期)
  compose/                  run(副栈):derper.yml · happy.yml(独立生命周期,不进主 compose)
  deploy/                   run(公网面):nginx(← 旧 deploy/)
  ops/                      operate:up.sh · doctor.py · gen-system-view.py · ensure-api-server.sh · learning-heartbeat.sh
```

**根一级目录 11→9**:`scripts/`(杂物抽屉,解散)· `docker/` · `deploy/` · `hermes-patches/` · 副 compose · `.bak` 全消失。
**根留 `docker-compose.yml`**:业界标准发现位(prefer-standard-names)——任何人/agent 在根 `docker compose config` 零知识可用。

### 2.1 scripts/ 为什么解散(四种身份归位)

`scripts/` 按"是脚本"这个**文件类型**攒 = 轴错(OC 桶轴是形态)。它是 team 早立的"永不再有 scripts 筐"公理在根上没治的另一处。拆开三/四种身份各归正主:

| 旧 scripts/ 内容 | 真实身份 | 归位 |
|---|---|---|
| up.sh · ensure-api-server.sh · learning-heartbeat.sh | infra operate 动词 | `infra/ops/` |
| notebook-{backup,fold-now,public-up}.sh · notion-import.py · mac/ | notebook 功能区宿主侧 glue | `external/notebook/` |
| lark-refresh.sh | lark 功能区 glue | `external/mcp/lark/` |
| oc | 产品前门(见 §4) | 并入 ADR 0055 `oc` 客户端 |

### 2.2 为什么不做 compose `include`(代码核验修正)

设计初稿曾拟用 compose `include:` 把 external 各功能区 compose 聚进主栈"一键起停"。**2026-07-03 核实各 compose 后否决**:agentgateway 把 `hermes-net` 声明为 **external 网络**(期望预存),rsshub/dmz-proxy/langbot 各自默认网络隔离——`include` 合进同一 project 会**改运行网络语义**(external-net 变自建、独立栈落进主 project 默认网),违反本章"联邦不吞并"不变式。故:
- **拓扑单一声明 = `system.yaml`**(不是合并 compose);各功能区 compose **原地不动、自持网络**。
- **一键起停 = `infra/ops/up.sh` 编排**(起主栈,按需起副栈),各栈保留自己的 `docker compose -f` 与网络拓扑。
- 这与"联邦记忆引用不吞并"、materialize 的 api 门"聚合不搬家"同构:门做索引,不改被索引者的运行语义。

## 3. infra 三件套(声明 → 生成 → 校验)

与 team(roster→gen→validate_roster)、docs(frontmatter→gen 索引→validate-adr,ADR 0057)同一模式:

- **① `infra/system.yaml`(声明)**:每组件一条,不论层。字段 = `name/layer/area/declared_in(指针)/critical/doctor(check)/recovery(how+data)`。入选判据:**换机必重建、或坏了会疼**;纯派生物(.gen/bundles)标 rebuildable。真 IP 符号占位,实值走 gitignored `.local`。连"kanban.db 无备份"这个事实本身也是一条声明。
- **② `gen-system-view.py`(生成)**:system.yaml → 系统全景一页(按五层分组的表)= "看起来非常有效"的那个东西:任何时刻一页看全组成/在哪声明/怎么恢复。等价 TEAM.md 之于 team。
- **③ `infra/ops/doctor.py`(校验)**:逐条对照 check 查现实(`docker ps`/`crontab -l`/`hermes gateway list`/备份 commit 年龄/端口探活/env-map 对照),漂移即红 + lark 告警(复用心跳通道)。**Phase 0 的 9 天停摆,在此设计下 = doctor 首日一行红。**

> 与学习环心跳(ADR 0056)的分工:心跳保持独立(看门狗不与被看者同调度器);doctor 是更宽的日常全层体检。

## 4. 一个 oc 前门(消除同名冲突)

系统曾有两个 `oc`:旧 `scripts/oc`(docker exec 透传 hermes CLI,宿主聊天)+ ADR 0055 `oc` 客户端(join/sync/doctor,partner 安装)。合一:0055 客户端加 **`chat` 动词**(仅脑宿主 fast-path:docker 可用 + hermes-agent 在跑时透传;远端无脑处不提供)。用户面从此只有一个 `oc`。

## 5. 裸机恢复 = 清单投影

恢复 runbook 不是独立长文,是 **`system.yaml` 的投影**:按 L0→L4 逐层恢复,每层验收 = doctor 对应段落转绿。
**doctor 全绿 = 恢复完成**(可机检,不是"感觉装完了")。演练 = 一次性 VM 跑一遍、把缺步补回清单。

## 6. 能力注册表:产能视角(ADR 0068)

`system.yaml` 除了五层拓扑,还是**超级个体的产能存量清单**(ADR 0065 §4.4:基础设施 = 资源/产能能力的存量清单,
只回答"我能调动什么",不回答"现在几个在跑")。同一批原子**只存一次**,靠两个字段各投一个正交读面
(ADR 0065"一实体多切面"在 infra 内部的复用,§7 双组织维度永不合并进一棵树):

- **`category`**(五桶,封闭集,additive 新字段):`machine`(机器)· `hardware`(硬件)· `agent`(手,
  执行 engine——CC/Codex 这类;角色/经验管理仍在 `team/core/hands.yaml`,这里只登记产能存在,联邦指针不复制)·
  `mechanism`(脑的机制)· `account`(账号/凭证/额度)。
- **`domain`**(仅 `category: mechanism` 填,机制内功能域,前期写死不做可配置):`scheduling`(调度·编排)·
  `knowledge-storage`(知识·存储)· `io-access`(接入·IO)· `routing`(路由·调用)· `runtime-substrate`
  (运行时基底——brain 核心运行时/宿主容器引擎,其余机制隐式坐落其上,不强塞进前四域)。
- **`presence`**(仅 `doctor.check: declared` 且无自动化手段核验的条目,自由文本人读,doctor 不解析):
  表达"在不在手上 / 还有没有额度"这类存量状态。硬件 / 账号必进 `system.yaml`(不开 companion),
  非容器项用 `declared`,doctor 对 `declared` 返回 `skip`,不会误报。

**毕业门不变**:能力建设中 = 项目,建成承重 = 基建(§2 入选判据"换机必重建、坏了会疼"照旧是闸,
硬件/账号也只登记承重项,防灌水)。

**`infra/ops/infra_view.py`(声明读面,产能视角)**:按 `category`(+`domain`)分组产出 cockpit 基础设施
tab 的 read-model,两组同构字段——说明书(`what/category/domain/layer/declared_in/recover_how`)+
管理指标(`presence/health/critical/freshness`)。`health` 直接 `import doctor` 复用 `run_check`,
零逻辑分叉;不改 `doctor.py` 的漂移检测与 `gen-system-view.py` 的拓扑全景(新条目自然出现)。
这是 cockpit 侧读取产能存量的**唯一入口**;dumper 侧接线不在本设计范围。

### 6.1 Task backend provider(ADR 0077,P2 才落代码)

Task 只定义 `TaskBackendPort`;具体 provider 的存在、健康与容量属于本域。`system.yaml` 将以
共享组件信封 + `task_backend` 专属块声明 provider:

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
- AgentCard endpoint 仍由 Team 声明,Infra 只登记健康/容量联邦指针;
- P0 不提前改 `system.yaml`;P2 同时加 schema/validator/doctor 负例后才登记真实 provider。

## 关键不变量 / 边界

- **联邦引用不吞并**:system.yaml 只存 `declared_in` 指针;各层原生机制(compose/s6/crontab/ACL)是权威,清单是索引。
- **doctor 只读不改**:体检报告漂移,不自动修(修是人/runbook 的事;自动修 = 又一个可能坏的执行面)。
- **根 compose 是标准发现位**:`docker-compose.yml` 永远在根,瘦成 include 入口,不搬。
- **不留兼容 shim**:旧路径迁完即删,check_doc_drift deny 防复活(初级阶段拍板)。
- **kanban.db 无备份是已声明的已知状态**(创始人定夺留 TODO),不是遗漏。
- **Task backend provider 归 Infra,backend port 不归 Infra**:需求接口由 Task 域定义,实例由本域声明,运行 adapter 由 Brain MCP 承载。
