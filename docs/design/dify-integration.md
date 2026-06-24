---
doc: design
title: "Dify 集成 — 叶子引擎(workflow-as-MCP)· 信任区双实例隔离 · idea-factory 联动"
adrs: ["0031", "0009", "0042"]
last_reconciled: "2026-06-23"
---

# Dify 集成(叶子引擎 · 信任区双实例 · idea-factory 联动)

> **本章状态:架构决策已定,尚未实现。** 实现落点:`vendor/dify`(fork submodule)· 北京暴露机部署 ·
> `idea-factory/dify/flows/*.yml` + `--gen-backend dify`。决策史建议补一条 ADR(supersede/扩 [ADR-0031]),本章先固化设计。
> Dify = [langgenius/dify](https://github.com/langgenius/dify) 开源 LLM 应用/工作流平台;OC fork:`CarterShi01/dify`。

## 1. 立意与边界:Dify 是叶子,不是编排器

Dify 在 OC 里**只有一个合法位置 = 叶子工具**:把一张多步 LLM 流塞进一个 **MCP 工具边界**(Dify v1.6 双向 MCP,
publish app → 一个 Streamable HTTP 端点),被 OC 的手/卡/idea-factory **调用**。

**红线(同 [ADR-0031] n8n 桶、[ADR-0042] LangBot 哑管同一原则):**
- ✅ **准**:Dify workflow → publish 成 MCP → 当叶子被调。brain-mcp 0 改动,经 MCP 总闸进来。
- ❌ **禁**:Dify 当编排器 / 把 Dify 可视化编辑器当 OC 的 workflow 创作 UI。那会撞 [ADR-0009/0010](kanban 单底座/单写者)
  = 第二个编排面 = 第二个真相源;且 Dify 全栈重(postgres+redis+weaviate+sandbox),违 glue-only/小机器。
- ❌ **禁**:把 Claude **这只手**(工具/文件/subagent)塞进 Dify 节点 = 倒置编排(Dify 编排 CC)。CC 留作 OC 的手,kanban 编排。

> 判据:要 Claude **模型** → Dify 的 OpenAI 兼容 provider 指模型端点;要 Claude **手** → 别进 Dify。

## 2. Dify 原语 vs OC;三种 workflow 别混

**Dify workflow 原语** = 有向图 DSL:节点 `{id,type,data}`(start/end/llm/knowledge-retrieval/if-else/code(Py/Node 沙箱)/
agent/iteration/loop/tool/http…)+ 边(EdgeProcessor 条件路由)+ **变量池**(`{{节点id.var}}` 传值);Queue-based Graph Engine(1.9)。
**定义 = 可导出/导入的 app DSL(YAML)**。与 OC workflow 最深差别:**OC 节点 dispatch 给有独立 loop+会学习的 profile(跨 agent 编排);
Dify 节点是同一引擎上下文内的内联 LLM/代码(单 app 引擎内编排)。altitude 不同。**

| | 在哪一层 | 路由面感知? |
|---|---|---|
| **OC kanban-workflow**(yaml→卡) | L1 编排(骑 Hermes) | ✅ 路由面按 role 路由 |
| **手内 workflow**(如 CC `.claude/workflows/`) | L2 手 loop **内** | ❌ 执行不感知,当 1.5 公民资产(见 [`capability-materialization.md`](capability-materialization.md)) |
| **Dify-workflow-as-MCP** | L3 叶子工具 | ❌ 当 MCP 工具条目 |

## 3. idea-factory 联动:不重建,加 `dify` 后端插进既有缝

idea-factory 已有可插拔后端缝(`--gen-backend rule|router|cc|mock`、`--judge-backend`),命门是 `idea_core` 因子契约
单一真相源("无漂移")。**正确集成 = 给它加一个 `dify` 后端,而非把项目搬上 Dify。**

| idea-factory 部件 | 归谁 | 为什么 |
|---|---|---|
| `idea_core`(因子库+数据模型契约) | **留 Python/git** | "不许漂移"真相源;Dify 沙箱 import 不了它,搬进去=重造漂移 |
| 打分/排序/去重/kill-gate(确定性) | **留 Python/git** | 无 LLM、要可测 |
| generate-via-LLM / judge-via-LLM(软 LLM 步骤+分支) | **进 Dify** | Dify 甜区:可视化调 prompt、kill-gate=if-else |

**Dify 流的 git 管理(回答"prompt 流怎么进 git"):Dify 当编辑器,git 当真相源。**
```
Dify UI 画/改流 → 导出 DSL(.yml) → commit 进 idea-factory/dify/flows/*.yml(git 真相源)
                                    → 运行时调它 publish 的 MCP/HTTP endpoint(运行绑定)
```
防漂移(声明↔现实):git YAML=声明态,Dify 实例=物化态。v0=导出即 commit;终态=deploy 脚本经 Dify API import YAML(CI 守,漂即红)。

**模型后端**:创始人定用 `claude -p`(其结论:6-15 后可用、不走 API;本章按此决定走,不复核)。
计量端点 `cli-proxy-api:8317` 留作随时可切的备选。⚠️ 公网实例 = 任意人能调 → 背后算力是开放钱包,**必须限速/配额**(沾"花钱"硬门)。

## 4. ★信任区双实例隔离(no-straddle 原则)

**铁律:一个组件只准活在一个信任区;两区都要这能力 → 各起各的实例,不共享。**
一个 Dify 同时被公网调 + 被 OC 核心调 = 它本身就是跨区桥:公网面被攻陷/投毒 → 经"OC 也调它"这条腿 pivot 进核心大脑
(MCP 工具结果 = prompt injection 载体)。**鉴权挡"谁能连",挡不住"Dify 被攻陷后回给核心的数据有毒"——靠鉴权救不了 straddle。**

**解 = 一套代码(`vendor/dify`),两个实例,物理隔离:**

| | 公网实例(北京暴露区) | 私域实例(新加坡核心区) |
|---|---|---|
| 服务谁 | idea-factory(同机本地)+ 任意公网产品调用 | 只 OC 核心调 |
| 公网 | 是 | **永不**(tailnet-only) |
| OC 核心运行时碰? | **绝不** | 是(同区无跨区) |
| 爆炸半径 | 全在暴露区,够不到核心 | 全在核心区 |
| 建设时序 | **先建(本期)** | **deferred(短期不建)** |

**推论(本期生效):OC 核心运行时根本不调北京 Dify** → 没有跨区链路、不开核心→北京防火墙洞。
OC 对 idea-factory 的关系 = **代码(git→GitHub→北京,单向)+ 编排(kanban/bridge 发卡)**,不是运行时调它的 endpoint。
**开发纪律**:核心/本地跑 idea-factory 用 `--gen-backend rule|mock`(自带 offline);指向北京 Dify 的 backend 配置 = 北京 prod 专属。

## 5. 部署拓扑与连通性(已实测)

- **部署**:公网 Dify + idea-factory 同落**北京暴露机**(暴露区内部本地链路,零跨区)。
- **代码**:`vendor/dify` = OC 下的 fork submodule(authoring/版本一致);北京机**直接 clone `CarterShi01/dify` fork** 部署
  (不必拉整个 OC repo;代码流 = 核心→GitHub→北京,分区认可的唯一单向通道)。
- **连通性验证(2026-06-23,从 OC 核心机 `tailscale status` 实测):**

| 方向 | 结果 | 证据 |
|---|---|---|
| 北京 → OC 核心 | **❌ 不通(符合分区)** | tailnet peer 仅 4 台 CORE(`100.80.85.62` vm-0-13-ubuntu / `100.111.25.20` Windows / iPhone / Mac),**北京不在内**;OC 核心无公网入口 |
| OC 核心 → 公网 | **✅ 通** | `github:443 → HTTP 200, connect 0.003s`(disableSandbox 实测;沙箱裸测给假 timeout,[[remote-hand-windows-vps-building]]) |

- **OC 核心公网出口 IP = `43.156.82.236`(Tencent SG)** — **本期不用**(核心不碰公网 Dify);将来建私域链路/网关时填北京防火墙白名单。

## 6. 公网实例硬化清单(暴露区特有)

真·任意公网开放 + 背后 claude -p 算力 → 既是攻击面也是成本面:
- **每消费方 API-key + 配额 + 限速**(防刷算力);**反代 + TLS + 强 admin 口令**;**dify-sandbox 默认收紧**(code 节点)。
- MCP 端点须 **Streamable HTTP**(将来 Codex 也能调;Codex 不支持 SSE)。
- 暴露区假设可被完全攻陷:其爆炸半径**必须**止于暴露区(no-straddle 保证),核心永不持有北京机地址/凭证。

## 7. 待办 / 实现落点

1. OC 根:`git submodule add git@github.com:CarterShi01/dify.git vendor/dify`。
2. 北京机部署 runbook(GitHub 拉 fork → compose 起公网 Dify → 硬化 → idea-factory 本地接 endpoint)——按 CC↔Codex 跨机协作格式(CC 出文档/北京照做)。
3. idea-factory:`dify/flows/` 目录 + `--gen-backend dify` 后端桩(纯代码,不依赖 Dify 在线)。
4. 补 ADR:固化"Dify=叶子不当编排器 + no-straddle 双实例 + idea-factory 后端缝"(supersede/扩 [ADR-0031])。

## 关联
- [ADR-0031](../adr/0031-*)(不上外部 workflow 引擎 / n8n 仅 headless 边缘适配器)· [ADR-0042](../adr/0042-im-inbound-sensing-langbot-dumb-pipe-frontdoor.md)(LangBot 哑管,同原则的 IM 子类)· [ADR-0009](../adr/)(Hermes 中心单写者)。
- [`workflow.md`](workflow.md)(OC 自有声明式卡源 · 不上外部引擎的上游论证)· [`capability-materialization.md`](capability-materialization.md)(手内 workflow 当 1.5 公民)· [`l2-platforms.md`](l2-platforms.md)(MCP 总闸)。
- 安全分区:`core-exposed-security-zoning`(核心私域永不公网 + 暴露区不可回攻 + 两区只经 GitHub 单向流)——**no-straddle 是它的一条推论,凡涉及公网/部署链路先看那条**。
</content>
