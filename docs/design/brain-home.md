---
doc: design
title: "Hermes Provider Home — 常驻 Hand 的原生状态 · 最小挂载 · 恢复边界"
status: current
summary: "Hermes 是 OC 的常驻 provider/Hand，不是 Brain 或业务数据之家；其原生 HERMES_HOME 物理纳入 OC_STORAGE_ROOT/providers/hermes/home，由 Storage 管位置、contract、备份与恢复，Hermes 继续拥有 config/cron/session/private-memory/profile 语义。OC DB、Memory、Backlog、Project 与 Desk 均在 sibling stores，Agent/WebUI 只挂 provider 子树。"
canon: brain-home
adrs: ["0113", "0112", "0110", "0098", "0097", "0004", "0021", "0039", "0041", "0055"]
last_reconciled: "2026-08-12"
---

# Hermes Provider Home

> 本章只回答 Hermes 自己的 Home 装什么、谁拥有语义、怎样挂载和恢复。OC 全局存储拓扑见
> [`storage-plane.md`](storage-plane.md)。
>
> **生产状态：** `provider-hermes` 已激活；Hermes Home 已零复制接管到
> `$OC_STORAGE_ROOT/providers/hermes/home`，legacy 根不再是运行入口。

## 0. 一句话

**Hermes Home 是常驻 Hand 的原生 Provider state，不是 OC Brain Home。**

Hermes 与 Claude Code、Codex 等 Hand 在执行地位上平级；它额外常驻，是因为承担 Gateway、外部事件、
cron 触发与临时 Agent Run。这个运维差异要求 OC 托管它的位置与恢复，但不把它升级成业务 authority。

常驻只描述生命周期，不描述所有权：Hermes 可以唤醒或充当执行 Hand，不能绕过 Brain 直接拥有
Workflow、WorkItem、Card/DAG、OC Memory 或业务状态。

## 1. 物理位置与所有权

```text
$OC_STORAGE_ROOT/
├── providers/hermes/home/     # HERMES_HOME；Hermes 原生格式
├── durable/git/               # OC Memory / Work Unit / Project runtime / ledgers
├── durable/desks/             # Central Desk
└── state/tenants/*/oc.db      # OC 运行态
```

`HERMES_HOME` 精确指向：

```text
$OC_STORAGE_ROOT/providers/hermes/home
```

职责边界：

| 谁 | 拥有什么 |
|---|---|
| Storage | 物理地址、目录 contract、最小挂载、停写迁移、备份 policy、Doctor、恢复/回滚 |
| Hermes | `config.yaml`、`SOUL.md`、cron、session、private memory、profile 等上游格式与行为 |
| Brain MCP | 认证与用例编排；按需通过 provider adapter 消费 Hermes cron/gateway，不解析任意内部文件 |
| 业务领域 | Project、WorkItem、Backlog、Memory、Team 等语义与 authority；不寄居 Provider Home |

“在 Storage 根下”只表示物理托管；不表示 Storage 或 Brain 接管 Hermes 的内部 schema。

## 2. Provider Home 内容分类

| 内容 | 语义 owner | 普通 provider snapshot | 丢失后的处理 |
|---|---|---|---|
| `config.yaml` · `SOUL.md` | Hermes configuration | ✅ 白名单 | 从 snapshot 恢复 |
| `cron/` | Hermes 原生调度 authority | ✅ jobs 白名单 | 恢复后由 Hermes 重载 |
| `memories/MEMORY.md` · `USER.md` | Hermes 私有注入面 | ✅ 白名单 | 从 snapshot 恢复 |
| `scripts/` · `skills/` · `plugins/` · `workflows/` | Provider 能力文件 | ✅ 白名单 | 恢复或重新物化 |
| `profiles/` · `sessions/` | Provider 身份/会话结构 | 只保留 contract 所需空结构 | profile 可重建；会话按当前 policy 可丢 |
| `state.db` | Hermes 本地运行态 | ❌ 普通白名单不含 | 重建；迁移时仍做 SQLite integrity 检查 |
| `.env` · token · 登录凭证 | secret | ❌ 明确排除 | 独立加密/人工 secret runbook |
| logs/cache/tmp · `.npm` · plugin cache | 可弃 | ❌ | 重建 |
| Hermes Kanban | 已退役 | ❌ 不迁 | 不恢复；Card authority 是 OC Backlog |

Provider snapshot 是可检查的 `snapshot.json + payload/`，创建时必须停写、通过 provider contract 与
secret gate。它不是整个 Home 的磁盘镜像，也不替代 secret 恢复。

## 3. Memory 分界：fresh cutover，两处 authority

Legacy `hermes-home/memories/{MEMORY.md,USER.md}` 曾同时被当作 Hermes 注入面和 OC 全局记忆。当前裁决是不迁旧 OC 业务数据:

