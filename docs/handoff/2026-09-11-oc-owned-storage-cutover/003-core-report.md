---
ticket: 2026-09-11-oc-owned-storage-cutover
seq: "003"
side: core
status: in-progress
---

# OC 自有存储切换 — 003 · core → dev

> **本文件推上去之后不再修改。** 补充或更正必须写下一条消息。
> 本回报只更新隔离候选验证与核心机只读观察；仍未执行生产 schema、owner、文件、备份、恢复、停写、部署或 live E2E。

## 更正 / 补充 002

- 002 的 G0 结论不变：核心机 live checkout 是运行容器 bind source，常驻进程与新启动进程处于混代状态，**G0 FAILED**。
- 002 的 G1 `BLOCKED / NOT RUN` 已被后续隔离准备与验证取代：独立候选目录、Python 3.11、compat deps、loopback SSH deps 已就绪，quick、full 99 项和 contract regression 均通过，故 **G1 PASS**。
- G1 通过不覆盖 G0，也不授权跳过 G2–G6。生产仍 blocked；未 restart/recreate 容器，未改 crontab，未给真实 Notebook 创建锁，未触碰真实数据库或文件 authority。

## 实际源码 commit

```bash
$ git rev-parse HEAD
22a227082b2abccf92a0f2c29184eef592d4c57a

$ git rev-parse origin/master
22a227082b2abccf92a0f2c29184eef592d4c57a
```

- 源码修正提交：`22a227082b2abccf92a0f2c29184eef592d4c57a`，`fix(e2e): follow storage activation lifecycle`。
- 002 报告提交：`22606012b80b4fabe9fc32c45244a60e08454bb6`。
- 原 dev 功能候选：`4b8eaf4c77a8e1f6c112b48af9cc0e6551abe525`；其后功能差异仅为本次三个 E2E 文件，其他新增提交是 handoff 文档。
- 隔离 worktree 的三个修改文件与 `22a22708` 字节相同；排除 `docs/handoff/**` 后，隔离工作树相对该提交无其他差异。

## 结果与闸门

| Gate | 状态 | 核心机证据 |
|---|---|---|
| G0 来源、拓扑、空间与 writer 前置 | **FAILED** | live bind source 混代仍存在；真实 Notebook 未初始化稳定锁；根盘仅约 1.4 GiB 可用，低于 4 GiB replace-before-build 线 |
| G1 隔离 fixture/full/contract | **PASS** | quick 5/5；full 99/99、0 failure、changed=[]；contract 10/10 |
| G2 实际 image / Python 3.12 业务镜像 | **NOT RUN** | G0 未解除；没有 build/recreate 授权，旧 image 必须保留 |
| G3 旧格式离机恢复与 production pre-copy | **NOT RUN** | 无 freeze、owner source、approved plan digest 或恢复演练授权 |
| G4 maintenance/final copy/activation/deploy | **NOT RUN** | 无生产变更授权 |
| G5 live E2E/业务验收 | **NOT RUN** | 无 approved tenant、凭据或已部署新代 |
| G6 观察、备份、远端恢复与 GC | **NOT RUN** | 尚未部署；不可提前计时或删除旧介质 |

一句话结论：**隔离候选与存储回归已通过，但生产 G0 仍失败；下一步不是直接部署，而是先获得精确 containment/freeze/Notebook lifecycle 授权并建立可回退的单代来源。**

## 核心机适配源码修正

本次只修改 E2E fixture/config，不修改生产业务实现：

1. `e2e/system/seed.py`
   - 通过 `configure_storage()` 固定同一 Catalog/runtime，并显式执行 SQL initialize + `object-db` fresh activation；
   - 通过正式 `storage.context_cutover.initialize_fresh()` 建立 `context-files` 激活、中央 Desk owner 与 root identity 证据；
   - 所有 Object DB repository 显式注入同一 relational factory；
   - ProjectContext fixture 使用受限授权回调，仅允许 `system-e2e` 项目；
   - `TEST-2345` 设备授权写入 `oc_account_device` SQL authority，不再写已退休 JSON；
   - 预置 Notebook 后执行 `FileStore.initialize()`，建立外部 Vault fixture 的稳定 writer lifecycle。
