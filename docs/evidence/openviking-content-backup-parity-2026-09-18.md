---
doc: evidence
title: "OC 正文统一与既有灾备能力对齐：2026-09-18"
status: local-verified
last_reconciled: "2026-09-18"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# OC 正文统一与既有灾备能力对齐

依据用户明确批准的[执行计划](../briefs/openviking-content-backup-parity-execution-plan.md)，
本轮把 Project notes/resources、Goal Context 接入唯一 OpenViking 正文，并补齐本 session 已迁 Desk/Memory/Task 的统一备份缺口。
代码基线 d7fa922a；未修改真实数据、凭据、生产服务或备份远端，未部署、未 commit/push。
本地功能与定向灾备已验证；原 full 验收遇到独立 Account HTTP 路由阻塞，**不声明全仓/full PASS**。

## 1. 现行覆盖与旧能力

| 数据 | 当前主存储 | 恢复路径 |
| --- | --- | --- |
| Desk、Project Desk 六文种 | OV `content/desk` | 新 `openviking-content` owner；含原文、二进制、空目录、trash/metadata |
| Global/Project Memory、Task Context | OV `content/memory` | 同一 owner；Task 被上游过滤的子树用补充材料完整保留 |
| Project notes/resources | OV 项目分支下的 notes、resources 集合 | 同一 owner；原字节附件保留，现有 Context API 仍为文本 |
| Goal Context | OV `content/goals/{slug}/context` | 同一 owner；Goal 授权、终态只读、refs/CAS 保持 |
| OC SQL | 既有 `oc.object-db` | 原 OC bundle/SQLite backup；迁移定义和 checksum 不改 |
| Notebook/native 文件 | 原 Vault/Git/各自 owner | 原 `notebook-dr` / 显式文件 sources 合同保留 |
| 七个旧本地正文地址 | recovery-only，正常读取禁止 | 原包可恢复至离线 staging，再显式 reimport；不恢复旧 writer |

统一入口仍为 [Ops recovery](../../ops/recovery/README.md)：owner 导出→GPG→私有 file/pinned SSH Git→独立取回→解密/owner verify→隔离 restore。
不新增加密或发布机制；OV recipe 位于既有独立 required project，不重复编入 core Compose。
模板：[sources](../../storage/providers/openviking/recovery-sources.example.json)、[Ops config](../../storage/providers/openviking/recovery-config.example.json)。
模板只有 OV job，实际配置须合并保留已有 SQL/Notebook 等 jobs，不可覆盖导致退保。

## 2. 真实恢复发现的问题与修复

