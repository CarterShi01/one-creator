# CLI 工具来源参考（历史目录说明）

本文保留旧 CLI 工具分类的研究记录；实际可运行工具现在跟随 consumer 或 `substrate/tool_access/`。这里所述
**命令行手**是
手(或大脑)直接 `exec` 的 CLI 二进制。**按工具分子目录,每目录一台 CLI**;没具体实现的**目录占位**(`.gitkeep`)。

> 设计原则(承接 `docs/design/README.md` glue-only / 不锁死):同一作用进同一功能区;能换就别焊死。
> 隔离机制(per-profile vs 共享身份)见 [`../../docs/workmode-pattern.md`](../../docs/workmode-pattern.md)。

## 组件一览

| 子目录 | 作用(7 类里) | 被哪个 role 用 | 隔离/身份 | 状态 |
|---|---|---|---|---|
| `cc/` | **A 造物万能手**:编码/文档/PPT/分析 | **所有 worker**(每 profile 各驱自己的 CC) | per-profile(`CLAUDE_CONFIG_DIR`),凭证共享一份 Max OAuth | ✅核心 |
| `gh/` | A:GitHub 操作(PR/CI/issue) | dev · devops | **共享一身份**(`GH_CONFIG_DIR` 固定路径,全 profile 同账号) | ✅已接 |
| `codex/` | A:备用编码手 | (未来)dev | per-profile(`CODEX_HOME`) | 占位(未启用) |
| `video-render/` | **B 媒介**:渲染视频(CC 写脚本,这里渲染) | content-writer · designer | 无状态 CLI(算力本地) | 内容期 |

> 会计(金蝶/用友)等对口中国税务的,交 human(`accounting`),不在此建 CLI 手。
> 命中对外/花钱/删数据 → L6 七类硬门(super-team-map §6.2)。
