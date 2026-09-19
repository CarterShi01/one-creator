---
doc: brief
title: "OC 托管正文统一到 OpenViking：备份等价优先执行计划"
status: implementation
last_reconciled: "2026-09-18"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# OC 托管正文统一到 OpenViking：备份等价优先执行计划

用户批准 Project notes/resources、Goal Context 统一后端，并要求整个 session 的存储变动不得丢失既有统一备份能力。
本计划覆盖已迁 Desk/Memory/Task 正文的备份缺口，不仅覆盖这次新增的三类正文。
代码基线为 d7fa922a；工作区包含本 session 和其他任务的并行变动，不重置、不批量覆盖、不自动提交或部署。

## 1. 继承合同与范围

继承 [统一存储执行计划 P1/O1](oc-owned-storage-execution-plan.md)、
[Ops recovery 合同](../../ops/recovery/README.md)、
[既有最终验收](../evidence/oc-owned-storage-final-status-2026-09-10.md)。
历史验收不是本轮 PASS；本轮须重跑受影响的原有能力。

- owner 导出真实材料，Ops 沿用 GPG AES256、独立私有 Git、file/显式 pinned SSH、create-only ref。
- 独立取回、密文/明文 hash、可信 manifest、解密级 owner verify、空目标 restore 分阶段留回执。
- 不以 `/ready`、binding active、hash 自洽或本地包存在代替恢复；必须有恢复后的业务字段/正文探针。
- 停写窗口由操作员批准并停止全部写者；各 owner 独立时点，不声称全系统事务快照。
- 保留 SQL、Notebook、旧文件恢复、原生 Project Git、外部 Provider 既有边界；不读私有 provider 文件。
- 不删除旧数据、不双写、不自动 fallback、不清未决操作、不重放消息或外部业务副作用。

## 2. 起始缺口与当前增量

起始缺口是 OpenViking 正文未接入 Ops owner recovery，Project notes/resources 与 Goal 仍在本地；
**2026-09-18 本轮增量已覆盖这些旧结论**：自动化 OC 配置子树恢复已实现并本地验证，三类正文现已唯一走 OV。
旧 durable Git/snapshot 仍不包含远端正文；不能据本地验证声明完整 Provider 灾备或生产迁移完成。
FileStore 继续服务 Notebook、恢复和 OpenViking 本地协调，不能因正文迁移而删除。

## 3. 分阶段执行

| 阶段 | 实现范围 | 退出条件 | 当前状态 |
| --- | --- | --- | --- |
| B0 | 对照 P1/O1、当前 owner recipes、Provider 公共 API | 明确旧/新材料与限制，不把旧 Git 包算作远端备份 | 完成 / 本地核验 |
| B1 | OpenViking 受控 export/import、包校验、owner backup/verify/restore | 包含原始字节、空目录、Desk trash/owner metadata；损坏或漏项失败 | 完成 / local-tested |
| B2 | 新 owner recipe 接入既有 Ops recovery | 真实 GPG→私有 Git→clone→解密→隔离远端恢复；原 OC/Notebook/file/SSH 合同不降级 | 完成 / local-tested |
| C1 | Project notes/resources、Goal Context 远端路由与冷装配 | refs/权限/CAS/归档保持；无本地正文 fallback | 完成 / local-tested |
| C2 | 七类旧源离线 copy、Catalog 与数据集清单 | 原路径 recovery-only；源只读；超限/冲突/不明内部数据阻断 | 完成 / local-tested |
| V1 | fake、固定原版、原有恢复/业务/架构回归 | 独立证据记录，失败不隐藏或改成 skip | 定向验证完成；full 被独立 Account HTTP 401 阻塞 |
| D1 | 运维文档、覆盖矩阵、生产顺序 | 代码验收与生产启用分开，不声明未执行的生产通过 | 完成；证据与剩余门明确记录 |

## 4. 新增正文映射

| owner | 旧 Catalog ID | 唯一远端目标（相对配置 root） | 保留合同 |
| --- | --- | --- | --- |
| Project | `project.notes` | `content/projects/{slug}/notes` | 项目授权、归档只读、project ref、文本 CAS |
| Project | `project.resources` | `content/projects/{slug}/resources` | 原字节迁移；现有 Context API 仍是文本，不假称新增附件 API |
| Goal | `goal.context` | `content/goals/{slug}/context` | Goal 授权、终态只读、goal ref、文本 CAS/append |

原 Desk/Memory/Task namespace 不变；Project 六文种的 `project-git` 政策保持 native resolve，Notebook 不迁。
现有 API 不扩大类型/尺寸范围；迁移器按原 bytes 复制附件，8 MiB 以上文件明确 blocked，不能截断或回退本地。
三个旧地址保留，不从 Catalog 删除；禁止普通 runtime 读取。迁移 allowlist 已从四类扩到七类，禁止枚举 Notebook/native workspace。
七个 recovery-only ID 为 `desk.files`、`memory.global`、`project.memory`、`memory.task-context`、
`project.notes`、`project.resources`、`goal.context`；全部 `normal_read=false`，不是本地 fallback。

