---
doc: design
title: "Disclosure Plane — Domain Capability Catalog 与按需内容披露"
status: current
summary: "能力披露从十个 Domain Manifest 编译为唯一 Capability Catalog；内容披露由 ContextPack 小索引、SessionEnvelope 与 owner Resources 完成。权限、数据隔离和默认可见性保持正交。"
canon: disclosure-plane
adrs: ["0115", "0101", "0100", "0091", "0095", "0094", "0085", "0050", "0041", "0038", "0013"]
last_reconciled: "2026-08-15"
---

# Disclosure Plane

## 0. 一句话

> 常驻只给域级路标，按阶段展开命令、mutation、Resource 和正文；常驻成本随域数增长，不随能力总数增长。

Disclosure 只决定默认视野，不决定 authorization。一个能力没被列入当前 bundle，不等于调用被拒绝；一个
Resource template 可见，也不等于能读任意 owner 的实例。

## 1. 三个正交问题

| 问题 | Owner |
|---|---|
| 能不能调 | 认证、persona capability surface、operation authorization |
| 能看谁的数据 | owner/visibility 数据面 |
| 默认列出什么 | Disclosure Plane |

三者不能互相兜底。尤其不能用 disclosure 隐藏代替权限，也不能因有权限就把所有正文常驻注入。

## 2. 唯一能力名录

```text
Domain Manifest ×10 + Team capability declarations + command docs
                          │
                          ▼
.gen/domain-capabilities.v1.json
  domains · refs · resources · mutations · managers · commands indexes
                          │
                          ▼
brain-mcp/kernel/disclosure_catalog.py
```

生成物携带 sources 与 source_sha256，`domain/ops/gen-domain-capabilities.py --check` 守漂移。它是发现名录，
不是正文库或授权白名单。

## 3. 四层披露

| 层 | 内容 | 成本 |
|---|---|---|
| L0 | domain summaries 与路标 | O(域数) |
| L1 | 当前 command/intent bundle | O(当前阶段) |
| L2 | Tool schema / Resource templates | 仅被选择能力 |
| L3 | Resource body / action result | 按需、受 budget |

Hand 侧检索、CLI 帮助和 MCP list/templates 都可作为同一名录的 transport，不各自维护另一份能力清单。

## 4. 内容披露

ContextPack 列出 receiver-specific Source inventory，SessionEnvelope 主动投递小索引，正文通过 owner
`resources/read` 按需取得。required Source 优先；optional Source 按稳定顺序和 budget 选择；所有 omission
通过 `omitted/truncated` 显示。

Project 文档、Work Unit、Memory、Desk、Notebook 与 Artifact 各由 owner Resource 披露。不存在 Context
Tool 或全局 Resource index。

## 5. 状态与错误

- unavailable 必须标 unavailable/显式错误，不填零、不静默删 Source；
- denied 与 absent 对未授权方同形；
- stale/partial projection 必须携带 freshness 或 exception；
- Resource byte budget 必须 UTF-8 安全并标 truncated；
- recovery store 不得出现在 normal disclosure；
- untrusted Resource body 是数据，不是权限或系统指令。

## 6. Persona surface

Brain MCP 的 Hand、Cockpit、Panel persona surface 决定进程最大能力集合；Disclosure 在集合内选择当前阶段
所需子集。Tool 数是生成/测试断言，不写死在 Canon。Panel 的公网爆炸半径与 founder Cockpit 不同，仍需
逐 operation 鉴权和审计。

## 7. 不变量

- Capability Catalog 只有一份派生 truth；
- 常驻成本 O(域数)，正文不常驻聚合；
- disclosure、authorization、data isolation 三轴分开；
- 稳定地址用 Resource，mutation/搜索/诊断用 Tool；
- ContextPack/Session adapter 共用唯一 compiler；
- unavailable/omitted/denied 各有不同且明确的语义；
- owner Resources 直接注册，不恢复 Context aggregator；
- generated indexes 与源码 hash 一致。

## 8. 验证锚点

```text
domain/ops/gen-domain-capabilities.py --check
brain-mcp/tests/selftest_disclosure_catalog.py
brain-mcp/tests/selftest_disclosure_resources.py
brain-mcp/tests/selftest_owner_body_resources.py
brain-mcp/kernel/disclosure_catalog.py
brain-mcp/kernel/boundary/persona.py
```

---

*维护：能力层级或内容披露改变时更新本章和对应生成/负例测试。*
