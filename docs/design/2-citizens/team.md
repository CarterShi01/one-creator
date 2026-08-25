---
doc: design
title: "Team — 谁来做，会什么，够得到什么"
status: current
domains: [team]
canon_ref: citizens
owns: [team]
summary: "Team 声明业务身份及其装备。每个身份是一个类，编译成 Contexture 树里的一个 Role；它回答谁来做，不拥有任何工作事实，也不知道自己会被装到哪只手上。"
last_reconciled: "2026-08-23"
---

# Team

> [Team](../glossary.md#team) 声明业务身份及其装备。

## 它解决什么问题

一个 agent 能不能做好一件事，取决于给它配了什么——哪些程序、哪些工具、哪个模型。
**把这些直接写进每个任务里**短期最快，三个月后没人知道某段提示词为什么在那儿。

Team 把"谁来做 + 配了什么"抽出来单独声明，与"要做什么"完全分开：
换一批装备不用碰任何工作，换一批工作也不用碰装备。

## 三个词，别混

| 概念 | 词 | 是什么 |
|---|---|---|
| Contexture 的节点类型 | `Role` | 框架类型：责任边界，持 children / skills / tools |
| Team 声明的一个业务身份 | **Profile** | 一份 agent 配置：身份 + 装备 + 型号 + 手 |
| Profile 在树里的落点 | 一个 `Role` **实例** | **投影，不是继承** |

> **Profile 是声明，Role 是它编译后的节点。**

`slug` 这个词属于 [Project](../glossary.md#project)（`oc_slug()`、`.oc/` 锚、`projects/<slug>/squad.yaml`），
Team 不借用；一个 profile 的名字就叫 `name`。
「skill」两边同义（模型照着做的一段程序），不换词。

## 住哪

**类即声明。** 没有花名册文件——在 Contexture 里花名册就是 `Team` 这个 Role 的 children，
`contexture_open("team")` 返回的就是它。

```text
oc_app/capabilities/team/
├── role.py         Team(Role) —— Contexture 根，只做组装
├── profile.py      Profile(Role) —— 只持标签，不发装备
├── hands.py        CLAUDE_CODE · CODEX · HERMES RuntimeKind
├── profiles/       一个身份一个类 + 同名 .md 正文
├── skills/         一个程序一个类 + bodies/<name>.md
├── tools/          外部能力，每个操作一个 Tool
└── declarations.py 声明树 → typed descriptors

oc_app/modules/team/
├── api/            TeamAPI 与不可变 Descriptor
├── application/    roster query、placement、squad/draft 用例
├── domain/         Squad、PlacementPolicy、DraftDecision
└── adapters/       Contexture catalog projection 与运行态 Repository
```

实测：**159 个节点**（39 role · 37 skill · 83 tool），建树约 5 ms。

## 一条纪律撑起整个设计

**`Profile` 基类只持标签，不发装备**（`oc_app/capabilities/team/profile.py`）。

每一个技能、每一个工具都写在子类自己的 `skills=` / `tools=` 里。
理由是可读性而非风格：**读一个 profile 的类，必须能知道它全部能干什么**。
一个悄悄注入共享技能的基类会毁掉这个性质，而任何便利都不值这个价。

原来 `roster.yaml` 顶部 `bindings:` 用 selector 批发的装备，现在在每个子类里写全。
真要复用，用一个**显式函数**在子类里可见地调用——**继承传标签，组合传装备**。

`hand` 是必填，在 import 时就校验（`profile.py:58`），比原来在写入时校验早一整个阶段。

## 树的形状

```text
team                                    Role  ← 打开它就是路由面：37 张身份卡
├── architect                           Profile → Role
│   ├── software-development            Skill
│   ├── … 4 个
│   └── look-up-library-docs            Tool  → 经网关
├── dev
│   ├── open-pull-request               Tool  → /dev/github-mcp
│   └── …
├── … 35 个身份
└── ops                                 Role  ← 维护声明本身
    ├── list-roster · scope-roster · list-hands · list-resources
    ├── get-squad · set-squad
    └── create-draft · list-drafts · get-draft · decide-draft
```

**身份在浅层、维护在深层。** `open("team")` 的主要消费者是要开工的手和要派活的编排者，
不是维护花名册的人；常见意图放浅、罕见意图放深，是渐进披露的基本功。

## 外部能力：代理那些管不了自己的

| | 怎么处理 | 为什么 |
|---|---|---|
| **oc_app 自己的能力** | 手直连，不代理 | 它有自己的 [principal](../glossary.md#principal) 鉴权 |
| **可集中的外部 MCP** | 经 agentgateway，包装成 Tool | 没有 per-profile 鉴权，且凭据不该分发到每只手 |
| **必须与工作树同机的**（serena · codebase-memory） | 留手侧原生注册 | 它们咬工作树，host 持 grant |
| **远程手桥**（a-browser · a-cu · a-win） | 留手侧 | 那是一只手驱动另一只手，不是服务 |

**收窄靠"只写用得到的"**（`oc_app/capabilities/team/tools/__init__.py`）。
上游 github 有三十多个工具，dev 写了 8 个，那就是收窄到 8 个——不需要一份并列的 allow 清单。

**树的路径就是网关的路由。** `team/dev/github-mcp/open-pull-request` 对应
`/dev/github-mcp` + 一条只允许那 8 个操作的 CEL 规则，两处由
`external/gateway/agentgateway/gen-gateway-config.py` 从同一次遍历生成，漂移不可能发生。

## 什么变、什么不变

| | 是什么 | 变更方式 | 生效方式 |
|---|---|---|---|
| **roster** | 队伍池子的真相 | 改代码，走 PR | 重启本服务（重编译约 5 ms） |
| **squad** | 这项目开了谁 | 运行时写 `projects/<slug>/squad.yaml` | 下一次调用即生效，不重启 |

这个区分早已定下，本次只改了 roster 的载体，没改语义。

**批准一个声明提案不再写文件**（`oc_app/modules/team/domain/policies.py`）：
声明是代码，所以批准授权一次代码变更并这么说，而不是报告一次没有发生的写入。

## 谁读 Team

- **树**：任何连上 MCP 的手，经 `contexture_open`。
- **`TeamAPI.placements()`**：落卡前校验 assignee、领卡时解析身份→手；只返回普通 DTO。
- **`TeamDeclarationView`**：Distribution、Infra 与 manifest 要的是数据不是 Role 导航对象，
  这是对同一份声明的 typed projection，不是第二份拷贝。

## 边界

Team **不知道**自己会被装到哪只手上，也不知道安装路径、endpoint 或密钥——
那些在 [Distribution](../glossary.md#distribution)（[`../4-distribution/`](../4-distribution/)）。

Team 也**不拥有任何工作事实**：没有任务、没有卡片、没有完成态。
它和 [WorkItem](../glossary.md#workitem) 正交——WorkItem 说做什么，Team 说谁来做，两者在执行时才相遇。

**Team 的程序不讲"做完去哪个系统登记"。** 那是执行环境的事，不是身份的事；
翻译时逐条剥掉了这类耦合。
