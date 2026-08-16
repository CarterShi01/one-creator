---
doc: design
title: "项目声明层 — as-code 声明、中央对象投影与可弃物化"
status: current
summary: "Project as-code 声明经单向编译进入中央 Object DB；Project Model/Manager 是结构化接口，Project owner Resources 提供 repo documents，运行 Work Unit/Memory 位于 Storage，Hand 物化始终可弃。"
canon_ref: concept-hierarchy
domains: [project]
adrs: ["0115", "0113", "0112", "0106", "0076", "0075", "0074", "0073", "0072", "0071", "0069", "0066", "0065", "0041", "0040", "0039", "0004", "0077"]
last_reconciled: "2026-08-15"
---

# 项目声明层

## 0. 三层

```text
① 声明：project/core/<slug>.yaml
   慢变、reviewable、validator 守闭集
              │ import / compare
              ▼
② 中央对象：state/oc.db project/member/intent
   owner、visibility、revision、ContextConfig
              │ materialize / Resource
              ▼
③ 运行与物化
   Storage Project Memory/Work Unit · Project Git documents · Hand 本地可弃配置
```

声明只单向下行；中央对象 mutation 使用 owner Manager 与 CAS；Hand materialization 可随时重建，不能
回写成第二 Project truth。

## 1. Project Model

`project/model.py` 定义 slug、title、category、area、division、exposure、goals、members、description、
status、board、required ContextConfig、owner/revision/timestamps。

关键边界：

- `area` 与 `goals` 必须命中 active closed set；
- exposure 是单向高风险字段，不进普通 mutation；
- archived Project 保留引用解析，但不接收新 WorkItem；
- owner 与 members 分开；members 只影响 visibility；
- ContextConfig 只保存实例差异，不保存文档正文或物理路径。

## 2. Manager 与 Resource

`project/manager.py` 提供结构化 Project read/write/context/session。Project document provider
`brain-mcp/domains/project/project_resources.py` 解析 `repo://<project>/<path>`，执行 Project visibility、
路径逃逸防护与 byte budget。

Project Context 只列 `repo://...` Source；它不复制 design/ADR/research/product/runbook/reference 正文。

## 3. Intent 与关系

Project member 和 Intent node/link 使用中央独立表，不塞进万能 JSON。Project Intent owner Resource 提供稳定
index/item 读取；storage unavailable 时明确失败，不创建临时 truth。

## 4. 运行文件

| 内容 | Authority |
|---|---|
| Project 声明与代码文档 | Project Git |
| Project 结构化 row/member/intent | 中央 Object DB |
| Project Memory | Storage durable Git，Memory owner |
| Work Unit/Backlog/Artifact | Storage durable Git，WorkItem owner |
| Desk 普通文件 | principal Desk |
| Hand 配置 | 可弃 materialization / Provider state |

Project documents 与 Work Unit 是不同 Resource scheme，不能因都在 Git 就合并 owner。

## 5. 编译与校验

`distribution/plan/project_context.py` 与 `apply.py` 生成/应用派生投影；生成器可在显式离线模式跳过
外部 MCP registration，但不能伪造远端成功。`project/project-ops/` 验证 schema、closed set、生命周期和
传感器 honesty。

## 6. 不变量

- 声明单向下行，物化不回写；
- 中央 Object DB 是结构化 runtime projection authority；
- Project Git 是文档 Resource authority；
- exposure/owner 等高风险字段只经明确 owner operation；
- repo Resource 做 visibility、path 和 budget 校验；
- ContextPack 只列 refs，不聚合文档；
- Project Memory、Work Unit、Desk、Provider 各守自己的 owner；
- unavailable sensor/Resource 明确标 unavailable，不填零。

## 7. 验证锚点

```text
project/project-ops/validate_project_objects.py
project/project-ops/selftest_lifecycle.py
project/project-ops/selftest_schema_coverage.py
brain-mcp/tests/selftest_goal_project_object_context.py
brain-mcp/tests/selftest_owner_body_resources.py
tools/import_goal_project_objects.py
```

---

*维护：Project 声明、中央投影或 Resource boundary 变化时就地更新。*
