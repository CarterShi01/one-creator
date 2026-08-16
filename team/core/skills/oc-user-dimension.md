---
name: oc-user-dimension
description: OC 的多项目与多用户模型：Storage instance/principal/role-profile/project workspace 四层不能混；User/Principal × Role/Profile × Hand/Engine 三轴正交；运行态按 principal 归属，地址只经 Storage Catalog；X-OC-Principal 入口必剥，逐请求身份用 contextvars。碰多用户、身份隔离、profile vs workspace、team infra 归属时先读。
version: 2.0.0
license: internal
metadata:
  hermes:
    tags: [architecture, multi-tenancy, identity, storage, system]
---

## 多项目组织：一个 OC Storage 实例、N 个 principal、N 个 Project

**四层别混：**

- **Storage instance** = 一个 OC 部署的统一数据托管根 `$OC_STORAGE_ROOT`。它管理地址、介质、隔离、原子性与恢复，不是 Agent，也不拥有业务语义。
- **principal** = 一个人或服务身份的归属边界。其运行态 DB、Desk、Memory 等由 Catalog 按 principal 结构化寻址，不靠切换环境变量模拟。
- **role/profile** = 角色定义（SOUL + skills + model/bindings），由 `team/core/roster.yaml` 声明，再投影到 Hermes、Claude Code、Codex 等 Hand。它跟角色走，不跟用户或项目走。
- **project workspace** = 一个项目的代码/工作目录。切 workspace 只是换当前项目，不会创建新的 Storage instance、principal 或 Agent 身份。

Hermes 在这里有且只有两个身份：与 CC/Codex 平级的 Hand，以及负责外部交互和定时触发的常驻 Agent Provider。`provider.hermes.home` 只是它的受管原生状态，不是 OC 用户家、Project 根、Memory authority 或 Work/Kanban authority。

## 数据放置

地址必须经 Storage Catalog 解析，精确 StoreSpec 见 `storage/core/layout.yaml`：

| 数据 | Authority / 地址面 |
|---|---|
| 平台用户与 ownership | `platform.users` / `platform.ownership` |
| principal 事务运行态 | `work.runtime-db` → `state/tenants/<principal>/oc.db` |
| Project registry / squad / memory | `project.*`，按 project ref 寻址 |
| 全局与项目 Memory | `memory.global` / `project.memory` |
| Project 外普通文件 | `desk://<principal>/...` |
| Hermes 原生 config/cron/session/private memory/profile | `provider.hermes.home` |

项目代码仍归各项目 repo；Notebook 仍是联邦 authority。统一 Storage 根不等于把所有数据放进同一种介质。

## 用户维度（单租户多成员）

判据是：**声明期共享，运行期归人。**

- 声明期：roster/catalog/hands、infra 能力注册、Project/Goal/Area schema 与设计标准，放在受版本控制的声明真相源，不按用户复制。
- 运行期：WorkItem/Record/Lease/Session、Desk、Memory、凭证、provider session 等，必须有明确 scope；principal 数据通过 Catalog 结构化分区。

**为什么用户轴不能是 profile：** profile 是角色分发单元。用 profile 表达用户会产生 `角色数 × 用户数` 的副本，并把职责身份与数据 owner 混为一谈。

三根正交轴：

1. **User/Principal**：归属与隔离。
2. **Role/Profile**：职责与能力绑定。
3. **Hand/Engine**：由谁执行；Hermes、CC、Codex 都只是 Hand 选择。

## 不变量

- 一个资源恰好一个 owner；共享的是可见性，不是 ownership。
- 认不出身份就是匿名，不得回退为 founder。
- `X-OC-Principal` 只能由可信边界注入；外部入口必须先剥离调用方伪造的同名 header。
- 项目锚只表达 project，不携带用户；principal 来自认证。
- 逐请求身份用 `contextvars`，绝不修改进程全局 `os.environ`。
- 业务代码不得读取 `HERMES_HOME`、`OC_STORAGE_ROOT` 后自行拼地址；只能持逻辑 ref 并调用 Storage port。
- profile 是运行配置隔离，不是文件系统安全沙箱；真正隔离靠最小挂载、sandbox、principal-scoped handle 与领域 visibility。
- Hermes Provider Home 的私有 memory/session 不得冒充 OC Memory/Session authority。

Canonical 设计见 `docs/design/5-storage/storage.md`、`docs/design/2-interfaces/boundaries.md`、`docs/design/team-meta-model.md`；实施史见 `docs/briefs/user-dimension-implementation-plan.md`。
