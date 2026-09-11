---
doc: evidence
description: "P5 File / TeamUsage / Ops 实际复核"
status: local-verified-production-blocked
last_reconciled: "2026-09-11"
---

# P5 File / TeamUsage / Ops 实际复核

## 范围与基线

在既有 P0–P4、O1 与 [P5 SQL 修复](oc-owned-storage-final-sql-review-2026-09-10.md)
之上复核实际代码与公开消费者。没有覆盖 Account read-only sidecar 修复，没有更改 SQL migration、
provider/native 内部或 owner 归属，没有创建 source/service registry。使用 WSL Ubuntu，
仓库虚拟环境 Python 3.14.7（可执行文件名为 `.venv/bin/python`，不是版本后缀文件）。
仅临时 Linux `/tmp` fixture、localhost HTTP 和临时私有 bare/GPG；不生产、不读真实 secret/env/home，
不部署、不提交或推送源码。测试内 Git 密文 commit/push 仅临时 bare，作者 Kexing Shi，无 AI 尾注。

## 逐项核实

1. **Usage source：确认并修复。** [装配](../../oc_app/bootstrap/operations.py)
   原 Hermes/OTEL 默认 source 共享，Hermes [公开 client](../../hermes/api/provider_client.py)
   每次取环境，存在 endpoint 漂移配旧 cursor 的实际路径。现在 OC adapter 只消费同一公开
   `/v1/usage/skills` HTTP 合同，host 一次冻结 endpoint/credential/source；不改 provider client 或内部。
   Hermes/Gateway 显式 endpoint 可作为单实例稳定身份；若 endpoint 是聚合/LB 则必须提供稳定实例
   OC_USAGE_HERMES_SOURCE / OC_USAGE_GATEWAY_SOURCE，不能靠注册平台猜身份。
   OTEL 必须 OC_USAGE_OTEL_SOURCE。source 摘要绑定显式身份与 endpoint，缺配置不采集，fake 显式提供。
   查询仍可运行而不触发 scrape。receiver source 是接收实例，不是假造 producer event ID。

2. **missing-series：未证明丢计，不改算法。**
   [counters](../../oc_app/modules/team/adapters/sql_usage.py) 原本合并 last/current；
   partial 成功或空观测不是 reset，缺失 b=8 后再见 b=10 只记2；完整观测仍逐序列做差，
   可见 total 下降记当前值。SQL revision 是收集 CAS 代次，不是 provider reset generation。
   未暴露 reset generation 的 provider 若重启后在下一次观察前超过旧值，不能凭累计数恢复所有调用；
   这是既有计数采样限制，不可用“缺席即清零”制造重复，不要求修改 provider 内部。

3. **Project resolver：确认直接公开对象绕过授权。**
   [ProjectContextStorage.resolve](../../oc_app/modules/project/context_storage.py) 原无 `_access`；
   真实 consumer 包括 [Knowledge promotion](../../oc_app/modules/project/application/knowledge_promotion.py)、
   [HTTP target 路由](../../oc_app/http_api/routes.py) 和
   [Contexture resolver tool](../../oc_app/capabilities/project/knowledge_tools.py)。补公共授权，
   list/route 已授权分支使用内部 resolver，保留输出形状；不把全局工具 discovery 本身变成业务数据读取。

4. **Desk restore native race：确认并修复。**
   [Desk](../../storage/desk.py) check-exists 后 rename 可覆盖竞态文件/空目录。
   提取 [Linux no-replace 原语](../../storage/files.py)，同时复用在原
   [owner directory publication](../../storage/owned_backup.py)；无平台原语时 fail closed，不回退普通 rename。
   独立原生进程在检查后先建目标：文件/目录均冲突，原生目标、trash 和 meta receipt 全保留。
   Desk move 同样去掉覆盖窗口。锁并不能假装约束 native writer。

5. **只读普通读取：实现明确新能力，非假称原合同 bug。**
   FileStore shared lock 只 O_RDONLY/LOCK_SH 打开预置锁，不创建、不要求写 mount。
   writer `initialize()` 显式预置；根不存在保持 FileNotFound/Context 空树，已初始化空树为空，
   已存在无锁根报 capability error，绝不无锁读。真实 UID chmod 与独立 bind-ro mount 中
   Notebook、ProjectContext 和 Workspace Desk 普通 read/list 成功，写入被 OS 拒绝；缺锁不创建。
   [DeskFactory](../../oc_app/modules/workspace/adapters/desk.py) 对已激活根用不初始化构造，
   不在读请求 chmod/mkdir；root identity/private owner 检查保留。普通 writer 首次需要 trash 时才创建。

6. **move 双名不是 bug，不改 link/unlink 合同。**
   原 `committed=True` 已避免假装未发生；补 `reconciliation` 的相对 source/target/原 inode，
   测试 fsync 失败后两名可读且可核对，重试拒绝目标存在。无自动清理/覆盖或新事务承诺。

