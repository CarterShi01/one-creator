---
doc: research
title: "OpenViking 模型依赖、成本与代码落位"
status: draft
last_reconciled: "2026-09-17"
provider_version: "v0.4.20"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# OpenViking 模型依赖、成本与代码落位

> 调研与架构提案，不是实施/部署/模型实测。延续[正文托管研究](cockpit-knowledge-providers-2026-09-17.md#L272)：一期 Desk＋空间 Memory，Notebook 二期。仅读取当前仓库及上游固定版本源码与文档；没有调用模型或读取真实数据/凭据。

## 1. 结论

- **不是零 token 的普通存储工具。** 正文读和目录浏览不必推理，但默认写入的派生处理、语义查询和可选自动记忆等会调用模型。
- **不强制连接云端大模型。** VLM 可不配置；embedding 可本地运行。但无 VLM 会失去或降级摘要能力，本地推理只是可能没有云端按 token 账单，不是没有模型与算力消耗。
- **正文托管候选定位不变。** 模型依赖增加冷启动、保存失败和后台成本验收项，不因此自动退回“只能索引”；若基础正文可用性不达标，原版独占正文方案不能通过。
- **代码建议归 Storage 的共享 provider 接入，再由 Memory/Workspace 分别适配业务。** 不放 Cockpit、不新增 Knowledge 母域，也不因为内部调用 LLM 就把整个 provider 归 inference。

## 2. 哪些操作使用模型

以下表示操作本身/其派生工作的调用，不等于实例此刻没有其他后台任务消耗。

| 操作 | 生成式 LLM/VLM | Embedding/其他模型 | 说明 |
| --- | --- | --- | --- |
| list/stat/read/download、文件名 glob | 不需要新的生成 | 通常不需要推理 | 读取现有状态；鉴权与存储仍须可用 |
| grep 精确内容匹配 | 不需要 | 本地匹配不需要模型 | 与语义搜索不同；后端查询仍可能有基础设施费用 |
| 读取已经生成的 L0/L1 | 不需要重新生成 | 不需要 | 摘要的生成成本在此前写入/维护发生 |
| 普通 Resource 默认写入/导入 | 摘要/目录聚合可能调用 VLM | 建立或更新向量 | 字节保存不由 LLM 创作，但服务会安排派生处理 |
| 普通文本 write 的 vectors_only | 该路径跳过语义生成 | 仍向量化 | 不是 store-only，也不是全局模型禁用开关 |
| find | 不做生成式意图分析 | query embedding；可选 rerank | 推荐一期默认语义查询入口，显式限定 source scope |
| search 的默认 list 模式 | 文本查询有意图分析/扩展 | embedding；可选 rerank | 无 session 也不能假定不调用规划模型 |
| 删除/移动 | 可能触发父目录摘要刷新 | 可能触发派生向量维护 | 不能统称所有文件操作都零 token |
| session commit/自动 Memory/Compile/Bot | 可能较多模型调用 | 依能力另有 embedding 等 | 一期不启用，不接管 OC 的业务记忆生成 |

依据：[固定版检索 API](https://github.com/volcengine/OpenViking/blob/v0.4.20/docs/en/api/06-retrieval.md)、[正文写入实现](https://github.com/volcengine/OpenViking/blob/v0.4.20/openviking/storage/content_write.py)、[文件操作与派生刷新](https://github.com/volcengine/OpenViking/blob/v0.4.20/openviking/service/fs_service.py)。`wait=false` 只是不等待，不是取消后台工作或节省其 token。

### 2.1 无 VLM 与无 embedding 不是一回事

[VLM 配置校验](https://github.com/volcengine/OpenViking/blob/v0.4.20/openviking_cli/utils/config/vlm_config.py)允许完全不配置 VLM；但[embedding 配置](https://github.com/volcengine/OpenViking/blob/v0.4.20/openviking_cli/utils/config/embedding_config.py)省略时自动选择本地 bge-small-zh-v1.5-f16，而不是关闭 embedding。

本地 embedder 在初始化时加载模型，缓存缺失时可能[自动下载 GGUF](https://github.com/volcengine/OpenViking/blob/v0.4.20/openviking/models/embedder/local_embedders.py)。生产须明确选择/预置模型、运行依赖与维度，不能把启动时隐式联网下载当作可靠离线能力。

文档中的“无 VLM 也生成内容概要”不能按完整语义能力理解。[固定版摘要实现](https://github.com/volcengine/OpenViking/blob/v0.4.20/openviking/storage/queuefs/semantic_processor.py)对普通文本无 VLM 时返回空摘要，目录概要返回未就绪占位；代码文件可直接抽取 AST skeleton。若要验证其目录语义优势，应启用合适的生成模型，而不是关闭之后还期待同等效果。

### 2.2 三种运行档

| 档位 | 配置方向 | 取舍 |
| --- | --- | --- |
| 零云端模型费用试验 | 无 VLM、预置本地 embedding、普通文本 vectors_only、scoped find/grep | 有本地算力消耗；缺少完整目录语义摘要；不是无模型存储模式 |
| 一期推荐评测档 | 固定 embedding＋一个适合中文/技术资料的摘要 LLM/VLM，默认 scoped find，rerank 暂不启用 | 可验证目录摘要/语义检索真实价值，模型调用较容易归因 |
| 全能力 Agent 档 | query planning、rerank、会话记忆、Compile/Bot 等 | 不属于当前一期目标，不应因镜像打包了就默认采用 |

普通文本摘要不必用最昂贵推理模型；只有需要图像理解时才要求对应视觉能力。模型可以本地或经批准的远端服务，不能未经样本测试就指定某个型号为最佳。

TaskContext 更新频繁，是本次新增的成本风险：每条续做追加、managed 交接重建若都走默认语义刷新，可能重复处理增长中的文件及目录。优先测试原生批写、受控发布点、普通文本 vectors_only 对热路径的影响；这都是待验证的配置/用法，不宣称已有“完全 store-only、只在任务结束生成摘要”开关，也不为省费降低任务记录持久性。

`search(mode="context")` 与默认 list 模式不同，查询扩展/重写可选；固定版 context 模式不支持 `target_uri`。一期按项目/来源限界的查询优先使用 `find`，不为了预组装 prompt 绕过 scope。已有 OC Agent 获得命中片段后生成最终回答，不要求 OpenViking 再生成一次同义回答。

### 2.3 成本与故障验收

费用按实际供应商分别核算：入库/更新/重建 embedding，摘要及父目录聚合输入/输出，查询 embedding，启用时的 query planner/rerank/解析，再加本地 CPU/GPU、内存、磁盘与网络。模型处理 token 与账单费用不是同一度量，本地模型也处理 token。

[operation telemetry](https://github.com/volcengine/OpenViking/blob/v0.4.20/openviking/telemetry/operation.py)区分 llm/embedding/rerank；[model metrics](https://github.com/volcengine/OpenViking/blob/v0.4.20/openviking/metrics/collectors/model_usage.py)按模型/供应商/类型统计。它们不是精确账单：后台未完成、响应丢失、缺 usage 或 SDK 内部重试都可能导致归因不完整。按公开指标接入 OC Usage，最终对账供应商，不直接读 provider 私有日志/数据库；不可把 input/output/total 再重复相加。

若作为唯一正文 provider，额外测试：模型完全不可达时冷启动、已存正文读取、新写、追加和恢复；磁盘正文与索引完成分别报告。`wait=false` 不是保证模型故障不影响保存的合同。方案通过这些门后才可迁移原文；这不改变上一轮“正文托管是候选”的判断。

## 3. 属于哪一层

**角色是“正文存储与语义检索 provider”，在业务模块之下的 Storage／外部数据服务责任层；运行时是独立服务。**

[ADR 0113](../adr/0113-storage-custody-root-central-desk-and-managed-hermes-home.md#L28-L35)给出的依赖层为：接入与呈现 → 协调与用例 → 领域 → Storage Custody。[当前设计](../design/60-data/storage.md)要求 Storage 不反向依赖业务。[ADR 0125](../adr/0125-brain-hands-resident-hermes-substrate-vertical-ownership.md#L27-L48)又要求 provider 跟随实际 owner，Ops 只装配。

不要将 OpenViking 的 L0/L1/L2 内容粒度当 OC 架构层，也不要拿设计目录编号或机器拓扑编号给它编一个 L4/L6。模型是它消费的下游能力；能调用 LLM 不等于它属于 Agent/Hands，也不等于其正文治理应归 inference router。

```mermaid
flowchart TD
UI["Cockpit / 既有 Agent"] --> App["OC Workspace / Memory 应用层与 Port"]
App --> Adapters["各 owner 的业务 Adapter"]
Adapters --> Client["Storage 公开入口：共享 Provider HTTP Client"]
Client --> OV["OpenViking 原版独立服务"]
OV --> Data["Provider 自有正文、索引与控制状态"]
OV --> Models["本地模型 或 经批准的模型端点/路由"]
Ops["Ops：选择部署、观测、恢复"] -.-> OV
```

这是提案依赖图，不是已部署拓扑；已迁范围正文仅存 provider，OC 不维持活跃 Markdown 镜像。Memory 可见性、Task 归档、Desk 策略、Project 晋升规则仍由业务 owner 解释。

## 4. 代码最终建议放哪里

**明确建议：共享接入与部署归 storage 下新增的 providers/openviking 子目录，业务适配各归 Memory 与 Workspace。** 以下新增名称均为提案，尚未创建；现有路径只作落位锚点，不意味着已有实现。

| 内容 | 落位建议 | 边界 |
| --- | --- | --- |
| 共享 provider client、DTO、错误 | 在 [storage](../../storage/README.md) 下新增 providers/openviking 子目录，内部按 client/types/errors 拆分 | 只处理公开 HTTP、凭据注入、超时、冲突/未知结果与原生资源能力；不 import oc_app，不拼业务 scope |
| 部署与上游配置 | 同一 providers/openviking 子目录内放 runtime/compose 声明、非敏感配置模板、版本 pin 和 operations 恢复说明 | 原版镜像＋digest，不 fork，不复制 provider 服务源码；只引用 secret，不保存密钥 |
| Storage 公共出口 | 在 [storage/api.py](../../storage/api.py) 与 [现有包出口](../../storage/__init__.py#L1)提供窄公共 factory/capability | consumer 不越过公开边界 import 内部 client；冷装配不联网、不加载模型、不扫描正文 |
| Memory 长期正文适配 | 在 [Memory 现有 adapter](../../oc_app/modules/memory/adapters/markdown_repository.py)所在目录新增 OpenViking adapter | 实现现有 [DocumentRepository](../../oc_app/modules/memory/application/ports.py#L6-L10)，业务 ref/scope、去重追加和策略留 owner |
| TaskContext 适配 | 在 [Memory TaskContext adapter](../../oc_app/modules/memory/adapters/task_context.py)所在目录新增相应实现 | Work 的交接/归档政策不下沉；不漏掉任务记录这一条存储消费链 |
| Desk 适配 | 在 [Desk 现有 adapter](../../oc_app/modules/desk/adapters/desk.py)所在目录新增 OpenViking adapter | 使用已有 [DeskRepository/Factory Port](../../oc_app/modules/desk/application/ports.py)，不是从零发明 Port；Project 的 Desk 目标消费也须同步适配 |
| 装配 | [oc_app/bootstrap/storage.py](../../oc_app/bootstrap/storage.py)及 [oc_app/bootstrap/services.py](../../oc_app/bootstrap/services.py) | 统一配置/生命周期、注入两类 adapter；数据切换必须显式迁移/激活，不按缺文件自动 fallback |
| Provider 数据与部署投影 | [Storage layout](../../storage/core/layout.yaml)、[core 环境](../../ops/environments/core.yaml) | 增加 provider-native custody 与 owner fragment 选择；正文不是 derived cache，不混入 OC SQLite，不手改生成 stack |
| 验证 | 共享 provider 协议测试跟随新 provider；owner 合同在 [oc_app/tests](../../oc_app/tests) | 文件字节、追加并发、TaskContext、权限、模型故障、恢复与费用；现有本地测试通过不算远端合同通过 |

虽然它同时被 Memory 和 Workspace 消费，当前需求仍在 OC App 业务体系内，而且已有专门 Storage 责任层。没有必要为第三方产品名另开一级目录，也不把“多个模块消费”直接当成满足跨产品 Substrate 准入。

不选以下落位：

- **整个 provider 放 Memory 私有目录：**会让 Workspace 借道 Memory 使用共享正文后端，误混两个业务 owner。
- **放 Cockpit 或 Panel：**把数据服务和模型密钥放进呈现层，也妨碍后台 Agent 复用。
- **放通用 oc_app/platform：**[ADR 0125](../adr/0125-brain-hands-resident-hermes-substrate-vertical-ownership.md#L75-L81)要求 provider connector 归实际 consumer adapter 或 owner-local SDK。
- **新增顶层 openviking/services：**用供应商名或“常驻”代替 ownership，与现有垂直分层相悖。
- **整个归 substrate/inference：**正文托管/检索不是模型路由；只有下游模型服务/路由这部分属于 inference 能力。

### 4.1 模型连接怎么放

OpenViking 服务端使用自己的上游配置声明 embedding/VLM 等，OC 业务 adapter 只需 provider 地址和最小权限凭据；不要在 Memory 和 Desk 各配置一套模型，也不要让 OpenViking 回调 OC Assistant 来生成摘要。

仓库已有 [inference router 声明](../../substrate/inference/router/runtime.yaml)。可以复用其经批准且经过协议验证的模型端点，但当前声明只证明有模型路由服务，**不能据此声称支持 embedding、rerank、图像输入或对应批处理**。chat/completions 可用不等于 embeddings 可用；能力不匹配时由 OV 直连专用批准端点，避免新增无必要网关。

若只有 OpenViking 用一个本地 embedder，让它按上游原生方式运行即可；将来被多个产品复用的本地推理服务，再按现有 inference 责任管理。模型选择、维度、依赖、预算、数据出网与启动行为均须显式，不在运行时隐式拉模型或默默切到云服务。

## 5. 最终建议

第一期用“固定 embedding＋一个合适的摘要模型＋scoped find”评测真实目录语义收益，同时保留“本地 embedding、无 VLM”的低费用对照。默认不启用 query planner、rerank、VikingBot、自动记忆、Compile 与额外回答生成；不是承诺所有 OpenViking API 在此配置下都无模型调用。

重点验证 TaskContext 高频写的派生消耗，以及模型故障是否影响正文读写；不为成本控制牺牲执行记录。若通过，按上述 Storage provider＋业务 adapter 落位，不永久保留 OC Markdown 双写；若必须重造存储或模型编排才能满足要求，换 provider，而非继续加厚。
