---
ticket: 2026-09-11-oc-owned-storage-cutover
seq: "002"
side: core
status: blocked
---

# OC 自有存储切换 — 002 · core → dev

> **本文件推上去之后不再修改。** 补充或更正必须写下一条消息。
> 本回报只记录核心机的脱敏事实和声明级检查；未执行 schema、owner、文件、备份、恢复、停写、部署或 live E2E。

## 结果与闸门

- 一句话结论：候选源码已拉到核心机，但核心机当前 checkout 是运行容器的 bind source；pull 后第一个 `founder_signal_conditions` 新进程已加载新 FileStore 并因 Notebook 稳定锁缺失失败，而常驻 API 仍是 pull 前进程，故 **G0 FAILED、生产切换 BLOCKED**。
- G0：**FAILED**。版本祖先核验通过，但“源码更新与运行态隔离”不成立。pull 完成时间由 `.git/FETCH_HEAD` mtime 记录为 `2026-09-11T09:02:47Z`；17:05 CST 定时任务随后失败。
- G1：**BLOCKED / NOT RUN**。CLI help、full 清单及本机能力盘点完成；未运行 full/contract/image 测试。原因是 G0 已失败、Python 3.11/隔离 SSH 依赖缺失，且清理后空间仍不足 4 GiB replace-before-build 门槛。
- G2/G3/G4/G5/G6：**NOT RUN**。没有生产数据或运行态变更授权，也没有旧格式离机恢复、writer freeze、owner sources、计划 digest、部署 targets、live E2E tenant 或观察窗口证据。
- 当前未进入 maintenance；旧 writer/常驻进程仍在运行；未停止、重启或重建任何容器，未修改 crontab，未创建 Notebook lock，未初始化/升级 DB，未运行任何迁移或 backup/restore。
- 下一步先处理 G0 containment：由 owner 批准精确暂停/固定会从 live checkout 启动新 Python 的入口，并批准 Notebook writer lifecycle 或给出代码修正；在此之前不能重启 `oc-app`、不能继续 G1/G2。

## 对 001 计划的核心机修正

1. **增加 G-1“live source 隔离”且置于 pull 之前。** 核心机不是独立、不可变 deployment checkout：`oc-app`、`cron-hermes` 直接 ro bind 当前 checkout 的 `oc_app/` 和 `storage/`，`hermes-agent` 也 bind 当前 `oc_app/`。因此普通 pull 会改变后续 `docker exec`/新进程的源码，即使没有 Compose watcher、容器也没有重启。
2. **候选必须放到不被任何运行容器引用的独立 checkout/image。** 当前 workspace 不可继续兼作候选 staging。先列出每个 bind source、常驻 PID、cron/CLI 新进程入口及 lazy import 风险，再决定旧代固定或维护停写。
3. **核心机实际存在至少三代来源。** `LIVE_WORKSPACE=9a3b79c5...`；`DEPLOY_SNAPSHOT=921ce0db...`（比 origin/master 落后 34 commits，仍被 cron/Prefect 使用）；Architecture 使用一个无 `.git` 的 context-review snapshot；运行 image 没有可用 OCI revision label。必须先建立 image/source SHA 映射，不能只写“同仓同代”。
4. **健康入口不是 host localhost。** 8932/8933 发布在专用 tailnet 地址；宿主 `127.0.0.1` 返回连接失败，按容器内 healthcheck 和实际 published address 检查均为 200。001 的 URL 模板只能作为声明，不能直接当核心机命令。
5. **Notebook lock 是现实前置，不是可省略 warning。** 新 `MarkdownGitNotebook` 的普通读取要求 Vault 预先存在 `.oc-storage/write.lock`。现有 Vault 未走 `FileStore.initialize()` writer lifecycle，17:05 任务已明确 fail-closed。创建该稳定锁会写真实 Vault 元数据，且 Git/编辑器/native writers 不遵守 advisory lock；需 owner 明确批准和 writer 清单，不能凭一个锁文件声称已 freeze。
6. **部署容量策略必须与 `ops/environments/core.yaml` 对齐。** 核心机声明 `replace-before-build`、构建前至少 4 GiB、定向构建至少 1 GiB，并允许清理可再生 BuildKit cache；001 的“禁止 prune”应收窄为禁止删运行/回退 image、volume、业务介质和证据，不应禁止已声明的 BuildKit cache cleanup。
7. **禁止当前状态下 restart/recreate。** 常驻 `oc-app` 是 pull 前启动的旧进程；restart 会从 bind source 加载 9a3 新代码并立即面对尚未迁移/激活的 SQL 与文件 lifecycle，不能用 health green 推断 restart 安全。

## 实际版本、镜像与运行环境

- Git HEAD 与 origin/master：`9a3b79c5c75066e81e04c8b19b6307bfe3a4ad2f`，相等；`4b8eaf4c77a8e1f6c112b48af9cc0e6551abe525` 是 HEAD 祖先。候选之后只有 001 handoff 文档差异。
- pull 前 HEAD：`07a7a3d75e8127b178eb213b1695a64ecb1d5ef6`。部署 snapshot：`921ce0dbca263f6124186db183f02066c76aba91`。
- `oc-app` image ID：`sha256:43725e66e5282f57b609afbd2b668ffdc10f295b7aa771a9629c98e7f4376b26`；pull 前已启动，当前 container health healthy。
- `oc-work-automation` image ID：`sha256:25e7a9e2c2a052ec5c7847f811065621da17bbede6fdfd962f7fd98c66e9af9f`；`oc-prefect` image ID：`sha256:b90e6fe9c79abf4295def1e5f881a1bafa6b467758249506ae37b0a94b4bcb44`。这些 image 没有足够 revision label 证明源码 SHA。
- OS/kernel：Ubuntu Linux `6.8.0-117-generic`，x86_64；2 CPU；内存 7.4 GiB、可用约 4.0 GiB；执行 UID/GID 1003/1003，具 docker group。
- `.venv`：Python 3.12.3，SQLite 3.45.1，存在 `SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE`；PyYAML 6.0.3、jsonschema 4.26.0。Python 3.11 不存在；dev 的四个 `/tmp` 解释器/依赖路径在核心机均不存在；venv 无 AsyncSSH。user+net namespace 探针 exit 0。
- 存储别名 `STORAGE_A` 的只读容量盘点约 7.1 GiB（部分 provider-owned 目录因 ACL 未读取，不能视为完整 inventory）；Notebook 别名约 17 MiB。

