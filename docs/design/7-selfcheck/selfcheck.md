---
doc: design
title: "自省 — 架构、合同、生成物与真实入口的验证网"
status: current
canon: selfcheck
owns: []
summary: "验证从静态依赖闸、Contexture 编译、Module 合同与生成物漂移逐级扩到真实 Host、安装、live Hand 和 e2e；当前组合 offline 闸有三个 fail-closed 断点，其余核心校验可独立运行。"
acceptance_questions:
  - "哪些机器闸阻止 OC App 分层重新退化？"
  - "MCP、HTTP 与 Runner 如何证明共享业务边界而协议独立？"
  - "生成物怎样防止落后于声明？"
  - "从离线到发布共有哪几档验证？"
  - "默认校验怎样保证不调用计量模型？"
last_reconciled: "2026-08-25"
---

# 自省

术语：[Capability](../glossary.md#capability) · [Distribution](../glossary.md#distribution) ·
[Domain](../glossary.md#domain) · [Hand](../glossary.md#hand) · [Host](../glossary.md#host) ·
[Module](../glossary.md#module) · [Module API](../glossary.md#module-api) ·
[Runner](../glossary.md#runner) · [Storage](../glossary.md#storage) ·
[principal](../glossary.md#principal) · [Application](../glossary.md#application)

## 这一枝解决什么问题

设计声明、公开合同、生成物和实际运行入口必须同时成立。只测函数会漏掉装配与协议断裂，只跑真实
Agent 又昂贵且难定位。验证网把失败从便宜、确定性的静态闸逐层推进到真实进程和发布旅程。

## OC App 架构与合同

核心离线门：

| 门 | 守什么 |
|---|---|
| `tools/architecture/check_oc_app_architecture.py` | 顶层目录、四层依赖、同名 Capability、跨 Module API、无环、runtime 不依赖 tools |
| `uv run contexture check` | Contexture app 可编译、Role/Tool 声明合法 |
| `oc_app.tests.check_application_root` | 当前 Role/Tool roster 与真实 root 一致 |
| `oc_app.tests.check_single_facade_host` | 一次编译、同一 Channels、MCP/HTTP/Machine mount |
| `oc_app.tests.check_runtime_http` | 真实服务认证和并发 principal 隔离 |
| `oc_app.tests.check_runner_http` | machine credential、scope、identity、idempotency |
| `tools/verification/check_final_architecture_readiness.py` | 单一 :8932 门面、内部引擎不暴露、Runner outbound-only |

业务行为由 `oc_app/tests/check_*_domain.py`、repository/CAS、两面 parity 与关键 journey 覆盖。测试集中在
`oc_app/tests/`，生产 Module 不携带测试 runner；静态架构闸另外提供自己的 red/green fixture。

## 当前验证断点

`agent_interface_gate.py offline` 当前不能形成全绿收据，仓内有三个 fail-closed 断点：

- `tools/verification/check_domain_layout.py:10` 仍把根目录设为不存在的 `oc_app/domains`，第一步直接
  `FileNotFoundError`；
- `tools/verification/check_agent_interface_dependencies.py:58` 按顶层 import 名称禁 `runner`，会把
  `oc_app.machine_api` 对同包 `runner.py` 的相对导入判成消费仓根 Runner；
- `external/validate.py:67` 的闭集只接受 catalog 六类目录，而 Git 当前仍跟踪 `external/dmz_proxy`，
  external catalog gate 因此失败。

这些失败表示总闸尚未与当前目录形态闭合，不能把单项绿色表述成 offline gate 绿色。当前可独立通过的
核心证据包括 Contexture 编译、Application root、runtime HTTP、single facade Host、final architecture、
Distribution contract、Runner release、设计文档和 Architecture model 校验。

## 生成物漂移门

生成物必须可由声明确定性重建并提交：

```bash
python3 tools/distribution/compile_capability_manifest.py --check
python3 tools/architecture/gen_system_model.py
python3 docs/adr/scripts/gen-design-index.py
git diff --exit-code -- .gen/oc-app-capability-manifest.v2.json \
  oc_app/modules/architecture/adapters/declaration_data/views/system-model.v1.json \
  docs/design/README.md
```

Capability manifest、Architecture system model 与 Design index 都不是手写真相；源改变而忘记重编时，
manifest 自带 `--check`；另外两类生成器写出确定性结果，由随后限定路径的 Git diff 检查漂移。

## 分层验证档位

`tools/verification/agent_interface_gate.py:15` 是 Agent 接口主编排器：

| 模式 | 增量验证 |
|---|---|
| `offline` | 架构、Module、真实本地 Host、manifest、Distribution/Runner/External 合同 |
| `install` | 原生目标安装事务 |
| `live` | 真实 OC App Agent interface |
| `hand` | Hand smoke |
| `release` | e2e dry + Runner zone0 |

每步独立超时、写 log，并原子更新 receipt；第一处失败立即停止。Offline 默认不调用计量模型；需要
凭据或真实 Hand 的档位必须显式选择。

`e2e/` 另按 cases、journeys、scenarios 验单能力、跨入口旅程和多面并行，详见
[`e2e.md`](e2e.md)。

## 文档与注释

`docs/adr/scripts/validate-adr.py:455` 守 Canon 唯一性、frontmatter、活代码锚点、篇幅与终态文风；
`tools/check_comment_hygiene.py:1` 守代码注释不混入决策史。设计索引由生成器维护，不手改生成区。

## 新能力落位

| 变化 | owner | 必须补的门 |
|---|---|---|
| 新业务事实 | `modules/<name>` | Module API/Domain/Repository + architecture gate + contract tests |
| 新 Agent 能力 | `capabilities/<name>` | 同名 Module API + Contexture root + manifest drift |
| 新人面路由 | `http_api` 显式闭集 | HTTP contract + Module parity |
| 新机器协议 | `machine_api` | credential/scope/idempotency + client contract |
| 新物理 store | `storage/core/layout.yaml` | custody/recovery + path boundary + restore test |
| 新 Hand target | `distribution` | render/install/upgrade/rollback/uninstall |

实现锚点：`tools/verification/agent_interface_gate.py:15`、
`tools/architecture/check_oc_app_architecture.py:99`、
`oc_app/tests/check_single_facade_host.py:49`、
`docs/adr/scripts/validate-adr.py:455`。
