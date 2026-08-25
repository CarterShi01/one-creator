---
doc: design
title: "Tools — 一段自动化凭什么留在仓里"
status: current
canon_ref: selfcheck
owns: [tools]
summary: "tools/ 是开发生命周期边界：只容纳闸、生成/发布和一次性迁移；生产 CLI、worker、协议 Host、业务策略和权威写路径均不得进入。"
last_reconciled: "2026-08-25"
---

# Tools

## 它解决什么问题

一段自动化写下去容易，判断它属于开发期还是生产期、**什么时候该删掉**很难。`tools/`
不是一个可以逃避分层的杂物间，而是开发生命周期边界：生产运行图不能依赖它。

## 三类，各自的准入与退休判据

| 类 | 例子 | 生命周期 | 判据 |
|---|---|---|---|
| **闸** | `check_comment_hygiene.py`、`assert_comment_only.py`、`verification/check_agent_interface_dependencies.py` | 与被守的规则同寿 | CI 依赖它判红绿，删规则才能删闸 |
| **发布** | `gen-cockpit-artifacts.py`、`publish-cockpit.sh`、`release-cockpit.sh` | 与目标环境同寿 | 产物要送到哪、幂等吗、失败怎么回滚 |
| **一次性迁移** | `migration/reconcile_account_admission.py` | 迁完即死 | **迁移目标一旦成为现状，脚本必须删除** |

**一次性迁移脚本在其迁移完成后必须删除**——这是本章唯一真正的不变量，现在没有任何机器
守着它。每份迁移脚本都必须写清目标状态、幂等性与删除条件；“也许以后还能用”不是保留理由。

## 不存在第四类：运行时固定逻辑不是 Tool

曾经的 `tools/script/` 把 cron、通知、Idea Top-3 与 reflux 触发器称为“第四类”。这个分类已经
取消：**由系统、cron、Compose 或生命周期安装器调用的代码就是产品代码**，不能因为它是
确定性的就离开应用分层。

现有归属是：

- `oc_app/hosts/cli/`：人或运维调用的生产 CLI；
- `oc_app/hosts/workers/`：cron 和后台触发入口；
- `oc_app/hosts/telemetry/`：OTLP 等入站协议；
- `oc_app/modules/*/{application,domain,adapters}`：用例、规则与外部状态实现；
- `oc_app/platform/`：真正跨领域的技术适配器；
- `distribution/lifecycle/`：安装到 [Hand](../glossary.md#hand) 的生命周期资源。

依赖方向是 `tools → 产品公开/组合 API`；产品运行根反向导入或执行 `tools` 一律判红。

## 自检

```bash
python3 tools/verification/check_agent_interface_dependencies.py   # 顶层依赖方向闸
python3 tools/architecture/check_oc_app_architecture.py             # 含生产态 tools 依赖闸
python3 tools/check_comment_hygiene.py origin/<base-branch>        # 注释纪律(CI 用)
```

架构闸扫描 OC App、[Distribution](../glossary.md#distribution)、Ops、
[Storage](../glossary.md#storage)、[Cockpit](../glossary.md#cockpit) 与
[Runner](../glossary.md#runner) 的运行代码和命令，禁止
`tools.*` import、`python tools/...` 与 `/one-creator/tools/...` 生产入口。
