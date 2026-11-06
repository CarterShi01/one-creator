---
doc: design
title: "外部源码与参考材料供给"
status: current
summary: "外部来源按包依赖、固定源码、运行时工具和研究引用四种模式供给；上游正文不以普通 Git 文件混入 OC 自有源码。"
canon_ref: delivery
last_reconciled: "2026-09-12"
owns: [external-source-supply]
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# 外部源码与参考材料供给

外部项目必须按**消费方式**进入 OC，而不是按“当时方便复制到哪里”进入仓库。来源 URL、不可变版本、
许可证、用途和 owner 都要可追溯；上游源码、OC 适配代码和生成产物必须分开。

## 1. 四种供给模式

| 模式 | 适用对象 | 仓库保存 | 获取与验证 | 示例 |
| --- | --- | --- | --- | --- |
| 包依赖 | 有稳定语言包和公共 API 的库 | 直接依赖声明与 lockfile | 包管理器按锁解析；CI 构建与测试 | `contexture-mcp`、Python/npm 依赖 |
| 固定源码 | 构建必须读取完整上游 tree，或 OC 维护窄 patch | `source.lock.yaml`、OC patch、构建 glue | `ops/source_manager.py` 按完整 commit 拉到 gitignored `vendor/`，验证 origin/HEAD/clean 后物化 | Omnigent、Happy；外部 Agent 在自有软件包中管理 |
| 运行时工具 | 通过 CLI、HTTP、MCP 或容器调用的独立工具 | Port/[Adapter](../glossary.md#adapter)、协议、版本与部署声明 | 健康检查真实调用边界；业务代码不 import 私有实现 | ASR command、Provider API、独立服务 |
| 研究引用 | 只用于比较、策展、provenance 或拒绝记录 | URL、commit/ref、license、采纳/拒绝摘要 | 人工 Review；不进入 build、runtime、install 或 capability manifest | Team source registry、ADR reference |

同一来源只能在一个当前模式中承担一种明确责任。研究引用升级为真实依赖时，必须显式迁入前三种模式；
真实依赖退出后应降回 provenance 摘要，而不是留下完整源码快照。

## 2. Git 边界

普通 Git 文件只保存 OC 自有代码、OC 维护的 patch、依赖声明和必要的审计摘要。以下内容不得作为普通
tracked tree 长期保留：

- 未被调用的完整第三方仓库；
- 上游自己的 CI、Issue template、示例应用和安装器；
- 已完成策展且没有 runtime/build caller 的历史快照；
- 仅靠“目录存在”通过健康检查的 provider；
- 与真实 checkout 路径不一致的 `.gitmodules` 声明。

Submodule 只适用于必须在源码仓中保留独立对象身份、且确有重复研究或构建消费者的固定 tree。纯研究来源
默认只留 registry pointer；构建依赖默认使用固定源码模式。删除 HEAD 中的上游副本不重写历史，原始证据仍可
按引入提交恢复。

本章是 delivery 分区 [canon](../glossary.md#canon) 的附属责任，不重新定义 Distribution 或运行时 owner。

## 3. 版本、许可证与完整性

每个外部来源至少记录：

1. canonical repository URL；
2. 完整 40 字符 commit 或包管理器锁定版本；
3. license/SPDX 与使用限制；
4. owner、用途、消费者和供给模式；
5. OC patch 的路径和摘要；
6. 可执行的健康或契约验证。

固定源码由 `SourceLock` 限制 checkout 必须位于 gitignored `vendor/`，并检查 origin、HEAD 和 clean tree。
有 patch 时，构建输入写入 content-addressed `.gen/build-sources`，部署不修改上游 checkout。

## 4. 所有权与代码量

上游源码不计入 OC 自有源码。以下内容仍属于 OC：

- Port/Adapter、Provider wrapper 和业务策略；
- source lock、构建与部署 glue；
- OC 自己维护的 patch；
- 对外部边界的 contract、健康检查和回归测试；
- 采纳/拒绝摘要及 provenance registry。

代码量报告至少分为 `oc-owned-source`、`external-tracked-source`、`external-local-checkout`、
`generated-artifact` 和 `reference-only`，不能用目录位置推断所有权。

## 5. 验证和退出

新增或升级外部来源时，验证必须证明真实消费行为，而不是只证明文件存在。退出时按模式处理：

- 包依赖：删除 import/声明并重锁；
- 固定源码：删除 source lock、patch、环境选择和构建调用，本地 checkout 可重建地清理；
- 运行时工具：先删除 caller 和部署入口，再撤销服务与凭据；
- 研究引用：保留必要 provenance，删除 snapshot/gitlink 和同步入口。

代码锚点：`pyproject.toml:1`、`ops/source_manager.py:1`、`ops/environments/core.yaml:1`、
`docs/reference/team-sources/sources.yaml:1`、`oc_app/modules/information/adapters/material_extractor.py:1`。
