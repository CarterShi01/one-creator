---
doc: implementation-review
title: "Contexture 动态多根图与版本化运行时大升级：总结及独立验收输入"
status: candidate-not-accepted
created: "2026-11-08"
snapshot_date: "2026-11-08"
---

# Contexture 大升级：初衷、方案、落地与独立验收

> **给独立审核 Agent：这是实施者的事实索引与自述，不是审核结论或验收证书。**
> 三语言框架与 OC 接缝已有大量实现，并已推送代码检查点；原始完整目标仍未全部完成。
> 尤其：最新代码完整复验、10k/100k 长历史容量、正式 managed 规范接受、
> OC 安装来源与最新前端接线、部署机器的真实采用均未完成最终签收。
> 请以固定提交的源码、实际执行及独立生成的证据为准，不以本文的“已实现”代替“已验收”。

## 0. 阅读顺序与证据权威

1. 先读 §§1–3，理解为什么做、不能砍掉什么，以及选了什么路线。
2. 用 §4 的四仓固定提交查看 §5 的源码接缝；不要直接拿不断变化的 master 互相比较。
3. 用 §§6–8 区分历史通过、当前局部通过、明确失败和部署递延。
4. 按 §§9–10 独立核验覆盖率、重跑并给出分级结论。

本文是本次升级的时间点总结，不替代 [OC 当前设计入口](../design/README.md)，
不将 [最初研究输入](../briefs/contexture-dynamic-node-graph-runtime-research.md) 升格为现状权威，
也不改写历史 ADR。Python reference 中的 managed 英文 schemas/fixtures 仍是**候选合同**；
原有 static specification pin 与 accepted managed revision 是两件事。

最初完整 blueprint 的标题为 `Contexture Versioned Context Graph Runtime 详细设计`，
配套 `Contexture Versioned Context Graph Runtime 完整实施计划`，均标记 `2026-11-05 / 1.0-draft`。
其不可变副本保存在承接会话的本地材料中，并未作为这两个标题的文件提交到本次 OC 检查点。
本文因此完整列出原目标、工作包与验收场景，不要求另一位 Agent 先访问私人会话才能理解任务。
需要逐字审查 blueprint 时，应取得原文件并核对：

| 原始材料 | SHA256 |
|---|---|
| 详细设计 | `4ca416140e35b3cd113931de7c267e37b8786de69fbc80f1c682b5dffe8b9a91` |
| 完整实施计划 | `bf4ffc488d921225f7a1f3882074faf01d3d0aa98e6bd1fdf0803c06f98b00c8` |

## 1. 最开始的初衷：不是给 Team 做一个会刷新的树

### 1.1 从透明元信息到动态上下文系统

最初诉求是：Contexture 已经充当 Agent 的导航器，但缺少统一、透明的 Node 元信息面。
用户希望能看到 Role/Skill/Tool、authored/effective instructions、schema、parent/members、
uses/dependents、presentation、binding、整棵多根树及摘要，而不是由每个上层业务再造一份树。
随后明确：作者与存储可以多样，不必强制“所有数据从代码中搬走”，但获取元信息必须有框架标准。
前一阶段 Node Catalog 与 OC Role Map 为这个问题提供了静态基础；本次不能把该既有成果重复计为动态升级完成。

真正触发大升级的是**服务启动后树仍会变化**：新增 Skill、Role 改名/移动、Tool 退役、Project 导航变化等。
仅刷新 Catalog 会得到“界面有、实际不能执行”的假树；仅热改 Runtime 会让治理与调试落后于实际执行。
因此要把定义、历史、可执行运行时、Catalog/watch/debug 放在明确、可审计的版本链上。

对于 OC，这服务于“超级个体的上下文操作系统”：面向人压缩到可决策的例外，面向 Agent 保持核心意图，
而不是为了多开 Agent 或建立一个 Team 专用编排器。Team、Project 是不同 graph producer/consumer，
不是框架的业务模型。OC 继续只做上下文与协议边界上的 glue。

### 1.2 用户授权与范围演进

- 原任务要求 Python reference、TypeScript native、Go native 与 One-Creator 适配一起完成；不能只交 Python/demo。
- 公司台式机产生原设计与部分工作，Dev Box 承接其未完成目标；台式机会话取消不表示目标已经完成。
- 用户仅允许**部署机器专用测试**留给部署机器；本地实现、可执行验证与长历史问题不能据此豁免。
- 用户一度提醒不要偏成具体 Team Skill 的产品设计，随后明确恢复原思路。最终没有授权砍掉原 WP00–WP15。
- Team/Project/worker/Panel 的变化应是证明通用框架接入的必要薄接缝，不是借升级重做原有业务产品。
- 用户另行要求将代码检查点推到四仓 master，已执行；这不等于授权发布包、打 tag 或生产切换。

## 2. 原始目标与不能降低的完成定义

### 2.1 完整功能范围

交付 **Versioned Context Graph Runtime**：

| 范围 | 原目标 |
|---|---|
| 图模型 | typed 多根森林；Role/Skill/Tool、typed slots、roots/planes、uses、publications、locales；稳定 ID 与可变 display path 分离 |
| 通用操作 | create/update/rename、attach/move/detach、reorder、roots、uses、delete/cascade/restore、subtree replacement、publication/presentation、import/reconcile；组合事务不露半状态 |
| 精确治理 | candidate 完整验证、preview/diff/impact/approval subject、strict CAS、当前身份与授权、幂等、durable no-op、unknown 恢复 |
| 历史 | resolved events、完整 records/checkpoints、纯 replay、history、definition/effective/execution/observed 或 release 差异、revert 与 release rollback |
| 持久化 | 默认 FileJournal、无默认数据库 driver/service；owner 锁、原子发布、file/directory sync、watermark、checkpoint/blob、错误显式处理 |
| 热运行 | compiler/binding/manifest、immutable generation、prepare/swap、desired/observed、LKG、request/RunLease、排空与资源退出 |
| 产品面 | native/MCP/HTTP/REST/Prompt/Resource 等入口一致；Catalog、授权分页/watch、大对象协议、CLI/debug/management、templates/demos/docs |
| 跨语言 | Python/TS/Go 真正 native 执行共享 corpus；旧 static 合同回归、格式互读/接管、fresh consumer 安装及实际 Host |
| OC | Runtime/Architecture 隔离，Team 治理、Project 导航与正文 authority、Reconciliation、Profile/Attempt/worker、Panel/BFF/frontend、生成物与 source custody |
| 性能运维 | 1k/10k/100k 多 shape 与长历史、五重复、完整 oracle、lease/cache/watch/queue/resource 稳定性、backup/restore/fallback、可逆迁移 |