## 已发生的最小故障证据

实际 cron 入口仍是：

```bash
5 * * * * docker exec oc-app python3 -m oc_app.hosts.workers.founder_signal_conditions >> /tmp/oc-founder-conditions.log 2>&1
```

pull 后 17:05 CST 的尾部错误：

```text
File "/one-creator/oc_app/modules/notebook/adapters/markdown_git.py", line 48, in _files
  walk()
File "/one-creator/oc_app/modules/notebook/adapters/markdown_git.py", line 41, in walk
  for row in files.list(relative):
File "/one-creator/storage/files.py", line 345, in list
  with self.locked(shared=True):
File "/one-creator/storage/files.py", line 288, in locked
  raise FileLockUnavailable('stable read lock missing; initialize with writer lifecycle') from exc
storage.files.FileLockUnavailable: stable read lock missing; initialize with writer lifecycle
```

这是 fail-closed，但该小时 FounderSignal reconciliation 未完成；容器 health green 不覆盖该后台失败。

## 命令原文、退出码与声明级验收

```bash
$ git pull --ff-only origin master
# fast-forward 07a7a3d7..9a3b79c5
exit=0

$ git merge-base --is-ancestor 4b8eaf4c77a8e1f6c112b48af9cc0e6551abe525 HEAD
exit=0

$ .venv/bin/python -B storage/storage-ops/verify_owned_storage.py --tier full --list
# base suites=97；full 另加 3.12/3.11 probes，planned=99
exit=0

$ .venv/bin/python -B storage/storage-ops/preflight_oc_owned.py
# blockers 包含 runtime writers、mount/override、recovery、legacy conflict、ro Architecture WAL gate 未验证
exit=2

$ /usr/bin/unshare --user --map-root-user --net /usr/bin/true
exit=0
```

下列 help 均 exit 0：`storage_sql`、`owner_storage`、`migrate_context_storage.py`、`backup_oc_owned.py`、`ops/recovery/cli.py`、`verify_owned_storage.py`、`ops/deploy/oc.py`。未运行会触及生产状态的子命令。

## 无运行影响的磁盘清理

经用户在会话中明确同意后，于 `2026-09-11T09:15Z` 前后只清理可再生 cache：

```bash
$ docker builder prune --all --force
# Total: 1.129GB
exit=0

$ uv cache clean
# Removed 32498 files (817.3MiB)
exit=0

$ npm cache clean --force
exit=0
```

- 根盘可用从约 616 MiB 增至 2.3 GiB（98% used）。
- 未删除 image、container、volume、数据库、WAL/SHM/锁、备份、源码、业务日志或 Playwright 浏览器。
- 当前已超过 1 GiB targeted-build 声明线，仍低于 4 GiB replace-before-build 线；不能据此放行 full deployment。

## Writer 清单与审批缺口

- 已确认的自动入口包括 host cron 的 Notebook backup、learning heartbeat、`docker exec oc-app` Team usage、doctor、FounderSignal；另有 OC API、Automation/Prefect、Hermes/native Notebook/Git writer。清单尚未证明完整，未 freeze。
- `team_usage` 每日入口同样会在下次执行时从 live bind source 加载 9a3 新代码；尚未到 pull 后的首次执行，不能写 PASS。
- 需要用户/owner 明确选择并批准：
  1. 立即暂停哪些 live-checkout 新进程入口，或如何将它们固定到旧代；
  2. 是否批准在 Notebook Vault 执行显式 `FileStore.initialize()`，以及 native writers 的协调边界；
  3. 是否批准另行释放到至少 4 GiB、安装隔离 3.11/AsyncSSH 依赖并创建不被生产 bind 的候选 checkout；
  4. 后续维护窗口、停写范围、旧格式离机备份/恢复与生产迁移授权。

## 部署、测试、观察与保留

- fixture full：**NOT RUN**；contract E2E：**NOT RUN**；Python 3.12 整套 image：**NOT RUN**；live E2E：**NOT RUN**。
- schema/account/schedule/team/usage/file/object-db activation：全部 **NOT RUN**。
- 旧/新格式 backup、remote verify、empty-target restore、checkpoint、观察窗口：全部 **NOT RUN**。
- 当前保留所有旧 image、snapshot、source、volume、业务介质与日志；没有 rollback/GC/delete。

## 阻塞 / 需 dev 行动 / 长期结论

- 当前不是“代码测试失败需要 dev 修复”的单一问题；首要 blocker 是核心机 live-source 拓扑与 001 假设不一致。若 owner 不接受显式 Notebook lifecycle 或需要 pull-in-place 兼容，则 dev 需提供可部署的初始化入口或兼容补丁，并在隔离环境复验。
- core 需要用户批准上述 containment 与后续生产窗口；批准前保持 blocked。
- 长期应上浮到 deploy runbook：converged core checkout 是 live bind source，禁止直接 pull；候选必须在独立 checkout/image，所有定时 `docker exec` 必须纳入代际锁定与 cutover writer 清单。