- 原版 v0.4.20 的公开 ls/tree/OVPack 会过滤 `tasks` / `_system`，即使 `show_all_hidden=true`。
真实 Task 仍可 stat/read，却从整树备份消失；现在每个目录显式 stat 探测这些保留名称。
- 可独立导出的保留子树有补充 OVPack；同名普通文件、隐藏 owner metadata 下保留子树用 raw companion。
全部包/raw 的集合、哈希、条目与容量统一计入 manifest；普通文件遗漏不能靠补充包“豁免”。
- `.relations.json` 存在时明确阻断，因为上游 export 不覆盖它；没有 silent skip。
Provider 保留的摘要侧文件仍在 ZIP 校验与预算内，但允许派生重建，不作原文字节相等承诺。
- 恢复必须是另一个 endpoint、同叶名且不存在的 root，先落盘 `PENDING`；任何失败保留未激活现场。
全部公开导出/逐字节读回后才写新 coordination binding，无 overwrite、无自动重试、无源 key 依赖。
- 合法高可压缩内容、回收站中含 Provider URI 的正文按 opaque bytes 保留；预算用实际流式解压总量，不以内容字符串或压缩比拒绝正常数据。
- 备份时预填的恢复服务器不再成为灾后硬依赖：新增独立私有目标声明与两步精确审批，绑定可信 manifest、
原来源身份、原目标和新目标。原 sources、公钥 pin/发布证据、解密 key_ref 不变，不能借换机修改来源。
未审批仅返回挑战和留回执，不读取 API key或取回远端包；批准后 owner再次验证，保留同叶名/空目标/不重试约束。
步骤与非敏感模板见 [Ops 重定位](../../ops/recovery/README.md#openviking-灾后恢复目标重定位)。

## 3. 已执行验证

下列是独立运行，不能相加冒充一次测试。

| 层级 | 本轮结果 |
| --- | --- |
| 联合内容合同 | 208 tests PASS / 126.344s；原 provider、七源 operations、pack/recovery、Desk/Memory/Project/Goal、search、retirement |
| pack/recovery 最后字节保真修正 | 81 tests PASS / 10.857s |
| 固定原版 v0.4.20 | 4 unittest PASS / 241.453s：灾备304 checks、七源迁移、内容14场景、HTTP/search5场景 |
| 原版灾备 | 两实例、真实 GPG/file Git、源容器/目录/key 丢失、再取回/解密/恢复；Task、Project/Goal owner、raw附件、空目录与trash，源连接尝试0 |
| 原 Ops / 最终恢复审查 | 37 / 10 tests PASS；错误key、篡改、身份漂移、quota、断开/超时、回执失败继续保留原反例 |
| 原 OC backup / ObjectDB | 40 / 6 tests PASS；SQL业务字段、引用、权限/模式、trash、空目录、未知数据恢复 |
| 原 pinned SSH | 13 tests PASS / 46.132s，后续尾组复验13 PASS /44.068s；真实 loopback-only netns，不是生产远端 |
| 业务及文件 | Project/Goal/Context/Promotion PASS；FileStore27、final files7 PASS；Notebook原生边界不变 |
| Registry | 32 tests PASS /27.643s；补齐三张 Account recovery 与 Notifications 表，精确覆盖52张 owner表 |
| SQL旧版兼容 | Relational26 PASS /138.955s；TeamUsage22 PASS /64.091s；历史升级/认证工厂2 PASS；Python3.12.14正向、3.11.16拒绝 PASS |
| 声明/静态 | layout43、schema12、harness5、dispatcher12 PASS；boundary579/57、domain19×4、contracts293/150/20/18 PASS |
| 运维 | Ops生成6产物/check、deployment plan、host cron PASS；startup catalog33 PASS（临时index，真实index不动） |

### 最终目标重定位增量复验

以下晚于上表，不将不同源码版本的独立批次相加。

| 批次 | 实际结果 |
| --- | --- |
| pack/recovery | **91 PASS /19.311s**（pack26 + recovery65），包含目标漂移、错误审批、旧 key 丢失与CLI限制 |
| Ops dispatcher/CLI | **23 PASS /1.336s**，包含两步挑战、目标冻结、原身份不变、旧 handler 参数保持 |
| 原版真实默认恢复 | **305检查 /19阶段 /0错误**，源服务/目录/key丢失后恢复，源端连接0 |
| 原版真实换机恢复 | **340检查 /22阶段 /0错误**，旧目标为连接陷阱、旧key删除；拒绝未审批后使用原run精确审批，源端及旧目标连接均0 |
| 上述原版两例 | **2 unittest PASS /201.721s**；真实GPG/file Git、全部owner字节/ref/trash和scoped查询回读 |
| 既有Ops/final审查/SSH复验 | **37 PASS /117.063s**；**10 PASS /83.601s**；**13 PASS /55.256s**（loopback netns） |
| 完整backend architecture | **PASS：20 migrated modules /8 dependency edges /0 ledger-owned legacy paths** |
| 最终定向静态审计 | 99个变更/新增路径（含既有并行变动）的 tracked/untracked whitespace PASS；72个Python AST、60个文档链接、目标模板 shape PASS；最新11个代码/文档/模板编辑器诊断无错误 |

所有模型是 loopback 协议夹具，零付费 tokens；不证明真实模型质量、线上 ACL、备份窗口/RTO或生产容量。

## 4. 原统一 full 验收与剩余门

使用原 [verify_owned_storage.py](../../storage/storage-ops/verify_owned_storage.py) full 入口，增加本次合同但不删旧回归。
新增自有 Provider 源也进入源码冻结摘要；外部 Provider、secret、真实数据仍排除。

1. 首轮 7/108 停在旧 schema 数量断言，源码未漂移；修复夹具时保留真实历史前缀与 checksum 断言。
2. 发现后加 `notification.v1 baseline=True` 导致旧无ledger数据库不能识别；
[迁移器](../../storage/migrations.py) 改为只识别**初始连续历史 baseline 前缀**，不修改已有 migration 身份/checksum。
后续标记仍执行实际 DDL，未知结构/非前缀ledger继续拒绝；26项完整SQL回归通过。
3. 第二轮 **96 PASS /97 completed /108 planned**，2249.892s，源码首尾一致：
`c53f1f0104ab36336f55a62740e53a0c9ce512b9ca423851043696c7dd050343`。
日志仅在隔离 `/tmp/oc-owned-acceptance-98z_08ve`。第97项 Account真HTTP夹具缺显式OV配置，已补。
4. 该项独立复验后，暴露当前匿名 password-reset-requests 返回401（预期202）的既有认证/路由缺口。
未通过放宽认证或改预期掩盖；full 仍失败，不能称108/108。
5. 被第97项阻挡的后续8组独立执行全通过，408.685s且源码首尾一致：single facade、runtime center、
原Ops37/final10/新dispatcher12、host cron、deployment plan、SSH13。它们不是单次full通过证据。
6. startup catalog 单独用临时index通过；Python兼容两项独立通过。完整backend architecture最终扫描通过（20/8/0）。

早期 E2E coverage schema、前端 full build 等并行工作不在本轮修复范围，未重新宣称通过。
生产仍需真实全写者清单、容量、批准配置/受限key、独立备份远端、停写、old与new两次恢复演练后才可切换。
完整 Provider Home/auth/模型/watch/queue 状态不是 OC 子树包；沿原 owner 安全备份/重建策略处理，不能宣称整机灾备。