7. **Ops 身份只记录未消费：确认并修复。**
   [编排器](../../ops/recovery/orchestrator.py) 现在验证 job/unit/handler/owner、recipe/entrypoint、
   sources 内容/owner version、config/key locator、publication manifest/ref；冻结 sources 后调用 owner。
   缺完整身份旧 receipt fail closed；兼容仅受控 CLI 对确定的新旧摘要审批，不执行 receipt command。
   合法配置迁移需人工审批，jobswap/来源集合变化/keyref/manifest 不可绕过。
   删除 live 源后仍能从相同 declarations 解密验证与恢复。

8. **密文级误报与打包竞态分开处理。**
   原 `remote-payload` 已明确不是 restore；原 owner restore 已与 trusted manifest 对比，不重复发明机制。
   真缺口是 verify 后可变 bundle 到 tar 无绑定。现在确切 tar 隔离解包真实 owner verify，输入 hash
   检查后加密，publication 绑定 plain/manifest；restore 与显式 decrypted-owner-verify 均核对。
   未要求加密 publisher 拥有私钥；当前真实 fixture 使用已有对称 GPG 合同。

## 验证记录

最终同一同步命令逐项运行，返回 `FINAL ALL FINISHED; FAILURES []`，退出0；
没有将长批次中间结果当最终结果，没有留下本轮后台测试。最后源码修改之后重新执行完整批次。

| 入口 | 最终实测 |
| --- | --- |
| [完整 files 批次](../../storage/storage-ops/verify_oc_files_batch.py) | **文件业务10/10；SQL/storage53/53；0失败**，1279.977秒 |
| 原52 SQL/storage＋[新增 File/Usage](../../storage/storage-ops/selftest_final_files_review.py) | 原测试无删减；新增专项8/8，定向19.734秒且完整批次再次通过 |
| 同批 relational / transactions | **26/26（97.710秒）＋19/19（66.958秒）** |
| [TeamUsage 批次](../../storage/storage-ops/verify_oc_team_usage_batch.py) | **17/17**，209.331秒；其中合同 **22/22（49.948秒）** |
| [P4 专项](../../storage/storage-ops/selftest_migrate_context_storage.py) | **20/20**，44.826秒；完整批次内亦通过 |
| [Ops 原自测](../../ops/tests/selftest_recovery.py) | **37/37**，74.339秒 |
| [Ops 新增反例](../../ops/tests/selftest_final_recovery_review.py) | **10/10**，50.416秒 |
| [host cron](../../ops/tests/selftest_host_cron.py) / [deploy plan](../../ops/tests/selftest_deploy_plan.py) / [startup catalog](../../ops/tests/selftest_startup_catalog.py) | 全部PASS；catalog 33项 |

新增 File/Usage 覆盖真实 UID chmod 和独立 bind-ro，Notebook/Project/Desk 普通读取、缺锁不创建、
缺根/初始化空树、文件/目录 native 独立进程竞态、两名对账、公开 tool discovery 不依赖切换且只授权一次、
未授权不访问 policy/workspace、真实 localhost HTTP 两实例独立 cursor 与环境漂移不改已装配实例、
缺 source fail closed、partial/full/可见reset/陈旧CAS。

Ops 反例以真实 GPG、本地 bare、真实 owner CLI 为基础：删 live 后恢复、sources 同路径改内容/版本、
job/unit/recipe/entry/keyref/config/remote/key locator 漂移、CLI 精确兼容挑战（再次漂移使审批无效）、
旧 running/failed 状态、manifest 与 publication 不一致，以及双处错 manifest 由真实解密 owner verifier 拒绝。
打包/加密边界只注入真实字节变更，不 mock 安全校验；verify 后 body 篡改不发布，tar 加密中变化不发布。
实际篡改密文并更新临时远端与 receipt 后，`remote-payload` 可通过而 GPG decrypt 失败，
`decrypted_verified/restored` 均 false，总状态非成功。原37项仍包括真实错误key和缺blob。

首次完整轮 SQL53已通过，但 Notebook domain 夹具缺预置锁、operational-host 夹具缺 Catalog activation。
分别在 [Notebook fixture](../../oc_app/tests/check_notebook_domain.py) 加 writer 初始化，
在 [host fixture](../../oc_app/tests/check_operational_hosts.py) 加独立临时 Catalog schema init＋
`activate_sql_storage`，fake OTEL 显式 source。未跳过实际 host startup，也未削弱门。
现有 P4“只读锁不支持”测试改为新合同的缺锁拒绝/预置锁共享读；旧 SQL/Account sidecar 实现未修改。
Prefect 仅报告隔离临时 HOME 目录 warning；不当作失败也不声称生产启动SLA。

收尾：24个Python文件 AST通过，三份本轮文档42个本地链接通过，WSL Git diff --check 与行尾空白检查通过；
20个 SQL migrations 不变，无本轮验证子进程遗留。

## 保留边界

本地 green 不等于生产验收。native 锁协调、部署镜像/UID/mount、真实 key 托管/离机网络远端、
恢复业务权限/跨介质对账、停写与预算仍需单独窗口。receipt 是私有可信文件而非抗同 UID 恶意篡改签名；
owner recipes 仍白名单，网络/LFS unsupported。保留 P5 SQL 的真实只读支持结果，不倒退称 sidecar 仍未修复。
