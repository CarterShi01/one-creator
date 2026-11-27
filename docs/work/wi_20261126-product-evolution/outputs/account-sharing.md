---
doc: spec
title: "账号、可移植资源包与朋友分享：研究及初步设计"
status: draft
owner: architect
workitem_ref: "workitem://one-creator/wi_20261126"
prd_ref: ["P-0001"]
summary: "独立于Agent工作消息设计用户收发件箱，明确Account归属、本地草稿、资源包、人工Send和导入边界。"
---

# 账号、资源包与朋友分享

基线：`00a17a75b`。本文是[总需求](../context/spec.md)的专题初稿，建议不代表已实现。

> 本稿记录研究阶段的基线和候选设计，不是当前支持合同。后续已自主实施：
> 最终API、身份限制、真实包/收发/导入证据以[主交接报告](../reports/report-handoff.md)
> 和[实现矩阵](../reports/implementation-matrix.md)为准，不沿用本稿“当前尚无”的历史判断。

## 1. 已有能力不是零，但也不是完整分享系统

| 现状 | 证据 | 可以复用 / 不能冒充 |
|---|---|---|
| 官方账号与私有实例身份分开 | [官方身份说明](../../../../official/identity/README.md) | 官方登录、实例认领可复用；不能把实例 principal 或邮箱当全局账号 ID |
| 实例 Account 管身份、凭据、会话等 | [Account 声明](../../../../oc_app/capabilities/account/domain.yaml) | 可增加 sharing 组件；当前尚无本轮收发件箱 |
| Agent 工作变更会产生 Automation Message | [change notice adapter](../../../../oc_app/modules/automation/inbox/adapters/change_notices.py) | 继续服务 Agent 工作，不能成为用户分享信箱 |
| Project 有声明、Resource 与 CAS | [Project 服务](../../../../oc_app/modules/project/application/service.py) | 可固定所选项目版本；没有因此自动得到可移植项目分享包 |
| Team 有 typed draft、review 与 digest | [Team 管理能力](../../../../oc_app/capabilities/team/management.py) | 可复用导入后的治理；`oc.team-graph-draft/1` 不是 Team export |
| 已有整空间 ZIP 导出 | [Space export](../../../../oc_app/modules/space/application/service.py#L263) | `oc.space/v1`、`.oc/manifest.json` 和文件快照有基础；当前是整空间且需管理权限 |
| 已有导入预览和提交 | [Space import](../../../../oc_app/modules/space/application/service.py#L305) | 预览 actor 绑定、暂存 30 分钟；当前提交会覆盖不同内容，不能直接作为不可信好友包导入政策 |
| 已有归档安全检查 | [archive reader](../../../../oc_app/modules/space/application/archive.py#L13) | 已检查路径、symlink、重复项、展开大小；应复用，不从零再造 ZIP reader |

整空间导出会涉及 projects、team、work、agents，history 可选；导入对 work/agents 有跳过规则。
**不能把“导出整空间 ZIP 发给朋友”当作本需求的第一版**：分享范围、权限和无关内容泄露都不对。
现有导入预览也不等于统一的包级 CAS、完整依赖闭包或跨用户导入事务。

本轮未将 Contexture 运行时声明/catalog 快照认定为已存在的可移植 Team 导出协议；
后续应以当前 Team graph 的公开读取/版本端口编写领域导出适配器，不依赖历史 vendor 快照猜接口。

## 2. Account 归属：同意产品方向，但不搬走其他 owner

建议实例 Account 内增加一个 sharing 组件，拥有：

- `ShareDraft`：正文、收件人选择、所选资源包、草稿 revision；
- `SendIntent`：用户同意发送的精确版本与摘要、发送重试状态；
- 本实例的分享缓存、下载/导入结果及官方收发索引的投影。

Project 和 Team 仍拥有源对象的导出/导入规则；Authorization 仍裁决访问；Storage/Space
仍负责实际保管。Account 不直接遍历其他模块的私有 SQL 表或任意机器目录。

```text
Project / Team owner
  └─ 授权后的所选内容快照 → 可移植资源包
                                ↓
实例 Account / sharing：草稿、Resource、SendIntent、本地结果
                                ↓ 只有人工 Send 后
官方分享服务：账号路由、已发送正文/资源包、投递状态、收件权限
```

官方身份服务现在是独立部署边界，不是每个私有实例的共享数据库。
“归 Account”是业务归属，不意味着把官方多用户分享服务和私有实例强行放进同一进程或同一张表。

### Resource 节点不等于把邮件写进静态能力图

用户的理解可以成立：草稿、信件、附件可有稳定 Resource 身份，由 Account 能力树披露。
但要分清：

1. 业务对象保存在当前实例的持久存储；
2. Contexture Resource 通过 owner 按当前身份读取这些数据；
3. Space 若提供文件视图，也应回 Account owner，而不是成为第二写入权威。

不应把私有正文编进所有连接都可能看到的静态 graph seed/能力说明。
建议形如 `account/.../sharing/drafts/...` 的稳定资源标识；最终 URI 和 schema 待详细设计固定，
本稿不宣称当前 Account Resource 已能存附件或文件草稿。

## 3. 用户中心到底属于“人”还是“当前实例”

初步建议：

| 内容 | 权威/保存位置 | 多实例表现 |
|---|---|---|
| 官方账号、可作为收件人的 ID | 官方身份服务 | 同一人跨实例一致 |
| 未发送草稿和附件快照 | 创建草稿的私有实例 | 其他实例默认没有正文；注明“草稿保存在实例 A” |
| 已发送/收到的分享索引 | 官方分享服务 | 登录同一官方账号后可查看，标明来源实例 |
| 缓存和导入结果 | 目标私有实例 | B 导入不代表 A 已导入 |
| 已读 | 建议账号级 | 与实例级 downloaded/imported 分开 |

官方账号绑定应使用经过验证的稳定账号标识，不能仅按同名邮箱合并两个实例主体。
首期建议按明确的 OC 收件人 ID/handle 寻址；是否必须先互为好友，仍是产品决策，
不能为了“分享给朋友”就默认先建社交图谱。

“账号绑定”需要至少区分：

- 官方账号的登录身份/登记信息；
- 私有实例与该账号的归属绑定；
- 用户的设备会话与已授权应用；
- 未来可能的第三方账号连接。

现有 WorkOS 登录不等于已具备任意 Apple/微信/GitHub/Outlook 绑定管理。
供应商模型、MCP 工具凭据仍遵守当前 Agent 自管边界，不因新 Tab 自动收进 Account。

## 4. 一套可移植包，不要三套互不兼容的 export

建议分三层，而不是把收件人塞进文件包内：

| 层 | 内容 | 作用 |
|---|---|---|
| 可移植资源包 | schema/profile、对象与内容清单、依赖、版本、摘要、兼容性和来源 | 本地导出、好友分享、专家市场共用 |
| ShareEnvelope | 发送者、收件人、主题/正文快照、包摘要、有效期等 | 一次明确的点对点发送 |
| Delivery / ImportReceipt | 官方接收/投递状态、目标实例的导入结果 | 不把“已发送”“已收到”“已导入”混成一个状态 |

包内核的候选名称是 `oc.resource-package/1`，领域 profile 区分 Project 与 Team；
专家包是经过市场分发政策约束的 Team 包，而不是第三套 payload。
这只是本稿命名建议，不冒充已有 Contexture 标准。

最小包合同需要回答：

- 每项内容的逻辑 ID、相对路径、媒体类型、长度与摘要；
- 版本化的 schema/profile、最低 OC 能力与兼容 harness；
- 精确来源版本、可披露的来源说明、许可；
- 包内引用与包外依赖，必需/可选依赖是否已满足；
- 哪些内容被主动排除、哪些引用在目标实例不可解析；
- 接收者能否离线校验完整性，以及签名/加密的实际保证。

### 领域 profile 初稿

| Project 包 | Team 包 |
|---|---|
| 所选项目声明、允许的项目树范围与资料 | 所选成员/Role、Skills、Resource 和必要的定义闭包 |
| `types[]` 的 required Role 依赖必须列出 | 固定被接受的图版本/内容摘要 |
| owner/ACL 在目标实例重新建立 | Host-owned Tools 只保留引用与兼容要求，不导入 Python 可执行实现 |
| 是否包含子项目、哪些资料由预览明确选择 | 所需外部工具、harness、账号凭据缺口应可见 |
| 首期不默认带 Task 租约、运行态和全部历史 | 不带供应商密钥、会话、租约、运行中进程或设备身份 |

自定义 Project Type 依赖的 Team Role，必须“包内携带可导入的依赖”或“明确要求目标已有精确兼容版本”；
不能导入一半后才让项目因缺类型 Role 变成不可写。

已有 `oc.space/v1` 的编码、文件快照、安全解析可以复用，但首期需新增**所选对象范围、
领域依赖与导入冲突策略**，不能把整个 Space 管理员权限授给普通分享用户。

## 5. 草稿交互：review 的必须就是最后发送的内容

初步旅程：

```text
选中对象 → Action“生成分享草稿” → 本实例准备附件快照
→ 用户中心/发件箱打开草稿 → 人编辑或复制给 Agent 修改
→ 展示确定版本的预览 → 用户亲自 Send → 上传与投递
```

Action 的 owner 仍是被操作的模块：Project/Team 的分享动作调用本模块导出，
再经 Account 端口生成草稿。不要另建一个越过 owner 的通用动作执行引擎。

### 草稿最小字段

```text
draft_id、revision、owner_account_id、source_instance_id
recipients（已解析的稳定账号ID与显示快照）
subject、body、body_format
attachments（本地资源包ID、digest、大小、内容摘要、来源版本）
created_by、updated_by、created_at、updated_at
preparation_state、send_intent_ref
```

- 人与 Agent 修改都带 `expected_revision`，冲突返回明确错误，不能最后写入者覆盖。
- “交给 Agent 修改”复制草稿 ref、当前 revision 和修改目标；改的是同一资源，不另建副本。
- 草稿附件建议在进入可发送预览前固定为本地不可变快照。
- 源项目后来变动，显示“来源已有更新”；不偷偷换掉用户已 review 的附件。
- 用户主动“更新附件到最新”后产生新草稿 revision，旧发送确认作废。
- 手点 Send 时再次检查身份、权限、收件人、草稿 revision 与包 digest；不临时重打一个不同包。

预览至少展示：具体收件人、正文、对象范围、文件/资源清单、包含/排除项、
依赖、来源版本、敏感信息提示、上传大小与撤回限制。扫描提示不等于已经证明无密钥泄露。

## 6. 人工 Send 与“Send 前不上传”的技术边界

必须由服务端兑现，而不是只靠 UI：

1. 未发送正文/附件只在用户私有实例保存；禁止自动保存到官方中心或预上传“等待批准”的 blob。
2. MCP/Agent 可准备、读取、编辑草稿，但不能通过普通 Agent token 创建最终 Send 授权。
3. 交互式会话或原生确认通道生成一次性、短期的 SendIntent，绑定人、账号、草稿 revision、
   收件人集合、正文和附件摘要。
4. 上传/投递 worker 只能执行这一精确意图，不能擅自替换内容或扩大收件人。
5. 修改任何待发送内容使旧意图失效；过期、撤销、身份变化重新检查。
6. 浏览器请求需要 CSRF 等原有保护；OAuth 令牌本身不等于“人刚亲自点击”。

这里的保证是**禁止 Agent/MCP 凭据绕过受信确认通道**，不是声称仅凭网络协议就能证明
一位真人物理点击了鼠标。原生 UI、浏览器会话和 Agent 凭据的实际认证类型要在详细设计中逐一接线测试。

收件人查找、登录、版本检查等最小元数据请求可以早于 Send，但不得夹带私有正文、
附件内容或项目树；日志和遥测也受同一边界约束。

## 7. 发件、收件和多实例状态

| 维度 | 初步状态/字段 | 不能误读为 |
|---|---|---|
| 本地草稿 | preparing / draft / ready | 云端已保存 |
| 发送尝试 | authorized / uploading / accepted / failed / unknown | accepted 就代表收件人已查看 |
| 收件可用性 | available / revoked / expired | 已导入本实例 |
| 账号阅读状态 | unread / read | 资源已下载 |
| 实例接收状态 | not_downloaded / downloaded / imported / import_failed | 另一个实例也已导入 |

发件箱用户可见筛选收敛为“草稿、发送中、已发送、失败”；内部状态不必全部展示成 Tab。
中心确认接受后才显示“已发送”；下载、阅读、导入是不同的后续事实。

幂等键应绑定 `SendIntent + 草稿revision + 包digest`。
上传超时后先按同一意图查单，不立即生成新发送；失败重试复用原键。
这提供重试与去重，**不承诺网络意义的 exactly-once**。

用户已经点过 Send 后，失败的尝试可能在中心留下部分暂存字节；应说明状态，
由中心按未完成上传的清理策略处理，不能一边已经上传一边向用户声称“什么也没离开本机”。

## 8. 收件导入与安全

```text
看分享说明 → 下载到目标实例 → 校验/解析 → 预览内容和依赖
→ 选择目标与冲突策略 → 经Project/Team owner应用 → 记录本实例结果
```

初步首期策略：

- Project 默认导入为新项目；同名/同 key 不静默覆盖，合并是后续明确能力。
- Team 导入影响能力树，复用 Team 的类型化校验、review digest 和接受路径；
  一轮清楚的“加入团队”确认可映射现有治理，不增加多轮审批仪式。
- 收件、下载、预览均不执行 Skill，不启动进程，不自动连接外部 MCP。
- 不携带凭据、设备会话、租约或绝对机器路径；归档安全解析复用既有 helper。
- 同名内置成员、来源不同但 key 相同的自定义类型必须显式处理，不能影子覆盖。
- 未满足的必需依赖阻断应用；不能把有缺口的 staged preview 冒充正式可用项目。
- 导入计划绑定操作者和目标版本，目标发生变化后重新预览；不能直接复用当前 Space
  “不同文件直接覆盖”的 commit 作为好友包的默认行为。

## 9. 撤回、保护政策与尚未定案的地方

撤回/到期只能阻止中心后续访问；已下载、导入、复制的副本不能可靠召回。
删除发件列表、删除中心附件、删除本地缓存、删除本地导入结果必须是不同动作。

数据保护详细设计必须明确：

- 存储区域、访问控制、保留/过期、删除与备份副本回收；
- 传输加密、存储加密、谁掌握密钥、谁能看到正文和附件；
- 是否首期就做端到端加密；若做，账号多设备、丢钥恢复、收件人换钥、
  浏览器预览与滥用处置怎样成立；
- 发送意图、访问/导入收据记录什么，哪些内容绝不写日志。

TLS + 服务端存储加密**不等于**官方无法解密。未确定 E2EE 前不宣传“零知识”。
这需要在云端 payload/密钥合同定稿前决策，但不妨碍先验证本地选择性导出/导入。

## 10. 最小验收样例

| 场景 | 必须观察到的结果 |
|---|---|
| 生成草稿但不发送 | 官方请求不含正文/附件；本实例重启后草稿仍在 |
| 人与 Agent 同时编辑 | 旧 revision 被拒绝，不覆盖新内容 |
| review 后源项目变化 | 不静默替换附件；主动更新才使旧确认失效 |
| Agent 直接调用 Send 或伪造意图 | 服务端拒绝，不上传 |
| 连点 Send、上传后响应丢失 | 查回同一发送记录，不生成第二份邮件 |
| 自己从 A 发给自己的账号，在 B 导入 | A/B 的本地结果分开，官方只有一次发送 |
| 恶意路径/重复路径/解压炸弹 | 复用解析限制拒绝，目标数据不发生部分写入 |
| 自定义 Type 的 Project 包缺必需 Role | 预览阻断，不留下被宣称可用的坏项目 |
| 收到 Team 包但不选择加入 | 不运行、不授权、不改变已接受能力图 |
| 撤回发生在下载后 | 禁止未来下载，但明确不能删除已有副本 |
