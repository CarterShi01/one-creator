---
id: "0058"
title: "系统拓扑 as-code:infra/ 桶 + system.yaml 五层清单 + doctor 漂移体检 + 解散 scripts/ 抽屉"
status: accepted
date: 2026-07-03
decision: "把 OC 异构运行拓扑的管理套进已验证两次的『声明→生成→校验』模式(team/docs 用过):①建一级目录 infra/(形态=让系统跑起来:build/compose/deploy/ops),是并桶不是加桶——同时解散根上的 scripts/(杂物抽屉,违 team 自立的『永不再有 scripts 筐』公理)、并入 docker/(→infra/build)、deploy/(→infra/deploy)、hermes-patches/(→infra/build/patches)、副 compose derper/happy(→infra/compose),删 .bak;②infra/system.yaml=五层组件清单(L0宿主/L1常驻栈/L2容器内动态/L3跨机节点/L4数据),每组件一条声明(layer/area/declared_in 指针/critical/doctor/recovery),联邦引用不吞并各层原生管理机制(compose/s6/crontab 照旧);③infra/ops/doctor.sh=对照清单查现实、漂移即红+lark 告警(Phase 0 调度器停 9 天=doctor 首日一行红),gen-system-view.py 生成系统全景一页;④scripts/oc(宿主透传聊天)并入 ADR 0055 的 oc 客户端当 chat 动词,消除两个同名 oc;⑤裸机恢复=清单投影(L0→L4 逐层,doctor 全绿=验收);⑥防复活:旧路径入 check_doc_drift deny。根一级目录 11→9;根留 docker-compose.yml(标准发现位,瘦成 include 入口)。新 canon 域 system-topology。"
why: "OC 是异构胶水,同一系统混五种生命周期不同、期望态存五处的层级——但大部分层已有原生期望态声明(compose/cron jobs.json/gateway_state/tailnet ACL),缺的只是①跨层总清单②对照清单查现实的医生。2026-07-03 Phase 0 实证代价:gateway-default 停摆 9 天(备份/reflect/自进化全静默断供)无人知晓,正因无 doctor 对照 in-container 期望态。根目录同时积着 as-code 化最差的一块:scripts/=按『是脚本』攒的杂物抽屉(轴错——OC 桶轴是形态非文件类型),里面混着 infra ops 动词/notebook glue/lark glue/产品前门四种身份;docker/deploy/hermes-patches 各占一级目录却只 1-3 文件;两个同名 oc;一个 .bak 提交进 git。收拢是并桶(11→9)不是加桶。此模式(声明→生成→校验)在 team(roster→gen→validate_roster)和 docs(frontmatter→gen 索引→validate-adr,ADR 0057)已赢两次,infra 是最后一块未 as-code 化的地方,第三次用零学习成本。"
design_refs: ["system-topology"]
deciders: [founder, architect]
consulted: [dev, devops]
informed: [pm, qa]
tags: [architecture, infra, topology, as-code, doctor, disaster-recovery, glue-only, repo-structure]
project: "one-creator"
agent: claude-code
model: claude-opus-4-8
session: "2026-07-03 架构审查建议3(运行拓扑一处声明+裸机恢复)→ 全局设计(五层+infra三件套)→ scripts 解散追问 → 创始人拍板全实施"
trigger: "创始人采纳建议3并追问:①功能划分会不会被打乱 ②老散文件一起收 ③scripts 该融入 infra;定初级阶段可大改折腾"
supersedes: null
superseded_by: null
depends_on: ["0055", "0056", "0057"]
related_to: ["0015", "0016", "0036", "0049"]
kanban: ""
---

# 0058. 系统拓扑 as-code(infra/ 桶 + system.yaml + doctor + 解散 scripts/)

> **一句话(Y-statement)**:在"OC 是异构胶水、运行拓扑散在 8 个 compose+杂物 scripts 抽屉+多个跨机节点、
> 期望态存五处无总清单、Phase 0 实证单点停摆 9 天无人知"的背景下,面对"就地打补丁 / 引第三方编排平台 / 把已赢两次的
> 声明→生成→校验模式第三次用到 infra"三条路,我们决定**第三条**:建 `infra/` 并桶(同时解散 scripts/ 与并入
> docker/deploy/hermes-patches/副 compose,根 11→9)+ `system.yaml` 五层清单(联邦指针不吞并各层原生机制)+
> `doctor` 漂移体检(对照清单查现实、红即 lark 告警)+ 合并两个同名 oc;放弃"加第三方编排平台"(违 glue-only、
> 异构层非同质容器)与"就地补丁"(治标,Phase 0 已证盲区致 9 天停摆),以达成**一页看全系统由什么组成、
> 单点漂移当日可知、裸机恢复=清单投影且 doctor 全绿可机检验收、根目录形态自明**,接受**一次目录大迁移
> (引用 sweep + crontab 改路径 + e2e 验收)与一份新声明文件的维护**;不留兼容 shim(初级阶段,长痛不如短痛)。

