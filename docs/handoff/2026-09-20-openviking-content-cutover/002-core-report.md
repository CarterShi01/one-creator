---
ticket: 2026-09-20-openviking-content-cutover
seq: "002"
side: core
status: in-progress
---

# OpenViking 正文与统一灾备生产切换 — 002 · core → dev

> **本文件推送后不可修改；补充或更正请新增下一序号消息。** 本报告只含脱敏结果。
> 核心机已完成源码收口、缺陷修复和隔离验收；生产迁移仍受配置、恢复演练和维护窗口门禁阻断。

## 结论

- 本会话所在机器一直是核心机，不存在从另一台机器切换回核心机的步骤。
- 最新 `origin/master` 已拉取，核心机发现的验证缺陷已在
  `aac6aae16eeb090c0f28b966cfd927a8d3bf7a93` 修复并快进推送到 `master`。
- G0 源码同步与 G1 隔离验证完成；全量 Storage、前后端发布门、OpenViking 固定镜像 live 验收、
  Agent interface gate 和 **全部 E2E 11/11** 均通过。
- G2–G6 未执行。核心机没有真实 OpenViking/Notebook 部署配置，也没有获准的维护窗口、writer freeze、
  旧 owner job 离机备份恢复证据、生产模型/ACL/费用批准。未迁移、删除或改写生产正文，未停止 writer，
  未重建生产容器。

## 实际源码提交

```text
86d3b2e238d3ff782f50d7cab8e6fa393424ec9f  001 dev brief / 本轮起点
aac6aae16eeb090c0f28b966cfd927a8d3bf7a93  fix(release): close core verification regressions
```

推送后 `HEAD == origin/master == aac6aae1...`；分支为 `master`，工作区无 tracked dirty path。
本机原有未跟踪 `.ua/` 保留在原处且未提交。失效 worktree 登记已清理；其余有效并行 worktree 未改动。

## 核心机修复

1. 修正 Web M9 a11y 就绪条件，等待真实可见任务标题，不再等待仅供语义读取的隐藏文本。
2. 把 OpenViking 纳入 storage vertical owner/schema，并将新增 `desk/search`、`memory/search` 对齐到
   routing、capability manifest、role map 和 release 包。
3. 隔离 Contexture/HTTP/Distribution 测试的 storage、Notebook、OpenViking fixture，消除对核心机 ambient
   `OC_STORAGE_ROOT` 和生产配置的依赖；CI 同步使用隔离根。
4. 修复 Infra/Runtime workflow 的模块调用与已退役校验器引用。
5. 收紧 path-boundary 分类器：识别部署/Compose/测试 wiring，忽略 argparse help 文本，并补充自测；
   最终为 `0 denied · 7 explicit exceptions · 171 structural allowances`。
6. 修复严格文档门：消除 ADR 编号冲突、归档完成计划、修正文档代码锚点、current-state 描述和索引。
7. OpenViking recovery live 验收原先用 restore 作为 readback，导致测试自己改变 trash 状态并产生
   `write/request/unknown` pending。验收现改为只读核对 receipt、payload 和空目录；写入行为仍由 operations
   live suite 覆盖，fail-closed 语义未放宽，并增加脱敏 pending 诊断。

## 全量验证结果

| 验收 | 核心机结果 |
| --- | --- |
| Storage full acceptance | **108/108 PASS**，414.709s，0 skip，源码首尾一致 |
| Panel | **27/27 PASS** |
| Web release gate | lint、Node 8、core UI 14、build/18 handbook、Storybook、UI contract 73、a11y 56、bundle、quality、audit、SBOM、rollback 全绿 |
| Content search Playwright | **3/3 PASS** |
| OpenViking 固定镜像 live | **5/5 PASS**，189.745s；默认 recovery 294 checks，换目标 329 checks，模型错误 0、付费 token 0 |
| Storage/path/docs/infra/runtime/source gates | 全绿；strict docs **117 ADRs**；5 个 source checkout/lock 一致 |
| Agent interface offline gate | **PASS**；receipt `.oc/verification/20260920T052500Z-offline/receipt.json` |
| 全部 E2E | **11/11 PASS**；最终 run `e2e-20260920052501-e0d579f6`，约 5.3m |

全部 E2E 在本轮累计完整重跑四次，成功 run 包括：

```text
e2e-20260920035228-444dd947
e2e-20260920044513-08d0174d
e2e-20260920052501-e0d579f6  # 所有源码修复后的最终结果
```

最终 offline gate 还覆盖 domain `19×4`、293 tools、150 REST、20 facts、18 edges、26 vertical
components、17 descriptors、19 module checks、Contexture 68 roles/58 skills/293 tools，以及 HTTP/auth/runtime/
work/team/schedule/assistant/distribution/client/project binding/generator/source-manager/hygiene。

主要命令与退出码：