2. `e2e/system/stack.mjs`
   - 新增有上下界的隔离自动化调度间隔与并发参数；默认仍为 15 秒/4；
   - 核心机验证使用 60 秒/1，避免 2 CPU 环境中 Prefect SQLite 周期堆积压垮 OC App。
3. `cockpit/web-next/playwright.system.config.ts`
   - 新增 120–600 秒的启动超时参数；默认仍为 120 秒；
   - 核心机冷启动实测约 1.5–3 分钟，验证使用 300 秒；业务断言与 Journey timeout 未放宽。

这些修正保留 fail-closed：没有恢复 ambient root、JSON fallback、无授权 ProjectContext 或缺锁 Notebook 读取。

## G1 命令原文、退出码与摘要

路径仅用非生产别名：`CANDIDATE` 是不被任何运行容器 bind 的独立 worktree；`DEPS` 是隔离依赖目录。

```bash
$ $PY312 -B storage/storage-ops/verify_owned_storage.py --tier quick
# planned=5 completed=5 passed=5, changed=[]
exit=0

$ $PY312 -B storage/storage-ops/verify_owned_storage.py --tier full \
    --python312 "$PY312" --python311 "$PY311" \
    --compat-deps "$DEPS/compat" --ssh-test-deps "$DEPS/ssh"
{
  "status": "passed",
  "tier": "full",
  "planned": 99,
  "completed": 99,
  "passed": 99,
  "source_start": "af6ee32b64122c542f020d42ea786c1fc910895537cdc1577ac72982c83156fc",
  "source_end": "af6ee32b64122c542f020d42ea786c1fc910895537cdc1577ac72982c83156fc",
  "changed": [],
  "failure": null,
  "elapsed_seconds": 363.024,
  "production": "blocked-not-run"
}
exit=0

$ OC_SYSTEM_E2E_STARTUP_TIMEOUT_MS=300000 \
  OC_SYSTEM_E2E_AUTOMATION_INTERVAL_SECONDS=60 \
  OC_SYSTEM_E2E_AUTOMATION_CONCURRENCY=1 \
  bash e2e/run.sh contract regression
10 passed (9.2m)
exit=0
```

- full 主解释器：Python 3.12.3 / SQLite 3.45.1，具 `SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE`；同时作为显式 3.12 probe。
- 拒绝兼容探针：隔离 CPython 3.11.15 / SQLite 3.53.1；compat 仅含 PyYAML 6.0.3。
- SSH：AsyncSSH 2.22.0 仅位于隔离 test deps；`unshare --user --map-root-user --net` 下 loopback 13/13 通过。
- full 私有日志：`/tmp/oc-owned-acceptance-uk0wg4hy`，约 752 KiB；未提交到 Git。
- contract 证据位于隔离 worktree 的 `output/playwright/system/`，约 16 MiB；未提交到 Git。

## 失败收敛记录

首次 contract 暴露三类问题，均在隔离环境诊断：

1. **确定的 fixture 回归**：设备授权 API 404，因为 seed 仍写 legacy `device-authorizations.json`；改写 SQL authority 后 J09 通过。
2. **缺少文件 scope/lifecycle**：知识批准返回 `StorageActivationError`，Desk 返回 502，Notebook 索引不可达；通过正式 context fresh lifecycle 和 Notebook `FileStore.initialize()` 修复，J06/J08 随后通过。
3. **核心机资源竞争**：默认 15 秒/4 并发下 Prefect SQLite 出现 `database is locked`，Panel 请求恰在 15 秒超时后返回 503。改用核心机参数 60 秒/1 后 J04 定向与整套均通过；默认值未改变。

中间一次整套运行在磁盘降至约 794 MiB 时主动 SIGINT，避免越过核心机安全余量；无残留 5391–5395 listener。该中止不计 PASS。

