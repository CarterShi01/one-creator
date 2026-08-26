---
doc: design
title: "交付与分发架构"
status: current
summary: "Distribution 将 Contexture 编译出的目标无关 capability manifest 转换成 Hand 安装计划，以事务和 owned-file ledger 实现校验、升级、回滚与卸载。"
canon: delivery
last_reconciled: "2026-08-26"
owns: [distribution]
acceptance_questions:
  - "Distribution 的输入、输出和不允许复制的内容分别是什么？"
  - "为什么每个 Hand 只需要一个 live OC App MCP 注册？"
  - "安装事务怎样准备、校验、提交和回滚？"
  - "owned-file ledger 怎样使升级与卸载不破坏用户文件？"
  - "Claude Code、Codex、Hermes 的差异应该在哪一层表达？"
---

# 交付与分发架构

Distribution 解决“已编译的 OC App 能力怎样进入不同 [Hand](../glossary.md#hand)”；它不决定业务
能力是什么。上游输入是 [Contexture](../glossary.md#contexture) application 编译出的
`.gen/oc-app-capability-manifest.v2.json`，其中包含 endpoint、transport、公开 operation 和源摘要。

## 1. 交付物

每个目标安装包只包含：一个 OC App MCP registration、目标宿主需要的原生 plugin/command 壳、薄
lifecycle adapter、版本和完整性 metadata。Profile、Role、Skill、Tool 和业务正文 live 由 OC App MCP
提供，不复制进 Claude Code、Codex 或 Hermes Home。

## 2. 流水线

```text
Contexture app → capability manifest → release catalog
→ target planner → render staged tree → health/integrity validation
→ atomic commit → installed-state ledger → audit receipt
```

Planner 生成目标无关语义到目标文件的确定性计划；Renderer 只写 staging；Applier 验证 owned files 和
MCP registration 后原子提交。任一步失败都保留原安装或回滚到先前收据。

## 3. 所有权账本

installed-state 记录 release digest、目标、由 OC 拥有的文件、健康判据和回滚信息。升级只覆盖账本中
由 OC 拥有的路径；卸载只删除账本认领且摘要匹配的文件。用户文件、宿主其他 plugin 和 Provider 数据
不在清单中，不能被顺带清理。

## 4. 目标差异

Claude Code、Codex、Hermes 的配置格式、plugin 目录和 lifecycle hook 由 target adapter 处理。它们
都指向相同 OC App endpoint，认证材料按宿主安全能力安装。业务 Profile 不因目标不同分叉。

代码锚点：`tools/distribution/compile_capability_manifest.py:1`、
`distribution/plan/planner.py:1`、`distribution/render/renderer.py:1`、
`distribution/apply/transaction.py:1`、`distribution/model/installed_state.py:1`。
