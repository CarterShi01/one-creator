---
doc: design
title: "外部源码与参考材料供给"
status: current
summary: "依赖、固定上游源码、宿主工具与参考材料有独立来源合同；受保护产品包按显式清单与摘要组装，不把开发仓库整体交付。"
canon_ref: delivery
last_reconciled: "2026-11-12"
owns: [external-source-supply]
---

# 外部源码与参考材料供给

术语索引：[Team](../glossary.md#team)。

术语：[Adapter](../glossary.md#adapter)、[Hand](../glossary.md#hand)、
[authority](../glossary.md#authority)、[Host](../glossary.md#host)、
[Contexture](../glossary.md#contexture)。

## 1. 四类输入

| 输入 | 当前合同 | 使用边界 |
|---|---|---|
| Python/Node 依赖 | 根 `pyproject.toml/uv.lock`、各 package manifest/lock、native dependency locks | 安装解析和构建输入，不是线上安装成功回执 |
| 固定上游源码 | source lock 的仓库、完整 commit、checkout 与 patch 列表 | materialization 校验版本、dirty 状态和 patch 摘要 |
| 宿主运行工具 | 用户已有 Agent CLI、登录态和系统工具 | 包内声明能力不代表替用户安装并授权 |
| 参考材料 | 引用目录、Team source 声明和宿主 marketplace 描述 | 不是 OC 自有业务事实，也不代表运行时自动导入全部材料 |

## 2. 固定源码与补丁

`ops/source_manager.py` 从所选 environment 的 `source_locks` 读取声明。
Contexture 使用 `oc_app/runtime/contexture.source.lock.yaml`；
Happy 使用自己的 source lock，并作为 core 可选能力选择。
干净 checkout 位于被忽略的 `vendor`，带补丁的构建输入位于按内容寻址的 `.gen/build-sources`，
部署不原地修改上游 checkout。

Autopilot 有独立 Omnigent upstream manifest：固定版本 `0.14.0`、完整 commit、
包子集、两份受跟踪 patch 和禁更新检查的运行环境。
它不是把用户机器上任意 Omnigent 版本当成已验证输入；
release 构建将其与 OC 驱动一起纳入 native protection 与覆盖收据。

## 3. 产品包边界

`deployment/product-source-manifest.json` 声明 native/oc-app payload、排除项、
动态 import 审查、保护覆盖与 smoke imports。原生构建另以 pinned
python-build-standalone archive 和 SHA-256 选择平台 Python。
开发模式的 source product 与正式受保护包不是同一交付级别；
release gate 拒绝以含产品 Python 源码的开发包冒充正式产物。

保护工具证明指定清单被编译、覆盖和摘要一致，不证明业务无缺陷，
也不能省略开源许可、第三方材料访问条件或供应商账号授权。
源 manifest 出现某模块不代表该模块作为独立进程被启动；
原生启动列表仍由 `deployment/native/services.py` 决定。

## 4. 验证纪律

source-manager 的 validate/check 与下载/prepare 是不同效果；
本次只读取仓内锁、清单和测试，不 fetch 上游、不安装新供应商工具、不部署。
上游目录缺失不应通过仓内同名未跟踪旧目录自动补齐。
构建输入、构建输出、签名发布和真实用户验收分别按
[交付证据](delivery.md)判定。

代码锚点：`ops/source_manager.py:1`、`ops/environments/core.yaml:1`、
`oc_app/runtime/contexture.source.lock.yaml:1`、
`autopilot/omnigent/upstream.json:1`、`autopilot/packaging/build.py:1`、
`deployment/product-source-manifest.json:1`、
`deployment/native/locks/python.json:1`、`deployment/native/build_bundle.py:1`。