1. 原文件随 Provider Home 保留，继续只服务 Hermes 原生 continuity。
2. OC `memory.global` 从新 Brain Memory 链路开始，不从 Provider 文件播种旧内容。
3. 两处不双写、不自动同步，也不拿 Provider 文件作为 OC Memory 的回退。

以后需要进入 OC 跨 Hand 语义记忆的内容，经 Memory 领域流程写入 `memory.global`；只影响 Hermes
人格/会话的内容留在 Provider Home。这样删除或替换 Hermes 不会带走 OC 的长期事实。

## 4. 挂载边界

```text
Hermes Agent ─┐
              ├─ RW: $OC_STORAGE_ROOT/providers/hermes/home  （仅 provider 子树）
Hermes WebUI ─┘

Brain MCP / Cockpit ── 按职责挂 Storage 根，经 Catalog 访问 OC stores
External Hands        ── 经 Brain MCP/Context Resource 访问，不直挂 Storage 根
```

- Agent 与 WebUI 共享同一 Provider Home，因此同一份 Hermes config/profile/session 可被两者使用。
- 不得为了让 cron 或 usage 方便而把 `$OC_STORAGE_ROOT` 全根挂给 Hermes；需要的 OC 动作经 Brain 工具。
- Hand workspace 和 Notebook 都在 Provider Home 之外，避免临时产物、项目代码或个人知识库被 provider
  backup 扫入。
- Brain 对 Hermes 的合法耦合面是声明过的 provider adapter（当前 cron/gateway），不是任意路径读取。

## 5. 迁移与回滚

Provider 是独立 activation scope `provider-hermes`：

1. 在线阶段只做只读 inventory/preflight；不能把活跃 Home 声称为最终副本。
2. 维护窗口停止 Agent、WebUI、cron 与其他写者。
3. 空间足够时 copy；同一文件系统空间不足时用 journal 驱动 rename adoption。
4. OC-owned、retired 与 cache 排除项进入 `recovery.legacy-provider` quarantine，不在迁移中删除。
5. 验证原生 contract、文件 type/mode/hash/symlink、SQLite integrity，再写 activation evidence。
6. 观察期内无漂移时可零复制 rollback；回滚将 scope 标记为 `revoked`，部署门重新关闭。

功能 cutover 已完成。严格灾备完成门仍要求 provider snapshot 位于 `$OC_STORAGE_ROOT` 外并完成空根 restore drill；该项按创始人决定延期为 TODO。

## 6. 实例、profile 与 workspace 不混

| 层 | 是什么 | 规则 |
|---|---|---|
| Provider 实例 | 常驻 Hermes 服务 | 当前一个；不为 Project 重启或复制 |
| Profile | Hermes 内部身份/状态包 | 上游原生机制；状态隔离不等于文件系统沙箱 |
| Workspace | Hand 当前处理的项目目录 | 每项目独立，在 Provider Home 之外 |
| Principal | OC 认证与数据归属主体 | 由 Brain/Storage 落实，不等同 Hermes profile |

多项目切 workspace，不创建“每项目一个 Hermes Home”。多 principal 的 OC 数据隔离由 tenant DB、Desk
和领域 visibility 实现，不能把 Hermes profile 当安全边界。

## 7. 不变量

1. Hermes 是 resident provider/Hand，不是 Brain、Kanban authority 或 OC 数据 owner。
2. Provider Home 保持上游原生形状；OC 只通过 contract 管理，不 fork 内部 schema。
3. Agent/WebUI 只挂 provider 子树，不能获得 OC Storage 全根。
4. OC DB、Memory、Project、Backlog、Ledger、Desk 不住 Provider Home。
5. Hermes private memory 与 OC Memory 在 cutover 后不双写、不自动同步。
6. secret 不进入普通 Git/snapshot；Provider snapshot 是白名单，不是整盘镜像。
7. 仅设置路径不等于完成迁移；无停写、verify、activation、离机恢复证据就 fail closed。
8. quarantine 只服务短期回滚，禁止正常读取，也不冒充备份。

## 8. 相邻章节

| 想知道 | 去哪 |
|---|---|
| Storage 根、Catalog、Desk、备份与 activation | [`storage-plane.md`](storage-plane.md) |
| Git 与 snapshot 拓扑 | [`repo-topology.md`](repo-topology.md) |
| principal/visibility/tenant DB | [`tenancy.md`](tenancy.md) |
| Memory 的 OC authority | [`memory-plane.md`](memory-plane.md) |
| Hermes cron/gateway 的运行部署 | [`system-topology.md`](system-topology.md) |

---
*维护：Hermes 原生内容、挂载或恢复 policy 变化时就地更新本章；OC 业务存储变化写 `storage-plane.md`。*
