---
name: context-governance
description: "Context 管理协议:维护各域 domain.yaml 的 carriers[] 与文档 schema,只管理 ref/carrier/lifecycle,不接管 repo/work/memory/artifact 正文本体。Trigger: 管理 context / 新增文种 / 新增 ref scheme / 文档生命周期。"
version: 1.0.0
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [context, registry, schema, lifecycle, manager]
    related_skills: []
---

# context-governance

Context domain 管的是 ref、载体注册、文档 schema 与生命周期规则。它不拥有被引用正文。

## 流程

1. 先读 `context/domain.yaml` 的 `carriers[]` 与 `context/core/carrier.schema.json`(字段闭集)。
2. 新增文种或 ref scheme 时,先写 registry/schema,再补 reader/template。
3. 跑 `python3 context/ops/validate_carriers.py`。
4. 涉及设计/ADR 文档时跑 `python3 context/documents/ops/validate-adr.py`。
5. 需要刷新索引时跑对应 `gen-*index.py`。

## 红线

- 不把 `repo://`、`work://`、`memory://`、`artifact://` 的正文复制进 registry。
- 新 scheme 必须先注册、再实现读门、最后暴露资源模板。
