---
doc: research
title: "Desk 命名与 Memory/Desk 共享正文存储设计"
last_reconciled: "2026-09-17"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# Desk 命名与共享正文存储设计

> ⚠️ 历史调研档：本文保留命名与存储方案形成过程，不作为当前业务合同。

> 讨论中的推荐，不是已批准实施的 ADR。延续[正文托管研究](cockpit-knowledge-providers-2026-09-17.md#L272)与[模型和落位研究](openviking-model-cost-and-placement-2026-09-17.md)。用户当前讨论：将 Desk 的代码模块名从 workspace 改成 desk；一期 Memory＋Desk 同一大目录树/物理存储，业务、MCP、Cockpit 分开；Notebook 第二期。

## 1. 推荐结论

- **建议改名，但只改 Desk-owned 的 workspace。** 产品概念、模块名和已有公开 Desk 接口对齐；项目开发/执行 workspace 不动。
- **建议共用正文托管根与 provider 实例，树内保留领域分支。** Memory 不是 Desk 的子功能，Desk 也不是 Memory 的附件实现；共享物理存储不等于合并业务、权限或接口。
- **Memory、Desk、Notebook 是三个并列逻辑概念，不是上下依赖的三层。** 工作记录/长期知识、通用材料/文件、人维护的笔记库侧重点不同；一种业务正文只能有一个正常读写真源。
- **一期设计覆盖 Desk＋Memory（长期及 TaskContext），Notebook 不搬。** 将来 Notebook 是否共享同一个 provider，不能仅因图上并列而预先批准迁移 Obsidian Vault。

## 2. Workspace 改名的精确边界

现有[DeskApplication](../../oc_app/modules/desk/application/service.py#L1-L48)实际提供 Desk CRUD 与一项 Storage health 读取；[端口](../../oc_app/modules/desk/application/ports.py#L4-L16)已经叫 DeskRepository/Factory。[Contexture Role](../../oc_app/capabilities/desk/role.py#L81-L89)公开名为 desk，[HTTP 路由](../../oc_app/http_api/routes.py#L158-L166)也是 /v1/desk 系列。内部 Workspace 名称已在 P1 迁为 Desk，下表保留迁移前后对照。

| 应统一 | 必须保留 |
| --- | --- |
| 当前 Workspace 模块目录与 capability 目录中专门承载 Desk 的部分，目标名 desk | ProjectWorkspace、WorkspaceInstance、机器开发根、执行 cwd |
| WorkspaceApplication/API/Actor → DeskApplication/API/Actor | Project 的 workspace_ref、workspace URI 与实例绑定 |
| 注入字段 workspace_api → desk_api，对应 import/export、架构 owner/fact | project_workspace_api 与项目/执行 Workspace API |
| Desk-owned 架构声明、合同/测试、由源声明重生成的清单 | VS Code workspace、Docker工作目录、第三方配置中的 workspace |

[ProjectWorkspace 模型](../../oc_app/modules/project/domain/workspace.py#L11-L106)管理机器上的开发根，不能搜索 workspace 后全局替换。既有 desk URI、MCP desk 工具名和 HTTP 地址保持，预期无需为内部改名新增一套业务路由；但仍要核查发布的 Python/声明合同是否有仓外 consumer，必要兼容只做限期转发，不双实现。

`storage_health()` 不属于 Desk 核心职责。改名切片应盘点已有健康门面，将其委托/移到合适的 Storage health 边界并保留原 HTTP 合同；不要为了一个方法再造通用服务平台，也不要将改名悄悄扩大成大规模 Ops 重构。

这适合先做**独立、无数据搬迁的命名切片**。通过 Desk/MCP/HTTP/依赖装配与架构合同检查后，再开展 provider 和数据切换，便于隔离回归与回退。

## 3. “目录彻底统一”具体统一什么

当前 [layout](../../storage/core/layout.yaml#L81-L178)已将 Desk 和 Memory 放在同一个 OC_STORAGE_ROOT/durable Git 树内，但它们分散在 Desk、global、project/task 等子树。这不等于当前只有一套领域读写流程。

拟议统一分为三个层次：

1. **托管根与部署统一：**同一 OpenViking 实例及受管数据卷管理一期正文、派生索引与内部运行状态。共享 client、版本、模型配置、运维 owner。
2. **内容命名空间统一：**在该服务允许的资源根下采用统一路径约定，Desk 和 Memory 作为不同分支，不再各自依赖 OC 正文文件树。
3. **业务仍独立：**保留原业务 ref、MCP/HTTP/页面、授权与生命周期；物理文件路径只在 provider 内部解释。一个卷不承诺其内部所有组件真的用同一种磁盘格式。

### 3.1 推荐树形约定

下面只是正文 namespace 的概念组织，不是本地文件路径承诺、不是新增顶级目录，也不是已存在的 OpenViking API：

- **content：**内部共同容器名，不新增业务 Module/Role，也不需要发明公共 content URI 协议。
- **content → desk：**Desk 材料树。当前中央 founder Desk 一棵树，包含其中既有的 Project Desk 文档目标；不凭空生成多租户 Desk。
- **content → memory：**Memory 文本树；其下 global 保存现有全局 Memory，projects／项目标识保存项目级 Memory 与 tasks／任务标识／context。
- **content → notebook：**仅表达未来可扩展的业务命名，不在一期创建数据或迁入外部 Vault。

这样 domain-first 容易理解，不将所有正文混在无 owner 的公共文件池；模块分支是结构约定，**不是访问控制机制**。外部继续使用既有 desk、memory、notebook 业务引用，内部做确定性映射，不增加一套业务对象注册平台。

OpenViking 原生 URI 只有其支持的 namespace，不能直接假造 viking://content。一个 OC deployment 的授权边界可对应一个 OV account；content 只能作为合法 Resource root 下面的子树名，例如 shared resources 下的 content。此映射是候选，不代表 shared 根自动安全。

**安全先于外观上的同一个根：**若 shared Resource ACL 与目录摘要不能验证严格隔离，应在同一实例/物理数据卷中分别使用 owner-private 与 shared Resource 根，再在逻辑上统一。宁可 provider 内有受保护的多个资源根，也不能为了“树看起来整齐”扩大权限或恢复时把私有数据公开。

### 3.2 统一后不能丢的边界

- **权限：**Desk 当前 founder-only；Memory global 在其应用授权层放行给通过外层认证的调用者，project 则校验 allowed_projects。不能把 Memory 全改成 founder 私有，也不能把 Desk 放成全员共享。最终权限矩阵由 OC owner 决定，再映射到 provider。
- **摘要：**父目录摘要可能汇总受限子文件，即使最后过滤文件命中也可能泄漏。不能对共同 content 根开放跨权限语义摘要/检索。只暴露通过验证的授权分支，必要时物理根隔离；是否能用上游原生配置阻止不安全聚合必须验证，不能编造“禁用全局摘要”的现成开关。
- **业务写入：**Desk 的自由文件写入不能写到 Memory managed Task 文档；Memory 追加接口不能操作 Desk 回收站。任何路径跳转、跨 namespace move、清理操作都必须被 owner 边界限制。
- **跨域不是普通移动：**一份 Desk 材料提炼成 Memory、Task 结果晋升为 Project 文档，应走显式业务动作与来源记录；不是跨目录 mv 就自动获得新的信任级别。
- **单一真源：**引用和派生摘要可多处出现，但同一正式正文不可在 Desk/Memory 各自独立编辑一份。若产生真正独立的摘要/笔记，应有独立身份与来源，不伪装为原件。
- **运维：**可以共用备份编排与存储容量，但要保留分支清单、授权状态、恢复顺序和业务复核。一个卷加大共同故障/误删影响面，不能承诺一次导出就等于一致性备份。

目录改动不涉及 ProjectWorkspace 原生代码仓、Hermes 私有 Home/native Memory、Notebook Vault、OC SQL 和业务控制状态。Provider 自己的队列/认证/索引由它自管；OC 只登记 volume/custody，不靠其内部 RAGFS 目录布局实现业务 API。

## 4. Memory、Desk、Notebook 的最终职责

| 逻辑概念 | 重点 | 上层接口 | 是否必须同物理后端 |
| --- | --- | --- | --- |
| Memory | OC 长期知识与 Task 执行材料；内部继续区分 curated/working/archived | Memory/Work 相关 MCP、空间－记忆 | 一期与 Desk 共用 provider 是候选目标 |
| Desk | 通用材料/文件、收件与交付，及已选择 Desk 目标的项目文档 | Desk MCP、知识－文件 | 一期与 Memory 共用 provider 是候选目标 |
| Notebook | 人持续编辑与链接整理的笔记，Obsidian 工作方式 | Notebook MCP、知识－笔记 | 第二期另定；逻辑统一不强迫物理迁移 |

三者不是按“临时→长期→更长期”线性晋级，也不是同一文件的三个别名。Memory 中的任务记录可能短期且低信任，Desk 文件也可能长期保存；Notebook 人写的观点不自动成为 OC 执行真相。区别是 owner、用途、写入规则和可信度，不是文件扩展名或所在菜单。

## 5. 代码和实施顺序

最终建议沿用[共享 provider 落位](openviking-model-cost-and-placement-2026-09-17.md#L91)，但将未来业务名称明确改为 **Desk＋Memory**：

- storage 下拟议 providers/openviking 子目录：共享机械 HTTP client、部署、非敏感配置、版本与恢复说明；对 consumer 只给 Storage 公开入口。
- oc_app/modules 下目标 desk 模块：从当前 Workspace 的 Desk 部分改名，包含自身 application/domain/adapter；capability 目录也只改 Desk 部分。
- Memory 模块：保留独立 application/domain/adapter，覆盖长期 Memory 与 TaskContext；不把 Desk client 放进 Memory 私有实现。
- Notebook 保持当前接口和外部 Vault，第二期单独评估 adapter。
- Ops 选择 owner-local fragment；架构 facts/contracts 和生成器随改名更新，不手工维护第二套生成清单。

**建议切片顺序：**

1. **命名对齐：**限定 Desk-owned workspace 符号改名，保留 wire API 与数据位置；测试所有公开 desk 入口及装配。
2. **目标合同：**以短 ADR/设计确认共享 namespace、ACL/摘要边界、single-writer/条件写、Desk 附件/回收、TaskContext 与恢复要求；不将研究稿直接当接受决策。
3. **隔离验证：**原版 OpenViking 模型/费用、基础读写/并发、跨域越权、父摘要、源故障、备份恢复；小样本文本成功不等于一期全范围通过。
4. **一次数据切换：**若验证通过，直接从现有正文源迁入最终 provider namespace；不要先为了目录好看移动一遍本地 Markdown，然后再迁 provider。迁前盘点、停写批准、hash/ref/权限对账、单一新读写源、只读旧快照回退、观察后退役旧路径。

推荐的方向是：**命名统一、托管统一，语义与授权不合并；一期 Desk＋Memory，二期 Notebook。** 实施前仍需明确确认与通过正文托管验收，本轮仅新增此研究记录。