```bash
$ .venv/bin/python -B storage/storage-ops/verify_owned_storage.py --tier full \
    --python312 /usr/bin/python3.12 \
    --python311 /home/claude-user/.local/bin/python3.11 \
    --compat-deps /tmp/oc-core-test-deps.cb0liJ/compat \
    --ssh-test-deps /tmp/oc-core-test-deps.cb0liJ/ssh
# planned=108 completed=108 passed=108 changed=[]
exit=0

$ npm --prefix cockpit/panel test
# 27 passed
exit=0

$ npm --prefix cockpit/web-next run verify:release
# all release stages passed
exit=0

$ OC_OPENVIKING_LIVE=1 .venv/bin/python -B -m unittest \
    storage.providers.openviking.test_operations_live \
    storage.providers.openviking.test_recovery_live \
    oc_app.tests.check_openviking_live \
    oc_app.tests.check_openviking_live_http
# Ran 5 tests in 189.745s — OK
exit=0

$ bash e2e/run.sh check --all
# 11 passed — e2e-20260920052501-e0d579f6
exit=0

$ .venv/bin/python -B tools/verification/agent_interface_gate.py offline
# all stages passed
exit=0
```

## 固定镜像与环境事实

```text
OpenViking image ID/digest:
sha256:b9827753d035f4157b5b318865907fd18f738924ad6398c86feb1182f209825b

Python       3.12.3
compat       3.11.15
Node         20.20.2
CPU          2
memory       7.45 GiB total
root disk    8.54 GiB free after reproducible Docker build-cache cleanup
```

仅清理了未使用、可再生的 Docker build cache；没有删除运行容器、volume、回退镜像、生产介质或交接证据。
固定 digest 镜像已拉取并由 live fixture 使用，fixture 容器与临时目录在验收后清理。该结果不是生产模型质量、
生产 ACL 或实际费用批准。

## 部署 readiness / preflight

在已推送、干净的 `master` 上执行：

```bash
$ .venv/bin/python ops/deploy/oc.py readiness --environment core
# git.branch=true, git.remote_head=true, git.clean=true
# capacity.disk=true, capacity.memory=true, capacity.cpu=true
# environment_policy.ok=false
exit=1

$ .venv/bin/python ops/deploy/oc.py preflight --environment core --require-sources
ERROR: missing required environment values: OC_DESK_OWNER, OC_NOTEBOOK_DIR,
OC_OPENVIKING_API_KEY, OC_OPENVIKING_CONFIG_FILE, OC_OPENVIKING_GID,
OC_OPENVIKING_ROOT_URI, OC_OPENVIKING_UID, OC_OPENVIKING_URL
exit=1
```

缺失路径/文件为：

```text
${OC_STORAGE_ROOT}/providers/openviking/home
${OC_OPENVIKING_CONFIG_FILE}
```

不得用 fixture key、loopback endpoint 或猜测的 UID/GID 补这些值。`OC_NOTEBOOK_DIR` 当前解析成相对 `.`，
也不满足受管绝对路径要求。

## Gate 状态与继续条件

| Gate | 状态 | 说明 |
| --- | --- | --- |
| G0 | **PASS** | `master` 与远端一致，源码/source locks/checkout 已规范化，容量硬门通过 |
| G1 | **PASS** | full、全 E2E、前端 release、固定镜像 live 与 offline agent gate 全绿 |
| G2 | **BLOCKED / NOT RUN** | 未获维护窗口与全 writer freeze；旧 owner jobs 未完成真实离机 backup + 空目标 restore |
| G3 | **BLOCKED / NOT RUN** | 缺 8 个 production env 值、provider home/config、模型/ACL/费用批准 |
| G4 | **NOT RUN** | 未做七来源生产 plan/copy/fresh、逐字节验证或 binding 激活 |
| G5 | **NOT RUN** | 未做新格式生产备份、隔离恢复或生产业务探针 |
| G6 | **NOT RUN** | 未部署同代 OC App/Cockpit，未开放任何 writer |

继续执行前需要 owner 提供并批准：

1. 源码外、0600 的绝对 `DEPLOY_ENV`，包含上述 8 个值；以及实际 provider home/config 的所有权和权限。
2. 合并保留现有 jobs 的绝对 `RECOVERY_CONFIG`、每个旧 owner job、远端备份目标、空隔离恢复目标与凭据。
3. 明确的维护窗口、入站流量与全部 writer 清单、停写/排空批准和回滚窗口。
4. OpenViking embedding 模型、dimension、endpoint、restricted key、ACL、费用、UID/GID、root URI 和网络可达性批准。

这些条件齐备后，从 001 的 G2 逐门继续；不得直接运行无 `--only` 的全栈 apply，也不得跳过旧材料的真实
离机恢复证明。当前没有可安全执行的生产写操作。

## 长期结论

- recovery 验收的 readback 必须严格只读，不能用 restore/mutation 证明读取成功；该约束已固化为测试。
- 核心机部署 readiness 应先验证 Git/容量，再明确列出 production secret/path 缺口；测试 fixture 不得补写生产配置。