原计划要求 WP00–WP15 全部 verified，D00–D25/T01–T14/C01–C30 有当前版本证据，
G1–G6 全部通过；不是“多数测试绿了就完成”。新增限制不能泛化为 N/A 来删掉产品能力。

### 2.2 非目标与业务 authority

不做任意源码 eval/native 热 class、自动依赖安装、强制 Wasm、CRDT、共识、跨 graph 原子事务、
多个 writer 抢同一共享目录、完整增量 compiler、packed-log 存储格式迁移或无限旧 Session 存活。
新增可执行实现应走可信注册/远程 binding 或独立进程部署，不伪装成普通节点字段 update。

Contexture 不成为 OC 的业务数据库或权限 authority。Project Resource 正文/ETag/Git receipt、
Team 评测/决策、Reconciliation Coverage 等仍归既有 owner；业务写通过 Brain MCP/领域公开面。
Card/DAG 与执行 lease/run event 各归其既有 authority；不因 graph upgrade 迁入 Hermes。
Hermes 仍只是执行 Hand 和常驻 Provider，不是 Brain、图管理中心或 OC 数据之家。

## 3. 当时的设计考量与最终采用路线

### 3.1 关键取舍

| 问题/替代方案 | 最终采用的实现方向及理由 |
|---|---|
| 动态创建 class、JS eval、Go plugin 当跨语言热编译底座 | 拒绝。语言/ABI/可卸载性/隔离与工具链约束不同；采用语言中立 IR + 可信 binding descriptors，native 行为由 corpus 证明 |
| 原地修改已编译对象 | 拒绝。会产生混代 schema/handler、半树与资源竞态；构建 immutable candidate/generation，再做短 gate 内 pointer swap |
| Catalog/ROSTER/UI 独立维护“当前树” | 拒绝。Catalog 与执行来自同一 accepted/serving generation；UI 是授权投影，不另建 authority |
| 强制声明迁出代码、CRUD 塞进每个 Node | 拒绝。保留 Python class/TS object/Go builder；lower 成统一 immutable facts，变更由 graph aggregate 事务负责 |
| 把 path 当永久身份 | 拒绝。stable node/publication ID 保持，rename/move 改派生 ref/path；历史 diff 按 ID 对齐 |
| 把 commit、active、release 合成一个布尔 | 拒绝。graph head、desired epoch、local observed/boot/generation 独立；准备失败不撤销已提交定义，也不冒充已服务 |
| 为历史重放 commands 或历史 Tool | 拒绝。Journal 记录已接受 resolved facts；replay 只做纯 reducer，不能重跑授权、网络、随机数或业务副作用 |
| 数据库/broker 作为默认前置条件 | 不采用。JournalPort 可替换，首版 FileJournal 单 owner 本地 store；避免服务/driver 运维，但不降低文件协议工程要求 |
| 单一 mutable region/保护树替代通用 CRUD | 不采用。Node 创建时静态 `inherit/true/false`，完整 base/candidate 影响闭包与当前 admission；move/cascade/rebuild 不能绕过 locked node |
| 历史 pin/receipt/hash 作为授权 | 拒绝。它们证明身份/内容/结果，不证明当前权限；每次请求及 owner 写边界重新检查 identity/policy/fence |
| 三语言共享 Python object model 或只复制 golden | 拒绝。英文 schemas/semantic contract、canonical bytes、错误码、共享 inputs/observations；每种语言独立执行 |

### 3.2 最终采用的架构主链

```text
语言声明 / 业务公开 producer
          │ reviewed lower / stable IDs / registered binding
          ▼
GraphDefinition + GraphTransaction
          │ candidate validation + preview + current admission + CAS
          ▼
Journal: atomic accepted record + receipt + durable watermark
          │ pure reducer
          ├─► history / diff / checkpoint / authorized watch
          ▼
compiler + pinned registry/artifact manifest
          │ resource prepare; no business Tool body execution
          ▼
immutable generation
          │ current admission + exact desired recheck + short pointer swap
          ▼
same-generation request/RunLease
          ├─► native / MCP / REST / Prompt / Resource
          └─► authorized Catalog / paging / debug / UI projection
```

Core 不导入 OC、MCP SDK、HTTP 或文件系统；storage、binding/compiler、Host 与 CLI 是各自 adapter。
默认单 owner 串行 append。文件 rename 的可见点与 sync 后确认的 durable watermark 不混淆；
结果 unknown 停写并回查，不能换幂等键盲重试。Checkpoint/index/hint 可重建，不与 Journal 双写争权。

版本轴至少包括 graph revision、store journal_seq、release_epoch、local generation、instance/boot、
definition digest、execution manifest digest、view/catalog digest，以及 package/wire/journal/semantic/ABI。
计数器用 canonical 十进制 string；不能把同 revision 当成同执行 artifact，或把旧 boot observed 当活实例。

managed JCS profile 与旧 Catalog canonical profile 分开；旧 golden 不改。managed refs 含 graph/generation/node
身份，不按旧 path 偷换目标。revert 是新的受审 graph commit；release rollback 是新 epoch，均不重写过去。
disclosure-only 图不 resolve 执行 binding/Channels，Runtime 与 Architecture 不共享执行身份。

