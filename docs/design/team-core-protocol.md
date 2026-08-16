---
doc: design
title: "Team Core Protocol — Business Role、经验资源与 Hand 适用性"
status: current
canon_ref: team-abstraction
adrs: ["0034", "0036", "0047", "0048", "0099"]
last_reconciled: "2026-08-15"
---

# Team Core Protocol

## 0. 定位

`team/core/` 是用户积累的业务经验真相，不是安装清单，也不是其他 Domain 的注册中心。它只回答：

1. 有哪些 Business Role、Skill 和 Resource；
2. 它们如何通过 label、selector 与 binding 组合；
3. 它们适用于哪类 Hand。

`hand` 必须保留在 Team：它描述业务角色的静态适用范围，例如某个 Role 能否投到 Claude Code、Codex
或 Hermes。它不表示运行实例、安装目录、账号或 MCP endpoint。

## 1. 稳定模型

```text
Role
 ├─ identity：名称、描述与业务提示
 ├─ labels：可被 selector 查询的坐标
 ├─ binding：引用 Skill / MCP / plugin 等经验资源
 └─ hand：目标 Agent 生态的 applicability

Resource
 ├─ identity：稳定名称与 provenance
 ├─ kind：skill / mcp / cc-plugin
 ├─ labels：作用域与分类
 └─ payload：正文或外部声明
```

Role、Skill、Resource、Binding 与 Hand 是 Team 的受保护核心抽象。`command` 和 `hook` 不属于这个模型：
它们分别是 Distribution 的用户入口和生命周期适配。

## 2. 目录协议

```text
team/core/
├── roster.yaml              Business Role 名册与 binding
├── roster.schema.json
├── catalog.yaml             Skill / MCP / plugin 资源目录
├── catalog.schema.json
├── labels.yaml              统一标签词表
├── hands.yaml               Hand applicability 词表与兼容元数据
├── roles/                   Role 业务提示正文
└── skills/                  OC 自有业务 Skill 正文
```

派生视图写入 `team/.gen/`，不得反向成为真相源。外部学习材料放在 `team/reference/`，治理过程放在
`team/governance/`，机械校验统一放在 `team/team-ops/`。

## 3. 唯一公共接触协议

所有消费者必须通过 Team 公共模块读取，不能深读 `core/` 文件：

- `team.api`：Role、Business Profile 输入与业务查询；
- `team.catalog_api`：Resource catalog；
- `team.resolver`：selector、binding 与 Hand applicability；
- `team.usage`：Team 侧使用统计接口；
- `team.manager`：作为 Domain Manager 的薄适配。

Agent Profile 是 Team 的直接下游：它通过公共 API 编译 Business Profile。Brain 可以通过 Team API
提供业务查询，但不得让 Team 反向依赖 Brain 或 Agent Profile。

## 4. 编译与生效

```text
Team truth
  → team/team-ops/validate.py
  → Agent Profile Business Profile compiler
  → AgentProfileRelease
  → Distribution target package
  → oc sync
```

因此“修改 Team”和“给 Hand 安装东西”是两件事。前者改变领域经验，后者应用已发布的 Distribution
制品。Team 内不存在 renderer、package、install、sync、rollback 或 target-native hook。

## 5. 不变式

- Team 不导入 `agent-profile/`、`brain-mcp/` 或 `distribution/`；
- Team 不承载 System Profile；
- Domain 一级公民不先反射成 Team Role；
- command/hook 的厂商格式不进入 Team schema；
- Agent Profile 编译器负责验证 Team truth 与 Business Profile 的一一对应；
- Distribution 只消费发布物，不读取 Team 源码。

## 6. 验证

```bash
python3 team/team-ops/validate.py
python3 team/team-ops/check_doc_drift.py
bash team/governance/tests/selftest_lifecycle.sh
python3 agent-profile/ops/compile.py --check
```

顶层依赖方向由 `tools/verification/check_agent_interface_dependencies.py` 静态守门。
