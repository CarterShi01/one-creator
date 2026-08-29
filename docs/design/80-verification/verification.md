---
doc: design
title: "验证策略"
status: current
summary: "验证从模块纯规则、架构依赖、Contexture 编译和协议合同逐级扩到真实 Host、安装、live Hand、Runner 与模型内容收据。"
canon: verification
last_reconciled: "2026-08-29"
owns: [architecture-gates]
acceptance_questions:
  - "验证金字塔从最小单元到真实模型旅程包含哪些层？"
  - "哪些静态闸证明模块边界、Contexture 声明和生成物没有漂移？"
  - "offline、install、live、hand、release 各档收据证明什么？"
  - "真实模型 E2E 怎样区分协议成功与回答内容正确？"
  - "已知验证断点应怎样记录，为什么不能被其他绿色测试掩盖？"
---

# 验证策略

术语索引：[Contexture](../glossary.md#contexture)、[Role](../glossary.md#role)、[Application](../glossary.md#application)、[Domain](../glossary.md#domain)、[Host](../glossary.md#host)、[Hand](../glossary.md#hand)、[Runner](../glossary.md#runner)。

验证目标不是累计绿色命令，而是为每条关键架构承诺提供最小、可重现、会变红的证据。越靠内层越快，
越靠外层越接近真实部署；外层不能替代内层对失败原因的精确定位。

## 1. 分层

```text
Domain / Application selftests
  → module layout and dependency gates
    → Contexture compile/list/inspect
      → protocol and unified Host tests
        → generated manifest/model drift checks
          → Distribution + Runner selftests
            → install/live Hand/Runner E2E
              → true-model response-content E2E
```

## 2. 架构闸

模块布局检查 `api/application/domain/adapters` 与 import 方向；Application root 检查 Runtime 唯一组合；
single facade 检查 `:8932` Runtime Host。Architecture 专项闸另行证明独立数据和独立 Index、unbound、两查询
工具、无 Resource/invoke、Provider 深层披露、认证全拒绝矩阵及三目标严格 profile。Runtime 负向闸继续证明
Architecture/Brain 不回流 Runtime，目录派生 Role 在两棵树都不存在；capability manifest `--check` 防止公开面漂移。

## 3. 红例纪律

一个 gate 必须有自测能故意制造非法依赖、悬空 source、错误路由或漂移生成物并看到失败。只跑真实仓
绿色而没有红例，无法证明 gate 真在守规则。组合 gate 的失败逐项报告，不能因为后续检查绿色就覆盖
前面的断点。

## 4. 已知断点表达

当前验证中若某检查与架构迁移不一致，应作为具名断点记录到收据和最终报告，并单独修复；其他核心
检查通过只能说明各自范围，不能把组合结果写成全绿。

代码锚点：`tools/verification/agent_interface_gate.py:1`、
`oc_app/tests/check_system_roles.py:1`、`oc_app/tests/check_application_root.py:1`、
`oc_app/tests/check_single_facade_host.py:1`、`distribution/tests/selftest_v2.py:1`。

Architecture 锚点：`oc_app/tests/check_architecture_disclosure.py:1`、
`oc_app/tests/check_architecture_service.py:1`、`oc_app/tests/check_architecture_auth.py:1`、
`distribution/tests/selftest_architecture_profile.py:1`。