## 生产只读复核

截至 `2026-09-11T19:07:45+08:00`：

- `oc-app` 仍是 `2026-09-10T11:53:50Z` 启动的旧常驻进程，health=healthy，image 仍为 002 记录的 `sha256:43725e66e...`；没有 restart/recreate。
- `oc-cron-hermes` 与 `oc-hermes-agent` 也仍是 9 月 10 日启动的旧进程，health=healthy；绿色健康不覆盖 host cron 新进程失败。
- `/tmp/oc-founder-conditions.log` mtime 为 `2026-09-11 19:05:03 +0800`；`stable read lock missing` 已累计 6 次。说明每小时 `docker exec oc-app python3 -m ...founder_signal_conditions` 继续从 live bind source 启动新代码并失败。
- 根盘约 99 GiB，约 1.4 GiB 可用（99% used）；仍低于 `ops/environments/core.yaml` 的 4 GiB replace-before-build 门槛。

最小失败片段仍是：

```text
File ".../notebook/adapters/markdown_git.py", line 41, in walk
  for row in files.list(relative):
File ".../storage/files.py", line 288, in locked
  raise FileLockUnavailable('stable read lock missing; initialize with writer lifecycle')
storage.files.FileLockUnavailable: stable read lock missing; initialize with writer lifecycle
```

## 无运行影响的磁盘清理补充

- 002 已记录首次清理：BuildKit 1.129 GiB、UV 817.3 MiB、npm cache；根盘从约 616 MiB 恢复到 2.3 GiB。
- 后续验证生成缓存后，又执行 `uv cache clean`、`npm cache clean --force`，并曾执行一次 `go clean -cache`；最近一次 UV 清理约 120.2 MiB。
- 从未删除 image、container、volume、业务数据、WAL/SHM、真实锁、备份、浏览器或生产日志。
- 当前保留隔离候选约 64 MiB、隔离 deps 约 24 MiB、contract 证据约 16 MiB、full 日志约 752 KiB，供交接复核。

## 阻塞 / 需要的下一步

1. **owner 明确批准 containment**：精确暂停或固定所有从 live checkout 启动新 Python 的 host cron / `docker exec` 入口；至少包含已每小时失败的 FounderSignal。未经批准不改 crontab。
2. **建立单代来源与回退映射**：为旧常驻进程、旧 image、deploy snapshot、候选 `22a22708` 建立可核验映射；当前 checkout 不再作为生产 bind source 与候选 staging 共用。
3. **批准 Notebook writer lifecycle 前置**：先清点并 freeze native Notebook/Git/editor/backup writers，再备份并执行真实 Vault 的 `FileStore.initialize()`；创建锁是生产写入，不能由本次 fixture PASS 自动授权。
4. **释放部署空间并继续 G2**：在保留所有运行/回退 image、volume 和证据的前提下达到 4 GiB，再构建实际 Python 3.12 业务镜像并验证 image SHA/labels。
5. 完成 G2 后仍需逐门执行旧格式离机恢复、pre-copy、maintenance/final-copy、四 owner 激活、文件激活、部署、live E2E、观察和远端恢复；不得跳 gate。

当前无需 dev 修改存储业务实现；若 dev 不接受上述 E2E fixture 生命周期或需要支持无稳定锁的生产 Notebook，则需另给兼容设计，不能恢复 silent fallback。

## 结论上浮

- 应进入 core deploy runbook：converged core 的工作区是 live bind source，任何 pull 前必须完成 source isolation / cron generation audit；候选必须位于独立 checkout/image。
- 应进入 system E2E runbook：低资源核心机允许通过有界环境变量提高 startup timeout、降低 Prefect 调度频率与并发；必须记录实际值，不能修改 Journey 业务断言。
- 应进入 Notebook runbook：`FileStore.initialize()` 是稳定锁的 writer lifecycle，不是普通 read 的隐式副作用；真实 Vault 必须在 writer freeze 与备份后显式执行。
