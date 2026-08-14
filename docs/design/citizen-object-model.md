---
doc: design
title: "一级公民对象模型 — Model、Manager、Context 与反射"
status: current
summary: "一级公民以 model.py 定义事实、manager.py 定义操作、可选 context.py 定义宿主上下文协议；MCP Tool/Resource/schema 与 Capability Catalog 从这些 owner 声明反射。Context 自身不再是一级公民。"
canon: citizen-object-model
adrs: ["0115", "0108", "0107", "0106", "0105", "0104", "0103", "0102", "0101", "0099", "0091", "0073", "0076"]
last_reconciled: "2026-08-15"
---

# 一级公民对象模型

## 0. 一句话

> 一个一级公民由 owner 的数据类和操作类定义；需要上下文的公民再登记一个 ContextProtocol。

当前 Domain Manifest 闭集为 architecture、desk、goal、infra、memory、notebook、project、project-intent、
team、workitem。Context 顶层 domain 已退役；`domain/context.py` 是共享协议，不是 Citizen。

## 1. owner 骨架

```text
<domain>/
├── model.py          Citizen 字段、约束、identity、store port
├── manager.py        @read / @write / @compile 操作
├── context.py        可选：宿主 ContextProtocol
├── domain.yaml       truth、refs、Resources、mutations、ops、manager、disclosure
├── core/             人手写声明或 schema
├── materialize/      派生/安装
└── <domain>-ops/     validator 与 operator
```

`core/` 只放真相或严格契约，不放运行期副本。`.gen/` 是可重建输出，必须由 generator `--check` 守漂移。

## 2. Citizen

`domain/citizen.py` 与 `domain/field.py` 定义字段系统。类型注解、field modifier 和 invariant 是 schema 与
运行校验的共同来源。

关键规则：

- `key` 形成稳定 URI identity；
- injected store 只通过 port 绑定，不在 Model 拼物理路径；
- owner、revision、created/updated 等 server-managed 字段不由调用方写；
- `founder_only` 字段不进入普通 mutation 参数；
- transition-only 状态只经明确 transition 改变；
- 跨域 ref 用稳定闭集或 repository port 校验，避免 import-time 数据耦合。

Goal、Project、WorkItem 的 `context` 字段 required，且由 `context_config_field()` 产生严格 schema。

## 3. Manager

`domain/manager.py` 将 owner operation 限定为三个 kind：

| kind | 用途 | MCP 投影 |
|---|---|---|
| `@read` | 稳定读地址 | Resource / read operation |
| `@write` | CAS mutation 或 transition | Tool schema |
| `@compile` | 纯派生、物化或 bundle | Tool/Resource adapter |

Manager 只表达领域语义和 authorization requirement，不复制 transport、persona 白名单或 Storage 地址。
写路径必须运行 schema、invariant、CAS、审计和领域 validator。

## 4. ContextProtocol 是宿主扩展

`Manager(..., context=GoalContext/ProjectContext/WorkItemContext)` 登记围绕宿主工作的 guide、inventory 和
instructions。反射可生成 `.../context` 与 `.../session` Resource，但没有第四种 operation kind，也不创建
Context manager。

协议和运行产物见 [`context-interface.md`](context-interface.md)。

## 5. 反射与生成

```text
Model + Manager + optional ContextProtocol + domain.yaml
                  │
                  ├─ domain/schema.py
                  ├─ brain-mcp/kernel/boundary/citizen_reflect.py
                  └─ domain/ops/gen-domain-capabilities.py
                  ▼
Tool schema · Resources · templates · Capability Catalog · disclosure indexes
```

owner Resource 可以在 provider adapter 中实现物理读取，但 URI parsing、authorization 和 error shaping
仍属于 owner boundary。Brain MCP 负责统一 transport 与认证，不成为第二 owner。

## 6. Object DB

结构化 Goal、Area、Focus、Project、Project Intent、WorkItem、Record 与 execution runtime 位于中央 Object
DB。repository port 将表行转成 Model projection；业务代码不再回读 principal legacy DB。

表分域、字段显式、事务有界；不使用万能 JSON 母表替代 owner schema。JSON `doc` 用于完整对象编码，
索引列仍单独声明并由 repository seam 验证。

## 7. 不变量

- 一件事实只在一个 owner 声明；
- Model/Manager 是 schema 与 operation 的源，不维护手写等价清单；
- transport 不吞并业务 authority；
- 所有写入走 owner operation 与 CAS/transition；
- Context 是宿主协议，不是一级公民；
- Resource 的 denied 与 absent 对未授权调用方同形；
- generated catalog 必须可重建且 `--check` 通过；
- Domain Manifest、Model、Manager、Resource provider 的代码锚点必须存在。

## 8. 验证锚点

```text
domain/ops/validate_domains.py
domain/ops/gen-domain-capabilities.py --check
domain/ops/selftest_context_protocol.py
brain-mcp/tests/selftest_goal_reflect.py
brain-mcp/tests/selftest_goal_project_object_context.py
brain-mcp/tests/selftest_owner_body_resources.py
```

---

*维护：对象或反射协议变化时就地更新；迁移统计留在 handoff，不写回 current Canon。*
