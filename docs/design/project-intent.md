---
doc: design
title: "Project Intent — Project 内部的可演进规范图"
status: current
summary: "Goal 是业务上游，Project Intent 是项目内部 larger picture；五类节点、五类 typed links、CAS 生命周期、Ask 编译视图与 propose-only Dream 共用一个纯推理核，Brain MCP 是唯一写入口，存储只留注入端口。"
canon: project-intent
domains: [project-intent]
adrs: ["0109", "0095", "0103"]
last_reconciled: "2026-08-11"
---

# Project Intent

## 1. 身份与层级

Project Intent 是 **Project 内部的规范性上下文**：记录这个项目想逼近什么、哪些边界不可破、
哪些判断还只是前提、哪些决定已经生效，以及证据如何支持或推翻它们。

```
业务 Goal ──解释为什么投资源──▶ Project
                                  │
                                  ├── Project Intent graph  当前内部方向与判断
                                  │             │
                                  └─────────────┴──▶ WorkItem ──▶ Backlog Task DAG + oc.db Run
```

它不是业务 Goal，也不是 WorkItem backlog：Goal 跨项目分配业务注意力；Project Intent 在单个
Project 内定义“什么方向算对”；WorkItem 是一次可验收改变。

## 2. 规范协议 `oc.project-intent/v1`

每个节点是独立公民文档，ref 为 `project-intent://<project>/<node-id>`。节点 ID 前缀固定：
`I-` Intent、`C-` Constraint、`A-` Assumption、`D-` Decision、`E-` Evidence。

| 字段 | 规则 |
|---|---|
| `kind` | `intent / constraint / assumption / decision / evidence` |
| `state` | `proposed / accepted / rejected / superseded / archived` |
| `truth` | 只属于 Assumption；`unknown / supported / refuted` |
| `refinement_mode` | 只属于 Intent；`all / any`，默认 `all` |
| typed links | `refined_by / constrained_by / supported_by / conflicts_with / supersedes` |
| `ordinal` | 同级展示次序，不表达依赖或权威 |
| `revision` | 从 1 开始的服务端 CAS 版本 |

边的方向以源节点为主语：`A.refined_by=[B]` 表示 B 细化 A；`A.supersedes=[B]` 表示 A 取代 B。
所有边必须同 Project、不得自指；`refined_by` 与 `supersedes` 不得成环。允许 conflict 对称性在
读模型里补全，但 canonical 写只保存发起边。

推荐的目标类型约束：

| 边 | 合法目标 |
|---|---|
| `refined_by` | `intent` |
| `constrained_by` | `constraint` |
| `supported_by` | `evidence` |
| `conflicts_with` | 任意节点 |
| `supersedes` | 与源节点相同 `kind` |

## 3. 生命周期与写纪律

- 新节点只以 `proposed` 创建；Assumption 默认 `truth=unknown`，Intent 默认
  `refinement_mode=all`。
- `accept` 与 `reject` 只从 `proposed` 迁移；`archive` 是保留历史的终结动作。
- accepted 节点若语义改变，应创建 replacement，接受它，建立 `replacement.supersedes=[old]`，
  再将 old 迁为 `superseded`。没有 hard delete。
- patch 只允许非规范元数据及状态允许的字段；所有写都要求 `expected_revision`。
- Mutation 经 Brain MCP 调用 Manager，Manager 同时执行形校验、跨节点校验、CAS 与写后验证。

## 4. 读模型与推理核

`ProjectIntentGraph` 从存储端口读取一个 Project 的节点，派生：

- canonical nodes、typed edge list、backlinks、root intents、graph fingerprint；
- dangling / wrong-kind / self-link / cycle / stale-state 等结构错误；
- 有界 BFS 查询与邻域切图；
- `AskContext`：accepted 规范节点、未决/被证伪 Assumption、显式冲突和 fingerprint；
- `DreamPacket`：孤儿、冲突、证据缺口、未决假设、陈旧引用，以及供 Hermes 填写的 proposal schema。

这些都是纯函数视图，不产生 mutation。语义推理属于 Hermes，但它必须引用 node ref 和输入
fingerprint，不能把自然语言猜测冒充现有事实。

## 5. `/ask` 的读取顺序

1. 识别 Project，读取 `project_intent_ask_context(project)`；
2. 读取上游业务 Goal，检查当前 idea 是否仍服务业务投入理由；
3. 读取相关 WorkItem / Memory / repo / design canon 和本次原话；
4. 只把会改变决策的上下文编进 agent prompt。

Project Intent 缺失或存储端口未接时，`/ask` 必须明确标注“Project Intent 尚未建立/不可用”，
再使用现有四张表降级；**缺失不是对 idea 的默许**。`/ask` 仍零存储，不自动建节点。

## 6. Dream 与 Hermes

Dream 分两段：Brain MCP 的 `project_intent_dream` 只生成确定性 DreamPacket；常驻 Hermes 的
`project-intent-manager` 读取该 packet、repo、Memory 与 WorkItem，形成带理由的 proposals。
默认夜间运行，输出由人复核；任何应用动作仍逐条走 Brain MCP。

在存储适配器接入前，Hermes cron 安装器 fail closed，不部署一个永远报错的定时任务。代码库
仍提供 profile、skill、prompt 和 cron 安装模板，迁移完成后无需重写推理协议。

## 7. 存储端口（本轮唯一留白）

`ProjectIntentStore` 需要 `rows / get_row / put_row / lock`，排序器/ID allocator 是独立端口。
本轮不提供文件、SQLite 或 Backlog 实现。未来推荐一节点一 Markdown 文件，typed links 放
frontmatter，正文 wikilink只用于人类叙事；索引、顺序与 WorkItem 共用底层设施。

## 关键不变量

- Goal 是业务上游；Project Intent 是 Project 内部规范，二者不混层。
- Brain MCP 是唯一 canonical mutation surface；Dream 只提案。
- accepted 语义通过 supersedes 演进；无 hard delete。
- 图推理只认协议字段，不从正文 wikilink 猜结构。
- 存储未接时 fail closed，不偷偷引入临时 truth。
