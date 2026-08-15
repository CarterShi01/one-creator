---
doc: design
title: "多 Hand 平台投影 — Distribution target adapter"
status: current
adrs: ["0007", "0011", "0013", "0016", "0024", "0029", "0034", "0036"]
last_reconciled: "2026-08-15"
---

# 多 Hand 平台投影

平台投影的 authority 是 `distribution/`。Team 定义 Business Role 适用于哪个 Hand，Agent Profile 生成
平台中立的身份 release，Brain 生成机器可调用的 MCP client manifest；Distribution 才把二者翻译成
Claude Code、Codex、Hermes 或未来 Hand 的原生形态。

```text
AgentProfileRelease        McpClientManifest
         └──────────┬───────────┘
                    ▼
       Distribution resolve + validate
                    ▼
             InstallationPlan
          ┌─────────┼─────────┐
          ▼         ▼         ▼
   Claude Code    Codex     Hermes
      plugin      plugin    profiles
```

## 1. 平台中立与平台相关的边界

| 平台中立 | 平台相关 |
|---|---|
| Profile identity、instruction、Skill 内容 | 原生目录和 manifest |
| 逻辑 MCP/operation/resource ref | endpoint/config wire shape |
| Role 的 Hand 适用范围 | command/hook 支持与降级 |
| 安全约束和需求 | native validate/install/remove 命令 |

前一列由 Agent Profile/Brain 提供，后一列只允许出现在 Distribution target descriptor、renderer 和
applier。Brain 不得出现 `if claude/codex/hermes` 注册分支。

## 2. 当前三种 target

| target | 身份/Skill | 用户入口 | MCP | 生命周期 |
|---|---|---|---|---|
| Claude Code | `.claude-plugin` + `agents/` + `skills/` | native commands | plugin `.mcp.json` | native hooks |
| Codex | `.codex-plugin` + skills | command 语义编译为 skills | plugin `.mcp.json` | standing instruction 降级 |
| Hermes | native profiles + per-profile skills | 直接使用 Brain MCP | profile `mcp_servers` | Provider native lifecycle |

降级必须显式写入 `InstallationPlan.degradations`；不允许静默丢失需求。

## 3. 加一只 Hand 的成本

新增 Cursor 等 target 时：

1. 在 `distribution/targets/<target>.yaml` 声明原生能力与发现方式；
2. 为 renderer 增加 target 输出；
3. 为 applier 增加事务协调与 native validation；
4. 增加 isolated native install/noop/rollback 测试；
5. 不修改 Domain、Brain、Team 或 Agent Profile schema，除非新平台暴露了真正的平台中立缺口。

## 4. 安装事务

每个 target package 都是 repo-less 的，携带 payload、digest、owner 与 applier。apply 分两阶段：

```text
prepare → 写 pending receipt / 备份 / 替换 owned files
native reconcile → 平台原生 validate/register
commit → 原子写 installed-state ledger
```

native reconcile 失败则 rollback 恢复精确旧树。用户文件、凭证、provider 数据库、会话和本地扩展不在
owned ledger 中，Distribution 不碰。

## 5. Open-closed 判据

一只新 Hand 接入合格，当且仅当：

- Distribution 之外没有平台分支；
- package 不包含 repo 路径或源编译器；
- 安装后通过平台官方发现/校验命令；
- 同 release 重跑是 noop；
- 升级只 prune 旧 owned file；
- 原生注册失败能精确回滚。

验证入口：

```bash
python3 distribution/tests/selftest_v2.py
python3 distribution/tests/selftest_native_install.py
bash tools/verification/agent-interface-gate.sh install
```
