---
ticket: 2026-08-14-context-refactor-closeout
seq: 005
side: core
status: done
---

# Context 重构 P14–P15 release closeout — 005 · core

> 本文件推送后不再修改。P13、P14、P15 均已完成；这是本单最终报告。

## 结论

P13 的 fresh cut、P14 的旧 Context 一级公民退役、P15 的 empty-root recovery、Canon 与生产发布门均已
完成。运行代码、配置、生成物和 CI 不再含旧 Context Tool/Resource/manager/carrier 兼容路径；Context
只保留为领域内值对象、ContextPack/SessionEnvelope 编译协议和各 owner Resource 的上下文投影。

生产环境已从最新 `origin/master` 重建并复核。中央 Object DB、durable Git、Desk、Notebook、Provider
Home 均可从已验证备份恢复；Owner Resource、ContextPack、Runner/Gateway、Panel 和严格 Storage Doctor
全绿。没有生产数据、恢复产物、凭据或 `.env` 进入业务仓 Git。

## 实现提交

```text
c67036cc fix(storage): complete P13 central runtime cutover
852d882a refactor(context): complete owner resource cutover
6e287eba feat(recovery): close context refactor acceptance
83bd8ac7 fix(memory): align resource visibility with principal
422d1c27 fix(release): retire stale context and workflow mounts
```

`852d882a` 删除顶层 `context/`、`context_read`、`context://index`、carrier catalog 与手写聚合面，把正文读取
和 ref 解析归还 Project/Goal/WorkItem/Memory/Desk/Notebook/Repo 等 owner Resource，并重建 Capability、
Semantic、Panel/Web 生成物。Memory 与 Desk 能力没有净减少。

`6e287eba` 新增可重复的 empty-root recovery acceptance，修正 fresh-cut 的 Git 恢复边界，更新 12 份
current design Canon 与 design/ADR index。`83bd8ac7` 是生产 owner-read 发现的回归修复：Memory Resource
可见性只看 principal，不再复活已退役的 `role=cockpit` 能力门。`422d1c27` 清除 Compose 中残留的
Context/Workflow mount，更新已退役 workflow 的 R10/extended 判据，并把 reflux 脚本安装落点接到
`tools/script/oc-reflux-reflect.py`。

## P13 不可逆清理承接

P13 详细执行证据见 `004-core-report.md`。本次最终门再次绑定并承认以下不可变摘要：

```text
manifest              00275c12fbd473971767bf607dee2384e3d8ba0c50fe10283206143464fad659
human confirmation     7513efa60b6b73c7e73c97239a0b8ce62a49c25c9492eebc40abed72b8496fb0
execution              20f6ecfc56b646702a17ab8e27af61113b652acda3f353ac3da692ab9aad21ff
backup                 26173a02987d25ec2bd5ac60a608836b8cd55feca52d70e6dfe16da0c260892c
restore                64385e605befac2766f2b812371c4d6d08bd284498bd5ae722687de47cb88dae
dry-run                b28817066127133d3bb02a2d5f6055d1c6b9a98fbfd199b138e4abb299856306
writer freeze          6f430b0d64732c18e90538a596d51ea19b26a9cce8fb777e9119d3d00db66666
deleted paths          376 / 376 absent
legacy live authority  0
```

中央 `state/oc.db` 从未进入删除目标；三个旧 principal DB 仅以 `recovery.legacy-runtime-db` 保存恢复证据，
普通运行读取无法解析它们。

## P15 empty-root recovery receipt

机器收据位于离机 snapshot/recovery 区的
`context-refactor-p15/6e287eba/recovery-acceptance-receipt.json`：

```text
receipt SHA-256        d27c7c12f46e9f4d546d261342ae768a87915c363a05436d1aab5a93d47b2522
status / test commit   green / 6e287ebab8f88082d2c585c9deeb8c5f9def0331
application restore    master@6e287eba / remote verified / empty checkout clean
durable restore        storage-v2-core@1a14d4fe / remote verified / empty checkout clean
central Object DB      integrity=ok / user_version=2 / 16 tables
Project documents      496 files
durable authorities    12 files（Work Unit/Backlog/Project Memory）
Desk / Provider        2 files / 604 files，snapshot verify green
Notebook               restore + verify green
explicit refs          12 discovered / 12 resolved / 0 unresolved
recovery-only stores   4 / 4 rejected by normal-read path
```

恢复根不保留远端凭据。故意不可用的 Notebook Source 返回显式 `NotebookUnavailable`，Source 没有被静默
移除。相同 subject/environment 的 empty-root ContextPack 两次摘要均为：

```text
78b53f52c3c8eee925d85d40164bc041c091dc864669d4d952d4b52daefff7a0
```

## 验证矩阵

以下均为实际退出码 0：