## 5. 备份恢复实施合同

### 5.1 复用而非平行系统

- Provider owner 提供独立受信任 recipe/CLI，Ops 只按显式 handler 选择，禁止动态执行配置中的程序。
- 已实现 [recovery.py](../../storage/providers/openviking/recovery.py) owner 与 [pack.py](../../storage/providers/openviking/pack.py)；静态 handler/job 为 `openviking-content`。
- [recipe](../../storage/providers/openviking/recovery.json) 声明在现有 [core.deployment.required_projects](../../ops/environments/core.yaml) 的 `openviking` 项下，**不在 generated core stack 新增重复 unit**。
- 现有 `oc-owned` / `notebook-dr` sources schema、CLI 参数、bundle v1 和恢复路径保持兼容。
- 旧 OC bundle v1、SQL 与 Notebook 备份仍有效；旧本地正文只恢复到离线 source staging，必须显式 reimport 到 OV 才能供当前应用使用，不恢复旧本地运行后端。
- 新 owner sources 声明固定 source/isolated-target 配置定位与容量限额；敏感配置文件必须私密、单链接、no-follow。
- 已提供 [sources](../../storage/providers/openviking/recovery-sources.example.json) 与 [Ops config](../../storage/providers/openviking/recovery-config.example.json)；仅假定位，必须合并保留既有 jobs，不视为生产配置。
- plan 只读配置形状，不联网、读密钥或枚举数据；verify 可在源服务及数据完全丢失时完成。
- 加密、发布、SSH pin、identity/compatibility approval、累计超时和回执继续由既有 Ops 实现承担。

### 5.2 保存什么

使用固定 v0.4.20 公开 OVPack subtree export/import，导出整个 OC 专属配置 root，不取得其他账户/用户管理范围。
采用主 OVPack + 补充 OVPack + raw companion 材料的联合覆盖：上游过滤的 `tasks` / `_system`
目录使用补充包；同名保留文件及 `.oc-meta` 下保留目录使用 raw 材料。备份阶段真实发现上游
`tasks` 漏导出后已修复覆盖，**不是移除测试或把漏项改成 skip**。
全部源字节、空目录、Desk metadata/trash 的 union 与导出前后公开盘点一致，verify 重验材料与 hash；
私有 envelope 锚定包/材料 SHA256、来源身份摘要、代码/包版本及覆盖范围。
对 `.relations.json` 额外执行公开 stat 探测；存在即明确拒绝不支持的 authority，不因公开 list 隐藏而漏备份。
`.abstract.md` / `.overview.md` 是 provider 保留的生成 sidecars，包内仍验证完整性，恢复后可重建；
不纳入源 authority 字节相等承诺，不把生成摘要当用户原文。
默认不导出 dense vectors；它们属于可重建派生数据，恢复后验证公开语义检索可用；不称语义质量验收。
显式记录 provider auth/API key、模型配置、watch/queue 等不在 OVPack 内；凭据独立安全恢复，不能误称全 Provider Home 备份。
本地 coordination 在停写且无 pending 时核验身份与状态；旧 binding 只作证据，恢复目标必须重新绑定，不复活旧锁或清掉 unknown。

### 5.3 恢复安全

