---
doc: execution-plan
title: "外部源码快照退役执行计划"
status: approved
owner: repository-hygiene
created: "2026-09-12"
related:
  - ../design/50-delivery/external-source-supply.md
  - ../design/20-modules/information.md
  - ../reference/team-sources/README.md
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# 外部源码快照退役执行计划

## 0. 裁决与范围

Founder 决定保留 Information 产品能力。本计划只退役无实际执行 caller 的 ChubbySkills tracked snapshot、
已完成策展的 Oh My Hermes 历史快照，以及仅作研究用途的 Product Manager Skills gitlink；不删除
Information Module、Information Hermes、LangBot、RSSHub、Outbox、Cockpit 外部消息页面或数据 schema。

目标终态：

- 外部来源遵循包依赖、固定源码、运行时工具、研究引用四种模式；
- Git HEAD 不再保存无消费者的完整第三方源码仓；
- Team 研究来源只保留 URL、immutable ref、license 和采纳/拒绝摘要；
- Information 当前 VLM、可选 `trafilatura`、`OC_TRANSCRIBE_CMD`、抖音 caption 和文本 passthrough 保持不变；
- 生成 manifest、Panel role-map、Ops projection 与文档索引无漂移。

## 1. 基线与回滚点

执行基线为删除前 `master` OID。每个切片独立提交、验证并推送；回滚使用对应提交的父提交或定向 revert，
不从历史 snapshot 手工复制文件。第三方原始内容仍可从以下提交恢复：

- ChubbySkills 初始 submodule：`88feba0fd53b1d21c460f1639dcffc0cedcd7098`；
- ChubbySkills 普通 tracked snapshot：`f3ea9cca75751153a06f0847fc2def81c558a92a`；
- Oh My Hermes 初始 snapshot：`91b1c484e8816c47a3a77f004f5a4abf5c841bd6`。

禁止读取或提交 `.claude/`、`team/`；Git 操作通过 WSL，作者固定为
`cartarshi <cartarshi@users.noreply.github.com>`。

## 2. S1：设计与计划

动作：

1. 增加外部来源供给设计；
2. 增加本执行计划；
3. 更新设计索引；
4. 运行文档 schema、索引与链接校验。

退出条件：设计分区责任闭集、索引和新文件校验通过；不改运行代码。

## 3. S2：退役 ChubbySkills snapshot

当前事实：`MaterialExtractorAdapter` 只定义 `SKILLS_DIR`，没有 import、subprocess 或 script resolver
消费上游；测试只断言目录存在。当前实际 enrich 逻辑不依赖该 snapshot。

动作：

1. 删除 `oc_app/modules/information/providers/chubbyskills/upstream/`；
2. 删除 provider README/runtime descriptor 与 Information topology 中的虚假 processing connection；
3. 删除 `DEFAULT_SKILLS_DIR`、`SKILLS_DIR` 和目录存在测试；
4. 删除 architecture owner 中只为该 provider 存在的声明；
5. 删除 Cockpit fixture 中 ChubbySkills connection；
6. 删除根 `.gitmodules` 的失效 ChubbySkills stanza；
7. 增加 hygiene 门，禁止该 snapshot 和旧路径恢复；
8. 更新 Information 文档，说明实际材料抽取边界。

必须保持：纯文本、图片 VLM、文章 fallback、视频 command、抖音 caption、Information event/triage/delivery。

验证：Information 单测、OC App module/architecture gate、capability manifest freshness、Cockpit UI contract、
Ops runtime generation、repository hygiene。

## 4. S3：退役 Team reference 源码

动作：

1. 将 Oh My Hermes 的来源、license、引入提交、采纳项和拒绝项收敛到 `sources.yaml`/README；
2. 删除 `docs/reference/team-sources/oh-my-hermes/` 完整 snapshot；
3. 删除 Startup Catalog 中只为该 snapshot 存在的 compose-reference；
4. 将 Product Manager Skills 从 gitlink 降为 registry pointer，保留 repository/ref/license/miner；
5. 更新 `write-prd` 等 provenance 文案，不再指向必须初始化的本地源码路径；
6. 更新同步脚本/README，使 registry-only 来源不要求 submodule；
7. 增加 hygiene 门，禁止已退役 snapshot 恢复。

验证：Team capability 编译、source registry schema、Startup Catalog、Panel role-map freshness、Distribution release
freshness、文档链接和 repository hygiene。

## 5. S4：生成物与全量验证

按现有生成器重建且只提交发生语义变化的 tracked 产物：

- `.gen/oc-app-capability-manifest.v2.json`；
- `cockpit/panel/resources/role-map/current.v1.json`；
- `.gen/ops/core/*.json` 和 `ops/compose/stack.yml`；
- Distribution release manifests/bundles（仅当编译输入变化）；
- `docs/design/README.md`。

最终验证至少包括：

1. OC App architecture/module/contracts；
2. Information 单测与 J06 contract architecture；
3. Team capability/materialization 相关自测；
4. Distribution deterministic release freshness；
5. Ops generation/startup catalog；
6. Cockpit TypeScript、build 与相关 UI contract；
7. ADR/docs validation；
8. `git diff --check`、残留路径搜索和净减统计。

## 6. 验收与非目标

验收：

- Git HEAD 不含两个第三方 snapshot 和 Product Manager Skills gitlink；
- Information 实际 enrich、event、Officer、delivery 与 Cockpit 路径保持；
- Team 研究 registry 可追溯但不携带上游源码；
- 外部构建依赖继续由包锁或 `source.lock.yaml` 提供；
- 本地与远端 `master` OID 一致。

非目标：不重写 Git 历史，不删除 gitignored `vendor/contexture`，不改变 Information 产品范围，不核生产真实
消息流量，不处理 tunnel compat copy 或其他一次性迁移器。
