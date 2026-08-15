---
doc: design
title: "Agent 接口安装与分发架构 — Distribution v2 与 oc 动词"
status: current
canon: install-distribution
adrs: ["0094", "0040", "0013", "0007", "0064"]
last_reconciled: "2026-08-15"
---

# Agent 接口安装与分发架构

## 0. 范围与结论

本文只讨论“给 OC 的 Hand 安装东西”，不讨论 Infra `up/install`。用户感知面只有：

```bash
curl -fsSL http://<brain>/oc | sh
oc join
oc sync
oc doctor
oc runner install       # 独立、显式、可选
```

`distribution/` 是这个产品面的唯一 Owner。它消费 Brain 与 Agent Profile 的发布物，生成 repo-less、
可校验、可回滚的 CC/Codex/Hermes 原生包。Team、Domain 与 Brain 的源码不会进入目标包。

## 1. 编译链

```text
Domain Managers ─→ DomainSurfaceCatalog ─┬─→ Brain McpClientManifest ─┐
                                         └─→ System Profiles          │
Team public API ─────────────────────────────→ Business Profiles       │
                                                   │                   │
                                                   └→ AgentProfileRelease
                                                            │         │
                                                            └────┬────┘
                                                                 ▼
Distribution: resolve → render → package → publish → apply
                                                                 │
                                    Claude Code / Codex / Hermes Provider Home
```

Brain MCP 与 Agent Profile 是平级输入；Distribution 不从 Team 或 Domain 临时编译。发布前的编译失败会
阻断包生成，运行时安装永远只读不可变 release。

## 2. Distribution v2 目录

| 目录 | 职责 |
|---|---|
| `entrypoints/` | `/do`、`/next`、`/team` 等 vendor-neutral 用户 workflow |
| `lifecycle/` | session-start 等 vendor-neutral 策略及目标适配 |
| `targets/` | Hand feature、降级规则、安装描述符 |
| `resolve/` | 两份 release 的 join 与 applicability 检查 |
| `render/` | 生成目标原生 plugin/profile 文件树 |
| `package/` | 确定性、repo-less tar 与 manifest |
| `bundle/` | Brain HTTP 只读发布路由 |
| `apply/` | prepare/commit/rollback、owned-file ledger |
| `cli/oc` | join/sync/doctor/runner 用户动词 |

## 3. 三种目标形态

- Claude Code：标准 `.claude-plugin/plugin.json`、agents、skills、commands、hooks 与 `.mcp.json`；
- Codex：本地 marketplace 和 `.codex-plugin/plugin.json`，不支持的 Profile/command 确定性降级为 Skill；
- Hermes：Provider Home 中的 native profile；OC-owned 正文与用户 config/session/memory 分离。

目标差异只存在于 renderer 和 adapter。上游 Agent Profile 与 McpClientManifest 不携带目标安装路径。

## 4. 安装事务

每个目标使用独立根目录和 durable ledger：

```text
~/.oc/installations/<target>/<scope>.json
```

apply 遵循：

1. 校验 package schema、每个 payload digest 和 release digest；
2. `prepare` 到 staging，记录 pending receipt；
3. 检查旧 ledger、未知文件、stale owned files 与 ownership 冲突；
4. 调目标原生 validate/register；
5. 成功后原子 commit 新 ledger；失败则按 receipt 精确 rollback；
6. 相同 release 重复执行返回 noop。

未知文件默认不覆盖、不删除；`--adopt` 只接管逐字节匹配的既有文件。Hermes config 使用字段级 merge，
不得覆盖用户 provider、认证、session 或 memory。

Claude Code 的 v1→v2 迁移也是这笔事务的一部分：只有旧 harness ownership stamp 存在时才归档
Team projector 写入的 commands/agents/hooks，并从 `settings.json` 中逐项移除对应 OC hook/statusline；
用户配置原样保留。迁移持久化 pending/committed receipt 与可恢复备份，目标原生校验失败时精确回滚。

## 5. `oc` 动词语义

| 动词 | 语义 |
|---|---|
| `join` | 探测 Hand、连接 Brain、首次应用当前发布物并写项目锚 |
| `sync` | 拉取新 release，事务化 reconcile 本机 OC-owned 内容 |
| `doctor` | 校验 Brain、manifest、目标原生注册、ledger 与项目锚 |
| `runner install` | 安装独立 Runner component；不随基础 join 偷装 |
| `run` | 使用已安装 Runner；缺失时明确引导安装 |

`sync` 不是重新生成 Team，也不是重装内部服务；它只让本机安装状态收敛到已发布 release。

## 6. 发布与运行时

Brain 的 bundle route 只发布版本化 manifest、tar 与 `/oc`。它不在请求期间编译。包必须可在没有仓库、
没有 Python 源码树的机器上安装；敏感凭证永远不进入 manifest、tar 或日志。

## 7. 验证门

```bash
bash tools/verification/agent-interface-gate.sh offline
bash tools/verification/agent-interface-gate.sh install
bash tools/verification/agent-interface-gate.sh live
bash tools/verification/agent-interface-gate.sh hand
bash tools/verification/agent-interface-gate.sh release
```

门依次覆盖编译漂移、事务与回滚、CC/Codex/Hermes 原生安装、线上版本一致、真实 Hand smoke 和完整 E2E。