## 为什么 / 取舍

**问题结构**:OC 的复杂不在服务数量,在**层级异构**——同系统混五种生命周期:L0 宿主(docker/tailscale/host cron)、
L1 常驻栈(compose ~19 服务)、L2 容器内动态(s6 per-profile gateway/原生 cron/dispatcher)、L3 跨机节点
(L3 承载机/北京/Windows/Mac)、L4 数据(hermes-home git✓/notebook git✓/kanban.db 无备份/router config 4-worktree 手同步)。
大部分层**已有原生期望态声明**,缺的是跨层总清单 + 对照现实的医生。Phase 0(gateway 停 9 天)= 缺 L2 doctor 的直接代价。

| 选项 | 为什么不 |
|---|---|
| A(选中)infra 三件套(声明→生成→校验)+ 并桶 | — |
| B 就地打补丁(单加 kanban 备份/单修 gateway) | 治标;Phase 0 已证"盲区"才是病根,不补可见性下次换个单点再停 |
| C 引第三方编排平台(k8s/nomad/backstage) | 违 glue-only + 小机器;异构层(宿主 cron/跨机节点/数据)非同质容器,平台按不进去 |
| D 只收文件不建校验(纯目录整理) | 生产端 agent 加速、回收端无机制 → 复发(docs 审计已是第二次踩;infra 无 doctor 同理) |

**并桶 vs 加桶(回应"会不会加乱")**:`infra/` 收 3 个迷你一级目录(docker/deploy/hermes-patches)+ 副 compose + 解散 scripts,
根一级目录**净减** 11→9。判据 = OC 桶公理"形态进目录":infra = 让系统跑起来的形态(build/compose/deploy/operate)。
`scripts/` 违此公理(按"是脚本"这个**文件类型**攒,不是形态)——恰是 team 早已立的"永不再有 scripts 筐"公理在根上没治的另一处。

**联邦不吞并(回应"会不会打乱功能划分")**:拓扑单一声明 = `system.yaml`(存 `declared_in` 指针不复制内容);
external 各功能区 compose **原地不动、自持网络**;各层保留原生机制(compose 管容器/s6 管 gateway/crontab 管宿主)。
= "联邦记忆,引用而不吞并"在拓扑层的同构应用。
> **修正(2026-07-03 核实各 compose 后)**:初稿拟用 compose `include:` 聚合"一键起停",否决——agentgateway 的
> `hermes-net` 是 external 网络、独立栈各自网络隔离,`include` 合进同一 project 会改运行网络语义(违本不变式)。
> 故一键起停靠 `infra/ops/up.sh` **编排**(起主栈+按需副栈,各栈保留自己的 `docker compose -f` 与网络),不合并 compose。

## 后果

- **好**:系统全景一页可见;单点漂移(Phase 0 式停摆)当日 doctor 告警;裸机恢复=清单投影 + doctor 全绿机检验收;
  根目录形态自明(scripts/docker/deploy/hermes-patches/副 compose/.bak 全消失);两个 oc 合一;
  模式复用(team/docs 第三次)零学习成本。
- **代价**:一次目录大迁移(引用 sweep 全仓 + 宿主 crontab 三行改路径 + e2e/doctor 验收);一份 system.yaml 需维护
  (加组件时一行声明,与 roster/frontmatter 同性质)。不留 shim(初级阶段拍板)。
- **不做**:kanban.db 备份(创始人 2026-07-03 定夺:留 TODO 台账,doctor 里声明其"无备份"状态即可);
  root `docker-compose.yml` 不搬(标准发现位,prefer-standard-names)。
- 改的设计章节:`docs/design/system-topology.md`(canon: system-topology,新域);实施波次在其 §落地。

## Verification

- 机制:doctor 对每层至少一条 check,红绿例 selftest;gen-system-view 幂等;system.yaml 合 schema。
- 迁移:**活代码/文档**(README/CLAUDE/live docs/compose/scripts/team)零残留旧路径;
  **冻结档案不动**——`docs/adr/`(决策记录,应引决策时路径)与 `docs/research/`(去锚定归档)保持历史原样,
  不为"零残留"篡改历史(与 ADR 0057 生命周期一致)。`docker compose config` 迁前迁后服务集合一致;
  宿主 crontab 两行(learning-heartbeat + notebook-backup;lark-refresh 未在 live crontab)指向新路径;
  check_doc_drift 加旧路径 deny 后绿;各脚本换深度后 `$REPO/$ROOT` 解析正确(实测)。
- 恢复:临时环境按清单 L0→L4 恢复,doctor 全绿 = 完成。
- 状态:根一级目录 11→9;`scripts/` 不存在;`ls docs/` 无 .bak。