```text
Design index / ADR index / ADR validator                         PASS
12 份 Canon frontmatter、current 状态与代码锚点                 PASS
Domain manifest / Capability Catalog --check                    PASS
Comment hygiene / Architecture model                            PASS
Storage 全量 selftests、path boundary、strict Doctor            PASS
Brain MCP 全量 selftests（含 owner Resources/ContextPack）       PASS
Runner 单元/集成测试                                             PASS
Panel / Web / Gateway build 与 selftests                         PASS
Partner / Member surface tests                                  PASS
Playwright                                                       105 / 105
Panel eval                                                       226 / 226
E2E catalog audit                                                115 / 115
生产 Panel 当前快照 projection smoke                            211 / 211
生产 Runner Zone0（R0/1/2/3/4/6/7/8/10/11）                    10 / 10
```

生产 strict Doctor 使用真实激活 Storage v2 根和精确 snapshot channel 根：`ok=true / errors=[] /
warnings=[]`；中央库 `integrity=ok / user_version=2`，durable Git HEAD 与远端跟踪一致，Desk/Provider
最新快照 checksum green。

## 生产 Resource 与 ContextPack smoke

通过 :8932 的真实 Streamable-HTTP MCP 握手读取，不走进程内 fixture：

```text
resources/list         5 stable resources
resources/templates    22 owner templates
tools/list             125 tools；context_read absent
project://index        4239 bytes / sha256:1cec07a1fa39b1270b08ba0619313da887c1866761e52f288588be6febab66f0
project://one-creator  697 bytes / sha256:4b3e5285a85cb62e15103339183cfd65d483928ef93da111c0281877984329f3
memory://project/one-creator
                       783 bytes / sha256:575ade84319805c280d9c0812d4ebea2ef4e0b49644039987b85e696a2c9af1c
workitem://one-creator/wi_15637adb27435f809ee2c9f2e876db19/context
                       2926 bytes / sha256:7f846724718e853ce5466041c6e28fe6f47be1834b0014f61cb24d1382119fae
project://one-creator/context
                       两读均 3265 bytes / sha256:4db7e7619a637dd01f77bfa6a3e21edc59299726f87ba641cdf76fc31ea4c6b8
context://index        rejected
```

线上 ContextPack 与恢复收据 hash 不同是预期：恢复收据冻结在测试 commit 与备份时点，生产 authority 已
继续产生测试 WorkItem；同一线上 authority 的连续两读逐字节一致。

## 生产 Runner 真执行

第一次 R9 正确地暴露了一个部署问题：两台 systemd Runner 仍指向旧、dirty 的主工作区，
`allow_dirty_source=false` 在领取前 fail closed。没有清理或覆盖用户工作区；改为建立只读用途的专用干净
源工作树 `one-creator-runner-source@422d1c27`，更新两台 Runner 配置并重启。重跑结果：

```text
WorkItem              workitem://one-creator/wi_15637adb27435f809ee2c9f2e876db19
Runner / Driver       core-codex-login-01 / codex-exec
execution             exec_0d8dac1d131280783fa524de
claim / attempt       7255187818214987525 / 1
terminal              done / execution checkpoint=terminal
workspace evidence    唯一 canary marker present
duration              42.788 seconds
script result          R9_STAGED / R9_CLAIMED / R9_TERMINAL 全部 pass
```

脚本没有手动 claim；生产 Runner 自主发现并执行。Canary 只改隔离 worktree 的
`e2e/runner/CANARY.md`，没有 commit、push 或修改源工作树。该测试 WorkItem 保留 active 作为终态执行
证据；P13 已另有 accepted 全链 WorkItem 收据。

## 部署终态

- :8932 / :8933 `/cockpit/health` 均 HTTP 200；Hermes Agent、Hermes Cockpit/Gateway、Runner→Gateway
  均 HTTP 200；WebUI 与 Cockpit 容器 health=healthy。
- `core-codex-login-01`、`core-claude-login-01`、`hermes-core-01` 三节点均 online/health=ok。
- Brain、Bot、Hermes Agent、WebUI、Hermes Runner 五个容器中的 `/one-creator/context` 与
  `/one-creator/workflows` mount 数均为 0。
- Provider 活跃 profile/config 中无 `context-manager`、`workflow-builder`；活跃 MCP 中无
  `oc-workflows`。已删除的 profile 可由 P15 Provider snapshot 恢复。
- `github-trending-weekly`、`oc-self-evolution-weekly`、`team-builder-checkup-weekly`、
  `notebook-gardener-weekly`、`notebook-synthesizer-weekly` 五个旧 workflow cron 均 paused；
  `oc-reflux-reflect` active，挂载脚本存在且最近运行 green。

## P14 零扫描

对运行代码、配置、生成物与 CI 搜索，排除历史 ADR/brief/test fixture 后：

```text
ContextManager          0
context_read            0
context://index         0
context.root_ref        0
carrier-catalog         0
board_ref_for_context   0
```

Compose/部署配置中的 `/one-creator/context`、`/one-creator/workflows`、`./context:`、`./workflows:`
也均为 0。顶层 Context worktree cache 只含旧 `.pyc`/空目录，已清除；不存在业务文件删除。

## 最终状态

P13–P15 的代码提交与本报告均推送 `origin/master`；提交作者固定为
`Kexing Shi <kexingshi@microsoft.com>`，无 Co-Authored-By。任务工作树最终 clean，专用生产 Runner 源
工作树与远端 master 同步；原始用户工作区的本地改动保持原样。