**注意“最终选定”的层级：**用户认可的工作方向与已采用代码路线是以上方案，
不是每一项候选 wire/encoding 参数都已获得正式规范批准。
[`accepted_spec_revision`](https://github.com/CarterShi01/contexture-mcp/blob/b7778e77fb6b408158449269899174dbfad7acfb/spec/managed/manifest.json)
仍为 `null`；[Q01–Q06](https://github.com/CarterShi01/contexture-mcp/blob/b7778e77fb6b408158449269899174dbfad7acfb/spec/managed/decisions.md)
不能由实施者自行填“accepted”。

## 4. 已提交的四仓检查点与实施过程

### 4.1 审核固定版本

| 仓库 | 本次总结的代码基准 |
|---|---|
| Python | [`b7778e77fb6b408158449269899174dbfad7acfb`](https://github.com/CarterShi01/contexture-mcp/commit/b7778e77fb6b408158449269899174dbfad7acfb) |
| TypeScript | [`6cf0ca46ee92c31a14a4133d849c17960f2c96eb`](https://github.com/CarterShi01/contexture-mcp-typescript/commit/6cf0ca46ee92c31a14a4133d849c17960f2c96eb) |
| Go | [`490bc221ec4a4ddac2327e60b6ffcd1b4403d5f5`](https://github.com/CarterShi01/contexture-mcp-go/commit/490bc221ec4a4ddac2327e60b6ffcd1b4403d5f5) |
| OC | [`31704aad1e459af4d545194aa066863a32cccf93`](https://github.com/CarterShi01/one-creator/commit/31704aad1e459af4d545194aa066863a32cccf93) |

这些 tip 在代码检查点交付时均经 `ls-remote refs/heads/master` 与本地 HEAD 独立核对。
上表是本文证据对比的固定代码基准，不表示随后 OC master 不再变化。本文首次单独文档提交的父代码
基准是上表 OC；文档交付期间另合入了 §5.3 所述并发来源修复。文档或 merge 不把历史 tests 升级为当前通过。

### 4.2 主要阶段与偏差

1. `2026-11-05` 原研究/详细设计/完整计划明确了通用动态框架与完整跨语言目标。
2. Dev Box 在独立工作树承接，持续补图模型、事务/历史、Journal、native runtime/Host、共享合同及 OC 接缝。
3. 补齐 Team/Runtime/Architecture 的 source-pinned lowering、worker 版本拒接、Project 导航、
   Reconciliation 恢复和 Distribution bootstrap custody；局部与完整门多轮执行。
4. WP14 暴露长历史热点，先做 JSON/验证/索引优化，随后发现 tuple/array 全前缀复制仍累计二次方，
   又采用开源 persistent collections 修复内部内存结构。最后这轮变化尚未完整重新资格化。
5. 推送检查点时 OC 远端有并行 frontend/desktop/installation 更新；保留这些提交并非强制 merge。
   两处冲突在 [前端 package scripts](../../cockpit/web-next/package.json) 与
   [core UI contract](../../cockpit/web-next/ui-contract/core.spec.ts)，保留 managed-team、desktop 合同及 workspace imports。
   合并只做了 JSON/冲突标记检查，**没有跑合并后的完整 frontend/OC gate**。
6. Go 首次检查点漏 stage 三个直接嵌入 debug assets、两个既有测试 oracle 及生成器。
   最后补提交 `490bc221`，`go test -race -count=1 ./debug ./introspection` 通过；没有重生成 expected bytes。

过程存在推进问题：反复往返证明与性能修复、未及时提交、长测试多次停启，造成用户多次催促。
这不是完成证据；被停止/超时/中断的批次均不得当通过。交付检查点是保存现状，不是整体签收。

## 5. 现在落地的内容与源码入口

“已实现”在本节表示有候选源码；“已有本地证据”不表示当前四仓所有目标已验收。

### 5.1 三语言框架

| 部件 | 目前内容与审核入口 |
|---|---|
| 图/事务/事件/历史 | 三语言 typed graph、commands/admission、resolved facts、history/diff/revert 候选；[Python graph](https://github.com/CarterShi01/contexture-mcp/tree/b7778e77fb6b408158449269899174dbfad7acfb/contexture/core/graph)、[TS graph](https://github.com/CarterShi01/contexture-mcp-typescript/tree/6cf0ca46ee92c31a14a4133d849c17960f2c96eb/src/core/graph)、[Go graph](https://github.com/CarterShi01/contexture-mcp-go/tree/490bc221ec4a4ddac2327e60b6ffcd1b4403d5f5/core/graph) |
| 耐久/恢复 | 三语言 FileJournal/checkpoint/blob/owner lock/unknown/receipt、native fault/interop 与离线 ops；[Python Journal](https://github.com/CarterShi01/contexture-mcp/blob/b7778e77fb6b408158449269899174dbfad7acfb/contexture/server/managed_journal.py)、[TS Journal](https://github.com/CarterShi01/contexture-mcp-typescript/blob/6cf0ca46ee92c31a14a4133d849c17960f2c96eb/src/server/managed-journal.ts)、[Go Journal](https://github.com/CarterShi01/contexture-mcp-go/blob/490bc221ec4a4ddac2327e60b6ffcd1b4403d5f5/server/managed_journal.go) |
| compiler/runtime/release | pinned binding/generation、desired/observed、request/lease、资源 prepare/unwind/retirement；[Python application](https://github.com/CarterShi01/contexture-mcp/tree/b7778e77fb6b408158449269899174dbfad7acfb/contexture/application)、[TS application](https://github.com/CarterShi01/contexture-mcp-typescript/tree/6cf0ca46ee92c31a14a4133d849c17960f2c96eb/src/application)、[Go managed](https://github.com/CarterShi01/contexture-mcp-go/tree/490bc221ec4a4ddac2327e60b6ffcd1b4403d5f5/managed) |
| 产品与 compatibility | Catalog/debug、managed refs/Host/read/page/watch/CLI/ops/native consumer 候选及旧 static 回归；存在代码不等于每个原命令/入口/大对象场景已闭环 |
| 跨语言数据合同 | native schema/decoder/default/coercion/validator/handler 真执行；[27-case primitive 说明](https://github.com/CarterShi01/contexture-mcp/blob/b7778e77fb6b408158449269899174dbfad7acfb/spec/managed/portable-binding-primitives.md)，observations SHA256 `75fd9467d083287cc74c1934554cc49730c77ce70dcffcf5e21e0b87a6a0bf13`；只证明有限数据子集，不证明任意 native ABI |

最新性能/可靠性改动：

- Python History 内部 `rpds.List`，公共 `records` 仍是 lazy/cached tuple；TS 用 Immutable.js List，
  公共 frozen array 保留；Go 用 `benbjohnson/immutable` List，公开 detached slice 保留。
- 任意公开 History constructor 仍验完整链，可信 append 只验新 link；旧 cut/fork 不能受新 append 影响。
- TS/Go Journal projection 的 records/receipt/blob/batch 内部 persistent 结构与 lazy checkpoint，
  Go 首次 checkpoint 用 `sync.Once`；Owner 热路径不取每次全量 public array。
- 三语言物理 FileJournal 重建 batch-ID index，锁内只追加新 record/receipt/batch；
  fault hooks 覆盖部分内存发布失败，rollback 保留旧可读 cut、停后续写，reopen 恢复实际 durable suffix。
- Python immutable definition digest memo、bounded offline compiled `jsonschema-rs` cache、
  module-level JSON walkers、lazy error path、受验证的 ASCII/int JCS fast path；没有删 Unicode/numeric/cycle/schema 检查。

**需审核的设计偏差：**原 blueprint 将 persistent-map 优化列为后续，并明确暂不用该库。
此次内部 collection 优化已经用了 RPDS、Immutable.js、Go immutable；没有改变公开 tuple/array、
文件/wire 格式或权限合同，但“是内部优化”不能代替对原设计边界的批准。
曾尝试询问该选择，未取得正式用户/规范批准；下一位审核者应审查是否接受并同步设计，而非宣称原计划早已批准。

### 5.2 One-Creator glue

| 接缝 | 当前落地、边界及入口 |
|---|---|
| bootstrap/Host | [graph_runtime](../../oc_app/bootstrap/graph_runtime.py) 明确 `static/shadow/managed`，static 默认；[graph_native](../../oc_app/bootstrap/graph_native.py) 捕获可信 ports/source/bindings、借用 Host Channels 并等待真实 lease 退出，不隐式发明身份/存储/授权 |
| Runtime/Architecture | 分离 graph identity、reviewed SeedManifest/stable IDs 与 typed instruction refs。历史被测 Runtime144 保留原141程序并加3薄 Skill；172导航 refs、480 nodes、336 bindings、0 semantic gaps；Architecture24 reviewed programs。这些是当时 source snapshot 的数字，不是并入最新 master 后的重新盘点 |
| Team 治理 | [Team graph authoring](../../oc_app/modules/team/application/graph_authoring.py)、[accepted Team adapter](../../oc_app/bootstrap/graph_team.py)：draft/eval/decide 与 exact preview/approval/commit 接缝，Profile 业务 ID 与 node ID 分开；locked node 普通 mutation 仍拒绝 |
| 人类 Team 树 | [当前 Cockpit 说明](../design/30-interfaces/cockpit.md)：OC `/v1/team/tree` → Panel `/api/team/tree` → `oc.team-tree/2`，同 accepted pin 的授权 metadata/roster，不混 offline Role Map；counts/digest 脱敏，managed no-store，拒绝后清旧缓存；不因“目录可见”准许 worker 分配 |
| worker/Attempt/Task | [worker capability admission](../../hands/task_sessions/version_admission.py) 与版本链冻结/verify-hold 拒旧 worker；实际 installed capability 仍需可信部署 source，不能相信 worker 名字、作者 JSON 或 harness |
| Project | [metadata navigation](../../oc_app/modules/project/application/navigation.py) 与 [bootstrap factory](../../oc_app/bootstrap/project_navigation.py)：只读当前授权公开 API 的有界 metadata，独立 disclosure-only dataset 普通 reconcile；不迁移正文、ETag、Git receipt 或 Project parent 权威 |
| Reconciliation | [service](../../oc_app/modules/reconciliation/application/service.py)、[target versions](../../oc_app/modules/reconciliation/application/versions.py)：exact target pins 进原 plan digest，fence 跨 Owner 写与 Coverage；恢复 approved applying、按 receipt 查询 uncertain Schedule，不盲 create；无 source 拒 managed 写，static/no-action 保留 |
| Distribution | [release resolver](../../distribution/resolve/release_resolver.py)、[package builder](../../distribution/package/build_release.py)、[bundle service](../../distribution/bundle/service.py)：immutable bootstrap source/content/profile/MCP ref 与身份闭包，tar hash/唯一 bounded package.json/内外 plan/version/source 检查；不复制 live Team 为数据之家、不授 worker 权限 |

### 5.3 实际安装来源：必须单独验收

首次按 OC `31704aad` 代码基准核读及本机环境诊断时：

- 该基准的 [OC source lock](../../oc_app/runtime/contexture.source.lock.yaml) 为
  `27f20868fe74ed4ebe7807c2f5f65572301c8745`，checkout 为 `vendor/contexture`，不是上表新 Python tip。
- [OC pyproject](../../pyproject.toml) 的 Contexture 范围仍为 `>=1.1,<1.2`，
  uv source 指向 `vendor/contexture`。不能仅凭 package version `1.1.0` 推断 managed 候选已安装。
- Dev Box 专用 OC 验证环境实际 `contexture.__file__` 位于同级 `contexture-mcp/contexture/__init__.py`；
  当前 metadata 为 `contexture-mcp 1.1.0 / rpds-py 2026.9.1`。
  这是当前只读环境诊断，不是历史 receipt 的完整依赖 fingerprint。

**所以：候选源码在远端、本地受控环境已加载，不等于仅 clone OC + 按仓库 lock 安装就会获得同一候选，
更不等于生产已启用 managed。** 安装/依赖闭包/source lock/registry artifact 一致性属于未关闭的本地交付项；
不能全部推给部署机器。本文记录现状，没有擅自修改 pin 或替用户批准规范。

**文档交付期间的并发更新：**推送前远端新增
[`8e208bda` 来源/构建闭包修复](https://github.com/CarterShi01/one-creator/commit/8e208bda870c626ff7e48625cb3bce8dba2e197d)，
已非强制合入。其 source lock 已将上述旧 pin 更新为 `b7778e77fb6b408158449269899174dbfad7acfb`；
同时修改 product-source manifest 与 personal edge Docker 构建路径，纳入新 frontend/Distribution 来源。
因此“pin 仍旧”是先前固定基准的事实，**不再是合并后源码的事实**。
该修复属于并行上游工作，不是本文新增实现；本次没有对合并后的安装/构建/managed 全链路重新执行资格门。
审核者应对比两个基准，认可已经完成的 pin 修改，同时保留“实际安装/产物/运行证据尚待验证”的区别。

## 6. 已有验证证据及其适用边界

### 6.1 历史完整门

下列本地 receipt 的 `passed/sources_unchanged` 均为 true，计数与保存的 receipt 已核读；
此前四个 SHA256 已独立重新匹配。但它们早于最后 persistent collection/TS-Go Journal 修复和 OC 上游合并，
**不是上表最终提交的 full-pass 证书**。

| 仓库 | 历史门/计数 | 本地相对路径 |
|---|---|---|
| Python | 2688 pytest、0 skip；8 steps，types/lint/pyproject/porting/product/incremental/release-bindings | `docs/verification/devbox-final-python-20261107-parent3/receipt.json` |
| TS | configured full check 818、offline CLI 20，0 skip；build/check/ops 3 steps | `docs/verification/devbox-final-typescript-20261107-parent4/receipt.json` |
| Go | full uncached race 914、0 case skip；8 steps，vet/tidy/format/conformance/release/fresh consumer/interop | `docs/verification/devbox-final-go-20261107-parent3/receipt.json` |
| OC | 107 native +12 Host，8 compatibility scripts；17 steps，freshness/types/scoped lint | `docs/verification/devbox-owner-versions-20261107-parent7/receipt.json` |

Receipt SHA256：

```text
Python d405d88d435553c78eb8eb28878bc098860b2f67d61e53f0732facca3f28df05
TS     22b03f9003e9bb2af11d81dce9bacd2471ce87d6f5ab0428a436adfaeb2bd06c
Go     8dde06b34744cc6175f420bcc16fe90494998abca6ced1e59a83b8353a928412
OC     864401ea46937b265c386a1d193b32672696681381440e2d77b8e7840d1172bb
```

OC 的 `lint-baseline-exact` 原始 exit 为 **1**；gate 判断的是针对当时 HEAD、
同路径/同工具的 diagnostic code/message/count 无新增，并非“全仓 lint exit 0”。
审核时应评估该基线比较是否充分，不能把这条改写成所有旧 lint 问题均已解决。

### 6.2 最后改动的局部证据

- Python History/Owner/durable focused 82 cases 与 types/scoped lint；10000 no-op append
  不 materialize public tuple、公共视图缓存、重建相等、左右 fork 隔离。
- TS History/projection/native Owner focused 29 cases，types/scoped lint；1000 extension
  的 public-array materialization/receipt-index walks 为0，首次 checkpoint 索引构造及旧 cut 保持。
- Go History/projection/native Owner selected race；1000 extension 的 checkpoint 尚未构建，
  10 goroutines 首次读取完整 receipt index，`sync.Once` 覆盖该并发路径。
- TS 23 native Journal tests，包括 actual subprocess crash/locking/backup/restore/Python interop；
  Go selected ManagedJournal race，包括 memory-index fault 后 rollback/reopen/duplicate refusal。
- Go 最后漏文件补提交前，两包 `debug/introspection` uncached race 通过。

上述是承接过程已保存的执行结果索引，除上一条外不是本次写总结时重新运行。
下一位 Agent 应验证 raw output/source fingerprints，而非仅核对测试名称或本文计数。

### 6.3 WP14：通过、失败和停止必须分开

| 批次 | 实际结果 | 不能推出什么 |
|---|---|---|
| `final-json-native-five-20261107-i` | history1000 + churn10 各五重复，10/10，0 errors；complete records/receipts/indices、close/reopen/fresh-process oracle；median writes58.74s/reopen12.46s/churn28.12s | 早于最终 collections，不能代签最新 source、10k/100k 或独占环境 SLO |
| `wp14-native-10k-five-repeat-20261107-c` | 只完成1/5；10000 changing+1000 noop、11001 records 与两恢复 oracle 通过；writes876.87s/reopen161.76s/worker1187.58s | 不是五重复通过；其余显式停止；不是当前源码验收 |
| `wp14-native-100k-five-repeat-20261107-2114` | **失败**：3600s worker limit，进度约20k changing commits；原始失败保留 | 不是平台不可测，也不是通过；不能提高 timeout/删除 oracle/关闭 durability 来换绿 |
| 最终 collections/Journal 源码 | 有局部复杂度/可靠性测试 | 最新10k/100k五重复、长 lease/cache/watch/queue/resource soak 尚未执行完成 |

原计划还要求完整 shape/text/schema/high-indegree/cycle/churn 矩阵、cold recovery/full scrub 分开、
RSS/allocations/GC/scan/queue/lag、固定 seed/输入/依赖/FS、回归曲线与操作计数。
纯 core 多 shape 测试或一次 wall time 均不替代 native durable history 和有界资源稳定性。

### 6.4 证据并未全部随代码上传

大量 `docs/verification` 原始日志/receipt 与会话专用 aggregate runners 有意未纳入四仓代码检查点。
上面的本地路径是证据定位信息，**不是承诺远端相同路径存在**；SHA 相等只证明保存的 receipt bytes，
不独自证明日志真实、source unchanged、coverage 足够或 reviewer 接受。

仅能读取 GitHub 的 Agent 应重新运行固定版本并生成自己的 receipt，或另行取得原证据。
不得凭本文把无法读取的 raw logs 视作已审查，也不得把旧 ledger 的 `current/passed` 字段当最终源码证书。

## 7. 对原 WP00–WP15 的现状逐项对照

下表是“候选实现/接受义务”的区别，不是逐个 WP 的最终签收。旧 progress ledger 中的 `partial/remaining`
有些早于后来补齐的代码，必须分清**真正缺实现**与**实现已有、证据未闭合**，不能照抄成 bug 清单。

| WP | 原工作包 | 当前状态与仍须证明的内容 |
|---|---|---|
| 00 | 基线/完整 inventory | 历史1802 surfaces/132 mappings/0 unmapped；最终 helpers/dependencies/OC upstream delta 与 D/T/C/producer/consumer 总映射未刷新 |
| 01 | normative freeze | schemas/vectors/decisions/primitive proof 已有；Q01–Q06 disposition、accepted revision、design/corpus/pin 同步未签收 |
| 02 | G1–G4 风险纵切 | 多 native/real graph/Host/barrier/fault 证据已有；最终代码风险模型与所有交错的 aggregate 尚缺 |
| 03 | model/lower/index | native immutable typed model/index 已有；完整声明/语义 adapter/ordering/复杂度与 source 覆盖未总签 |
| 04 | 全命令/事务/policy | commands/CAS/preview/mutability/Owner 已有；原命令集、组合暂态与全部 negative/不执行副作用场景需逐一映射 |
| 05 | events/history/diff/revert | 内核与新 persistent History 已有；四种差异/retention/blob/migration/revert 端到端及最新 native 总验证未闭合 |
| 06 | FileJournal/checkpoint | 三语言实现、fault/interop/delta index 已有；最新完整矩阵与 physical-platform 保证未完成 |
| 07 | compiler/binding/generation | native pinned paths/OC lower/有限 coercion proof 已有；所有 binding/declaration 与最终 G1/G3、规范接受仍缺 |
| 08 | release/request/lease | durable desired/observed/prepare/request/leases 已有；完整 lifecycle/wait/supersede/timeout/LKG/cancel 与长资源稳定性需重验 |
| 09 | refs/Host | native managed ref/MCP/HTTP/REST/Prompt/Resource 候选已有；completion/run negotiation/literal refs 与全部 current Host/fresh consumer 未总验 |
| 10 | Catalog/page/watch/CLI/debug | 多 read/watch/ops/product surfaces 已有；大对象/大批次/撤权 cursor/backpressure/完整 browser-CLI/native journeys 未总验 |
| 11 | TS/Go native parity | candidate 实现与历史完整门/interop 已有；最后改动后的全门、安装包、生态 metadata 与完整 accepted parity 未闭合 |
| 12 | OC adoption | 本地 Team/Project/Reconciliation/worker/Panel/Distribution 接缝已有；安装来源、最新 workspace/desktop 接线与全 consumer local journeys 未签 |
| 13 | ops/backup/fallback | doctor/consistent backup/isolated restore/refusal/redaction 已有；完整 software/platform/fault/fallback/operations 矩阵尚缺 |
| 14 | 性能/容量 | 多轮热点修复与 bounded proofs 已有；最新10k/100k五重复及长稳定性仍未完成，旧100k明确失败 |
| 15 | 最终集成/接受 | 四仓代码检查点已推；所有 WP/D/T/C/artifacts/current-source/G1–G6 的最终 receipt 尚未形成 |

## 8. 哪些必须本地完成，哪些可留部署机器

### 8.1 不能递延为“部署问题”的本地项

1. 最后源码的四仓 full/type/lint/static regression/consumer/interop/actual local Host。
2. OC 候选依赖/source-lock/artifact/registry 真实安装闭包，不靠专用 venv 的 sibling editable 代替产品安装。
3. OC 并入 workspace/desktop 后 Team/Panel/BFF/frontend 接线、契约/build/browser 与 owner local journeys。
4. 原始命令/入口/大对象/批次/lease/release/回退的 coverage 差项；缺实现则修，旧 ledger 过时则更新。
5. 最新10k/100k history 五重复、完整 oracle、资源/queue/cache/watch 长跑与原定 measurable thresholds。
6. 规范/设计偏差 disposition，最终 D/T/C/WP/source/artifact 矩阵；不伪造 reviewer acceptance。

### 8.2 用户授权的部署递延，全部是 deferred-not-passed

- 生产 identity/policy/selection/fencing 与管理权限的实际配置。
- 实际 installed worker 的可信 capability source、Profile/Attempt/new Session adoption。
- 外部 Provider/账号/凭据真实 journeys、TLS/routing/affinity、线上浏览器入口。
- Windows/Linux/macOS 对应物理 FS/断电/VM/平台 fault 的 guarantee qualification；
  本地 `/tmp` ext4 strict/subprocess 不证明全平台断电耐久。
- shadow→canary→consumer cutover、故障时保持旧服务、迁移/生产 rollback 演练。
- 独占部署机上的 SLO、稳定窗口与容量宣传。

### 8.3 G1–G6 当前结论

| Gate | 当前可诚实给出的结论 |
|---|---|
| G1 无损 lower | 有真实本地 OC/native 证据；最终声明/refs/binding/current-source 总覆盖未签收 |
| G2 历史/三语言 | native/有限 differential/interop 已有；完整最新矩阵未签收 |
| G3 热运行 | 局部 release/request/lease/barrier/resource 证据已有；完整最新 lifecycle/稳定性未签收 |
| G4 真实 crash | actual subprocess recovery 已有；最后代码完整 fault 与物理平台保证未签收 |
| G5 容量 | **未通过**：当前长历史/五重复/soak 尚缺，旧100k超时 |
| G6 可逆迁移 | local Owner/admission/backup/restore 已有；全 consumer 迁移与部署 cutover/rollback 未通过 |

## 9. 给独立审核者的最小完整验收清单

### 9.1 最容易被“有代码/有测试”遮住的检查点

- 安装链是否真的加载固定的候选 artifact；`contexture.__file__`、package metadata、source lock、registry 与 dependency hashes 是否一致。
- 每种 native 的 producer 是否真的运行，是否只复制 reference fixture/golden；旧 static 与新 managed corpus 是否分别锁定。
- 全命令/入口/字段是否有正负证据；“多同 graph transitions 放进一个 Journal record”目前仍有显式 unsupported candidate 合同，
  应与原 batch/History 设计核对，不静默 N/A 或放松 ordering 来通过。
- locked node 是否能被 ancestor rename/move/reorder/cascade/publication/replace/restore/同ID重建绕过。
- receipt/hash/pin/source attestation 是否被当权限；identity/policy 变化是否在 effect 前拒绝；显式 run pin 是否仍受当前撤权约束。
- schema/decoder/default/coercion/effect/handler 是否同一 binding/generation；27-case proof 是否被扩大成任意 ABI 可移植。
- append/sync/内存发布 fail 是否留下旧可读 cut、unknown 停写、reopen/receipt 恢复；是否存在成功形状 fallback/遗漏错误。
- old boot observation、late prepare、new desired、cancel、shutdown 是否导致错误 active/资源提前 close/重复副作用。
- Catalog/Panel/UI 是否与同代授权树一致；隐藏 counts/digests/ETag、旧 cache/old ref 是否泄漏或误指向。
- Projection/public tuple-array 的 lazy cache 是否只缓存 immutable data、无权限缓存；性能是否仍有其它全前缀/兄弟数组二次方。
- Project/Team/Reconciliation 与执行 Provider 是否越过各自 authority；source bootstrap 是否被当 live graph 数据之家。
- internal persistent collections、candidate schemas 与原设计的偏差是否经正式 disposition，旧文档是否仍有相互矛盾的“当前”描述。

### 9.2 原 C01–C30 必须逐项给出状态

| Case | 至少要复现与观察 |
|---|---|
| C01 | 多根/plane/process/locales 首 seed，revision1，重启不覆盖 Journal |
| C02 | 全部单操作及组合事务，跨 root/slot/relations/replace/restore 的字段断言 |
| C03 | 暂态 detach 最终合法、forward/同ID重建拒绝、rename-back no-op |
| C04 | mutable inherit/false/true child、ancestor/cascade/path 绕过与独立 trusted migration |
| C05 | 两作者同 base 单赢家、幂等回读/不同 payload conflict/expired approval 拒绝 |
| C06 | 原始 JCS Unicode/UTF16/numeric/-0/duplicate-key vectors，旧 Catalog digest 不变 |
| C07 | resolved batch 与 direct candidate、checkpoint+tail 与 full replay、upcast/semantic migration |
| C08 | 第二 owner/锁替换/stale PID/native-WSL store 隔离，不删锁继续写 |
| C09 | 每 commit 点 kill/shortwrite/sync/diskfull/renameunknown，receipt query 不重复变更 |
| C10 | checkpoint/hint/bucket/record/blob 损坏与遗漏，fast recovery/full scrub 保证区分 |
| C11 | 同名 registry 换 artifact/schema/effect mismatch 在 handler 前拒绝 |
| C12 | 作者后改不变旧代、Channels lease/unwind/真正退出 |
| C13 | epoch/lateprepare/supersede/durablewatermark/unknown 禁止 swap |
| C14 | swap 后 observed 写失败、new boot、failed desired/LKG、rollback 新 epoch |
| C15 | openA/publishB/invokeA、matching explicit lease、wrong actor/tenant/boot/expiry |
| C16 | renew 不扩权、current revoke、explicit upgrade 不继承旧 approval |
| C17 | refs/uses/process/Prompt/Resource/REST/completion 同代与 wrong-plane 拒绝 |
| C18 | 超宽 authorized page 与完整 process cards/relations、large schema/diff/preview blob |
| C19 | concurrent cursor 截取点、断线重复完整 batch、slowconsumer resync、撤权清 cache |
| C20 | 大 resolved batch descriptor/fetch，原子一次 apply 与 hidden view 不泄漏 |
| C21 | stable-ID move/renameback/reorder diff、content revert 新 head、release rollback 不改 head |
| C22 | Runtime/Architecture 隔离、unbound Tool 无执行合同、locale 只改展示 |
| C23 | management/offline/HTTP 授权、debug 只读、history/receipt/ETag/counts redaction |
| C24 | paused writer backup/manifest、fresh isolated restore、wrong format/live store refusal/fallback |
| C25 | 1k/10k/100k shapes/text/history/churn、cold metadata/recovery、完整 RSS/GC/allocations |
| C26 | latestdesired 抖动 bounded queue/backpressure/superseded，no-op/batch 不吞 approval |
| C27 | 三语言 fresh install/file handoff/static wire/CLI scaffold/current real MCP Host |
| C28 | Team Skill治理/new Session、Role rename/move与Type impact、Tool退役、old worker拒接、Panel同代 |
| C29 | Project Resource/Git authority、navigation atomicity、Reconciliation retry/applying/Coverage/noaction |
| C30 | shadow 无重复副作用、canary保旧代、停止新写可退、保留Journal、all-consumer状态诚实 |

每项需映射 D/T、language test/fixture、commit/artifact/依赖/FS、实际结果/日志。
负例必须观察“不应执行”的 handler/write/close 计数与泄漏，不只最终 JSON 相等。

## 10. 可执行复验入口与期望输出

本次写总结**没有**启动新的长测试或声称这些命令已在上表最终提交全过。
以下为已核对存在的入口；下一位 Agent 应按仓库 instructions/依赖与平台条件执行。
安装依赖、trusted policy/registry、原生 FS、interop 环境需显式配置，不能 silent fallback。

### Python reference

```text
python -m pytest -q -ra
pyright --pythonpath <qualified-python>
ruff check contexture tests scripts
validate-pyproject pyproject.toml
python scripts/verify_porting_contract.py
python scripts/product_manifest.py --check
python scripts/incremental_manifest.py
python scripts/verify_porting_contract.py --release-bindings
```

### TypeScript / Go

```text
TS: npm run check
TS: node --import tsx --test test/managed-store-ops.test.ts
Go: go test -race -count=1 -json ./...
Go: go vet ./...
Go: go mod tidy -diff
Go: gofmt -l .
Go: go run ./internal/conformancecheck
Go: go run ./internal/releasecheck v1.0.1
```

Go format stdout 应为空。Go `[no test files]` package 不是 test-case skip。
TS build/dist 必须稳定后再进行 Go/TS interop，避免并发 clean 破坏被测 artifact。
native interop 要显式 pin `CONTEXTURE_MANAGED_SCHEMA`、Python/Go reference、
Journal Python/Node/TS 与 offline CLI；环境缺失应记录 blocked，而不是跳过后算通过。

### OC 本地

- [graph bootstrap verification](../../oc_app/tests/run_graph_bootstrap_verification.py) 与
  [native graph tests](../../oc_app/tests/test_graph_native.py)，再跑 Team/HTTP/worker/Project/Reconciliation/Distribution。
- 历史107组合的 modules：`test_worker_graph_admission`、`test_worker_graph_admission_native`、
  `test_work_graph_versions`、`test_work_graph_versions_native`、`test_team_graph_authoring`、
  `test_graph_http`、`test_project_navigation_native`、`test_distribution_bootstrap_versions`、
  `test_reconciliation_applying_recovery`、`test_reconciliation_target_versions`、
  `test_runtime_instruction_reviews`、`test_runtime_instruction_reviews_native`、`test_graph_instruction_reviews`，
  均在 `oc_app.tests`；例 `python -m unittest -v oc_app.tests.test_project_navigation_native`。
- native Runtime review 要给 `OC_RUNTIME_REVIEW_NATIVE_STORAGE` 一个新的 native local `/tmp` 目录；
  Journal/registered SQL 不放 repo/9p/SMB。cwd、sys.path 与 import source 要核对，不能跑错原主树。
- compatibility scripts：`check_reconciliation_contract/saga`、`check_project_use_case/resources`、
  `check_task_sessions`、`check_task_automation`、`check_automation_control/messages`。
- `python distribution/tests/selftest_v2.py`；
  `python tools/distribution/compile_capability_manifest.py --check`；
  `python distribution/package/build_release.py --profile runtime --check` 与 architecture 同入口。
- 前端按 [Panel scripts](../../cockpit/panel/package.json)、[Workspace scripts](../../cockpit/workspace/package.json)、
  [Desktop adapter scripts](../../cockpit/desktop/package.json) 与
  [Web scripts](../../cockpit/web-next/package.json) 实际入口执行。Web 至少包含 managed-team/core
  UI contract 与 desktop contract；不能只复验旧 web-next fixture 就签收当前客户端主入口。

### WP14 native 长历史

在 Linux Python、隔离 native `/tmp` FS、qualified 依赖/足够资源下，使用
[真实 durable workload runner](https://github.com/CarterShi01/contexture-mcp/blob/b7778e77fb6b408158449269899174dbfad7acfb/scripts/managed_durable_workloads.py)：

```text
python scripts/managed_durable_workloads.py --profile native --sizes 10000 100000 --cycles 10 --repetitions 5 --timeout 3600 --memory-mib 2048 --native-root <new-isolated-native-/tmp-root> --output <new-unique-receipt>
```

以上是待执行资格矩阵，不承诺一次就会通过。`logic` 只验证 test-port 逻辑，永不证明 durable history。
不得覆盖旧 receipt/失败日志；source/依赖/参数发生变化后要用新 label。

### 独立最终输出

建议审核 Agent 输出一份新的验收报告，而不是编辑本文把所有行改绿：

1. 四仓实际审查提交、artifact/fixture/spec/source/dependency fingerprints。
2. 原始目标/设计符合性与偏差 disposition，尤其 source lock、collections、候选规范与前端变化。
3. 每个 WP/D/T/C 的 `verified / implemented-not-verified / missing / failed / blocked / deployment-deferred`，
   附具体源码/场景/日志；指出旧 ledger 过时而非真实代码缺失的条目。
4. G1–G6 分别结论，以及 handler/权限/资源/耐久/历史完整性和容量的可测断言。
5. 必须修的实现或证据缺口，及明确需要用户/规范 owner/部署机决定的事项。
6. 分开给“候选代码可继续集成”“原始功能目标完成”“可迁移”“可生产发布”结论。
   后两者不能因代码已 push、历史 full-pass 或本文自述而自动通过。

**当前最终结论：采用的框架路线已大规模落地，四仓代码已保存到远端；这不是原大目标已全部达成。
下一阶段是独立审核、真实缺项补齐与按最终代码验收，不是将未完成项包装成发布或部署成功。**