- 只向不同 endpoint 导入，目标 root 与源保持同名叶节点；目标远端 root 必须不存在，采用 `on_conflict=fail`，不用 overwrite/skip。
- 灾后目标可以单独重定位：私有 destination 声明与精确 SHA256 审批绑定可信 manifest、原来源身份、旧/新目标；
原 sources/publication 不改，旧目标与旧 key 可以丢失。未审批不读取 API key、不连接远端；步骤见
[Ops 重定位合同](../../ops/recovery/README.md#openviking-灾后恢复目标重定位)。
- 本地恢复目标必须不存在、父目录私密，且不与 live/state/bundle 重叠；首次远端 import 前落盘 `PENDING`。
- 任一步失败保留本地材料/状态与远端部分结果，不自动删除或重试；全部公开 readback 成功前不写 active binding。
- verify/restore 以 hash 锚定的私有 envelope 为来源证据，不要求源服务、源数据或源 API key 尚存；仍需备份解密凭据和显式目标凭据，不复用旧 active binding。
- 包先本地完整验证再上传；拒绝 zip traversal、重复成员、symlink、特殊文件、缺失/多余成员、大小/hash/manifest 不符、超限和未知格式。
- 恢复后重新通过公开 API 导出/核对正文与目录，并验证 Desk trash 可恢复、Memory/Task/Project/Goal 引用可读。
- 所有成功声明必须分清本地包校验、密文取回、解密校验、真实远端恢复、业务探针；不得只恢复一个 pack 文件就声称业务可恢复。

## 6. 必测矩阵

| 层 | 必测内容 |
| --- | --- |
| 包/HTTP | 大小边界、超限、截断、重定向拒绝、错误 envelope、无密钥日志、畸形/篡改 ZIP、隐藏 metadata 与二进制保真 |
| owner recovery | missing/unknown coordination 阻断；只读备份；源漂移；离线 verify；源丢失仍可恢复；非空/交叠目标拒绝；部分写失败不激活 |
| Ops 不回归 | 旧 OC SQL/tree/Notebook recipes；manifest 身份与 compatibility approval；GPG、file Git、pinned SSH；只发布密文、create-only ref、错误密钥和远端篡改失败 |
| 业务 | Goal active/terminal、Project 授权/归档、CAS、append、目录/ref 保持、无本地写；Notebook/Project Git 不变 |
| 迁移 | 七来源、空目录、附件原 bytes、续传/冲突、硬链接/symlink/hidden 状态/超限拒绝、旧源不变 |
| 真实 Provider | 固定 digest 服务，独立源目标；export→加密发布→取回→import→正文/trash/查询探针；loopback 模型零付费，非模型质量证明 |
| 综合 | 原 storage/ops recovery suites、content suites、schema/catalog、domain/contracts/architecture、文档链接、AST/diff checks；尽可能运行原统一 full 入口 |

测试全部串行执行终端，子代理只做独立文件编辑或只读审查；长批次运行期间冻结源码，不拿漂移后的测试当最终证据。
既有 E2E schema、Account/Notifications registry/SQL 漂移若阻碍完整入口，应明确修复本轮相关项，其他项记录具体失败，不伪报全绿。

## 7. 生产放行顺序（本轮不执行）

1. 操作员确认实际来源、全写者、容量、受限 Provider 凭据、独立加密备份目的地及恢复配置。
2. 批准停写并排空；原格式 backup→独立取回/解密→空目标恢复→字段/正文检查。
3. 七来源 metadata plan；blocked 必须逐项处置，旧源冻结不删除。
4. create-only copy→逐字节 hash/ref 校验；完整性、目标 ACL、配置与恢复能力核验。
5. 新格式 backup→真实取回/解密→独立 OpenViking 恢复→所有 owner 业务探针；任何一步失败不得启用新主。
6. 定向启用应用/调度，观察，再做新写入后的备份恢复演练；不回退旧本地 writer、不自动 resume、无数据清理授权。

## 8. 实施进度

- B0/B1/B2/C1/C2 与 V1 定向验证、D1 已收口；V1 full 有明确独立阻塞，不能将阶段完成写成全仓 PASS。
- 下列为实施期间真实运行结果，独立批次不合并成一次全量通过；后续 full 的确切状态见证据。
- 生产配置/keys、真实数据迁移、部署、删除、commit/push 均未执行；完整 Provider Home、auth、模型、watch/queue 灾备仍不在自动化 OC 子树恢复承诺内。

### 2026-09-18 后续增量验证（保留早期记录）

| 已完成批次 | 结果与边界 |
| --- | --- |
| combined | **208 PASS / 126.344s**：provider 48 + operations 43 + pack 26 + recovery 55 + business 16 + managed 8 + search 7 + retirement 5 |
| 固定原版真实服务 | **4 unittest PASS / 241.453s**：双服务 Ops 源丢失 backup/restore 304 checks（Project/Goal owner 路由、binary、trash、保留名称 raw）；七来源迁移；原 content 14 scenarios + HTTP 5 |
| 既有 Ops / final recovery / owned backup | **37 PASS / 102.492s**；**10 PASS / 78.681s**；**40 PASS / 19.314s** |
| ObjectDB / SSH | **6 PASS**；**13 PASS / 46.132s**，netns loopback 与临时 AsyncSSH 测试依赖，不是生产 SSH 认证 |
| dispatcher / FileStore / final files | **12 / 27 / 7 PASS** |
| layout / schema / harness | **43 / 12 / 5 PASS** |
| boundary / domain / contracts | **579 sources / 57 exceptions**；**19×4**；**293/150/20/18**，均 PASS |

真实服务模型仅 loopback 协议夹具，无付费 tokens、无语义质量或生产 ACL 声明。
后续已完成 generator/check、registry32/52表覆盖、历史SQL兼容修复与完整SQL26回归；原full运行96/108通过后停在第97项，
补齐该Account夹具的OV配置后仍因匿名密码重置路由401（预期202）失败。后续8组独立全通过，不合称full通过。
最终新增目标重定位：pack/recovery91、dispatcher23通过；原版默认/换机灾备2例通过（305/340检查），
原Ops37/final10/SSH13再次通过。详见[本轮证据](../evidence/openviking-content-backup-parity-2026-09-18.md)。
完整architecture最终扫描 PASS（20模块、8依赖边、0遗留路径）；
E2E schema/frontend旧门未重新声明通过。9/10、9/17和早期9/18证据保留，本增量不重写历史结果。
