# OpenViking 正文 Provider 运维

固定原版 **v0.4.20**，镜像 digest
`sha256:b9827753d035f4157b5b318865907fd18f738924ad6398c86feb1182f209825b`。
仅公开 HTTP API；不读取 provider 内部 RAGFS/索引文件。运行声明见
[runtime.yaml](runtime.yaml)、[compose.yaml](compose.yaml)。required project 部署与数据验收是两个独立操作。

**2026-09-18：implementation / local-verified，唯一正文实现；生产未迁移、未部署，无 commit。** 用户明确要求删除旧代码，
覆盖 9/17 保留本地正文模式的结论；旧实际数据未删除，不以代码退役授权清理数据。
本地 Desk engine/Factory、Markdown Memory、TaskContextStorage、projectDeskContext 与迁向本地的
context_cutover writer/CLI、三个专属 tests 已删除，不藏 legacy。纯合同见
[desk_contract.py](../../desk_contract.py)，共享只读盘点见 [tree_inventory.py](../../tree_inventory.py)；
[file_recovery.py](../../file_recovery.py)、其他 FS/SQL、Notebook 与 native Project Git 保留。
Project notes/resources 与 Goal Context 已唯一接入同一 OV store，覆盖早期“不迁”的范围结论；
旧本地地址只作 recovery-only 来源，无 normal read、本地 fallback 或双写。

## 部署与网络

沿用 [core required_projects](../../../ops/environments/core.yaml) 的 `openviking`
独立 project，随 core 必需部署集合管理，不新增 activation 平台，也不再用 feature 开关选择正文后端。
`openviking-content` 的 [recovery recipe](recovery.json) 也声明在此现有
`core.deployment.required_projects.openviking` 项下，不在 generated core stack 增加重复 unit。
从仓库根使用现有部署 CLI 管理该 required project；生产 apply 仍受
clean、origin/master、容量及 required paths/files 门约束。Ops 6 artifacts check 与 deployment plan
已 PASS；运维模板只追加 required 配置、不改旧行，startup catalog 临时 index 验证 33 项 PASS，真实 index 未改。

| 变量 | 要求 |
| --- | --- |
| `OC_STORAGE_ROOT` | Linux 主机受管绝对目录，必须已存在，不使用 Windows 路径 |
| `OC_OPENVIKING_CONFIG_FILE` | 主机已有绝对配置文件，单硬链接、0600、provider UID 拥有；只读挂至 `/etc/openviking/ov.conf` |
| `OC_OPENVIKING_UID` / `OC_OPENVIKING_GID` | 明确非零数字；预建 home，设置相同 UID/GID 和 0700；Docker 不替你创建或修权限 |
| `OC_OPENVIKING_BIND_IP` | 默认 `127.0.0.1`；容器接入时由 operator 明确选择主机私域 IPv4，并配置防火墙 |
| `OC_OPENVIKING_PORT` | 默认主机端口 `1933`，容器始终 `1933` |
| `OC_OPENVIKING_URL` | OC 客户端完整端点，只含 scheme/host/port，不放 token/API path |
| `OC_OPENVIKING_API_KEY` | OC 专用受限服务凭据，不等于部署 root admin key，不向 Agent/浏览器下发 |
| `OC_OPENVIKING_ROOT_URI` | 明确合法 Resource 子树，例如 `viking://resources/oc-content` |
| `OC_OPENVIKING_COORDINATION_DIR` | 主机 CLI 为 `$OC_STORAGE_ROOT/providers/openviking/coordination`；OC 容器固定为 `/var/lib/one-creator/storage/providers/openviking/coordination`，必须是同一物理目录 |
| `OC_CONTENT_PROVIDER` | 唯一支持 `openviking`；未设置不启用本地实现，显式 `local` 被拒绝 |

真实 `build_service_host` 与 automation 读取完整 OV 配置；缺配置明确报错。Project 的访问主体由请求身份和 Project authorization 决定，不再需要全局内容 owner 环境变量。
`ApplicationServices` 未注入 content 时仅有 `OpenVikingStore(config=None)` 冷句柄；
compile/inspect 不初始化网络、目录、锁、DB 或模型，首次正文操作 not-ready，无本地 fallback。
HTTP/MCP 仍共享同一应用图和公开 API；冷装配成功不是正文 ready 证据。

`127.0.0.1` 在 OC 容器里是 **OC 自己，不是 Docker host**。
默认 loopback 端口只支持宿主机运维。要接 OC App，operator 先核实其 bridge 的真实
host gateway，例如实际存在的 `172.18.0.1`，再将 bind IP 和 URL 配成该 literal IPv4。
不能照抄示例地址，不能假定 Docker DNS `http://openviking:1933` 或
`http://host.docker.internal:1933` 能通过当前 `from_env` 校验；它们不被 HTTP 模式接受。
HTTP 只接受 localhost/loopback/明确私域字面地址；本部署建议明确 RFC1918 IPv4。
明文 HTTP 是 operator 在受限私网内的显式选择；跨不可信网络使用经批准的 HTTPS。
不要绑 `0.0.0.0` 的主机公网入口，不能把未验证的 DNS 替代 literal 地址。
迁移 CLI 与应用必须用完全一致的 endpoint/root/credential identity，包括主机地址与端口。
配置只规范化 endpoint 的尾随 `/`，不把不同地址视作同一服务。binding/pending 仅保存
`credential_sha256`，不保存 API key 明文；应使用高熵凭据，摘要不是账户身份的远端证明。
换 key（包括合法轮换）或旧 binding 缺少摘要都在本地拒绝，不会默默继续或自动升级 binding。
当前没有 key-rebind 命令，也没有以 `/ready` 替代账户验证的捷径：先停所有 writer 并重启
provider，使用旧 identity 完成未决对账，保留协调记录；无法完成则保持阻塞并升级人工恢复。
只有旧 pending 全部解决、旧 writer 永久退出后，operator 才可审批离线协调切换：保留原根和
稳定锁归档、谨慎准备新的协调绑定，独立核验新 key 对应的 account/user/root、ACL 和既有
内容，显式 initialize/activation 后统一切换全部调用方。不得并行运行第二 coordination，
不得为换 key 编辑 binding/pending JSON 或用新 coordination 绕过 unknown。

## 原生 Home、协调状态与模型配置

- 原生 home：`$OC_STORAGE_ROOT/providers/openviking/home` → `/var/lib/openviking`；
  原生 workspace 固定 `/var/lib/openviking/workspace`，配置、内容、索引和认证由 OV 管理。
- coordination：`$OC_STORAGE_ROOT/providers/openviking/coordination`，由 OC UID 管理，
  不挂给 OV。CLI 必须以 OC writer 同一 UID 运行；锁和 binding/pending 不含业务正文。
- 服务 `--without-bot` 且 `OPENVIKING_WITH_BOT=0`；不接会话捕获、自动 Memory 或 Compile。
- 从 [config.example.json](config.example.json) 手工生成受管私有配置；所有
  `REPLACE_*` 必须替换，模板不是可部署配置，不含“可运行假密钥”。
- embedding 是独立 OpenAI-compatible `/v1` 端点与 model/key，模板维度 1024
  **只是待确认值**；必须同时将 embedding 和 vectordb dimension 设置为真实模型维度。
  hy3 仅作为 VLM 候选，独立填写批准的 model/api_base/key；未配置 VLM 可删除整个
  `vlm` 对象，但无完整语义摘要，不等于不需要 embedding。
- 固定版 [config_loader.py](https://github.com/volcengine/OpenViking/blob/v0.4.20/openviking_cli/utils/config/config_loader.py)
  确实对原始 JSON 使用 `os.path.expandvars`，未定义变量会原样留下。
  本模板及预检刻意要求 **literal 已渲染值**，拒绝 `$` 和未替换标记；Compose 不负责
  插值挂载文件，也不注入模型 keys。选择不含 `$` 的凭据，避免上游插值歧义。
- `validate-config` 不导入 OV、不请求模型，只检查部署约束；上游 schema、模型协议、
  出网授权、额度、语义质量与真实费用仍需外部门。ready 200 仅表示服务就绪。

## 少量数据迁移 CLI

以下均在仓库根、Linux/WSL 的 uv Python 3.14 环境运行。`--storage-root` 必填；
示例 `/srv/oc-storage` 应替换为实际受管根，不自动读取 dotenv 或交互请求 secrets。

```sh
uv run --python 3.14 python -m storage.providers.openviking.operations plan --storage-root /srv/oc-storage
uv run --python 3.14 python -m storage.providers.openviking.operations plan --storage-root /srv/oc-storage --hashes
uv run --python 3.14 python -m storage.providers.openviking.operations validate-config --storage-root /srv/oc-storage
uv run --python 3.14 python -m storage.providers.openviking.operations status --storage-root /srv/oc-storage
uv run --python 3.14 python -m storage.providers.openviking.operations status --storage-root /srv/oc-storage --online
uv run --python 3.14 python -m storage.providers.openviking.operations migrate --storage-root /srv/oc-storage --mode fresh
uv run --python 3.14 python -m storage.providers.openviking.operations migrate --storage-root /srv/oc-storage --mode copy
uv run --python 3.14 python -m storage.providers.openviking.operations verify --storage-root /srv/oc-storage
```

固定版 Provider 后台语义处理与批量导入争用目录锁时，可在冻结窗口为 `migrate` 显式增加
`--write-interval-seconds N`（0–60 秒）；该参数只延迟新远端写入，不改变 create-only、pending、
readback 或 verify 语义，也不能用于运行时写流量。

`fresh` 与 `copy` **二选一**，不是依次运行；重复 `--mode` 被拒绝。
省略 command 默认 `plan`：只读取固定源范围 metadata，输出 counts/bytes、跳过/阻塞项及
建议命令，不联网、不建目录、不初始化锁/DB/provider。`--hashes` 才读取源正文。
`status` 默认只查本地 binding/pending；`--online` 使用专用 stdlib `GET /ready`，
该健康请求不携带 API key、不跟随重定向、不输出响应体，也不误用 API `result` envelope。
同时以配置凭据执行公开 root stat，独立输出 `authenticated_root_ready`；认证失败、根缺失、
非目录或读失败均为 false，不输出错误响应体。`require_ready()` 仍仅检查本地 activation；
`/ready` 200 不证明凭据有效，root stat 成功也不证明账户身份、写权限或内容/ACL 正确。

| 来源 store ID | 远端 root 下映射 |
| --- | --- |
| `desk.files` | `content/desk/<relative>`，二进制原样 |
| `memory.global` | `content/memory/global/<relative>` |
| `project.memory` | `content/memory/projects/<project>/<relative>`，包含 memory.md |
| `memory.task-context` | 源 `<task>/context/<relative>` → `content/memory/projects/<project>/tasks/<task>/context/<relative>` |
| `project.notes` | `content/projects/{slug}/notes/<relative>` |
| `project.resources` | `content/projects/{slug}/resources/<relative>`，原字节迁移，现有 Context API 仍是文本 |
| `goal.context` | `content/goals/{slug}/context/<relative>` |

以上七个旧 stores 均为 `custody.role=recovery`、`normal_read=false`。
仅本 operations 流程离线只读旧正文来源；fresh/copy 只向 OV 写入，不恢复本地 writer、双写或常驻同步。
保留 ID/物理路径不代表仍可作为业务后端；禁止直接删除旧实际数据。

Notebook、旧 Project docs、native Project Git/执行工作区仍排除，不枚举它们正文。
只枚举 project/task/goal 的入口名称以找到获准根。隐藏/Git/内部未知条目、非空 trash、
symlink/hardlink/special file、不规范路径、超过 8 MiB 或命名冲突明确阻塞，绝不静默丢弃。
已知本地 `.oc-storage` 锁元数据报告 skipped，不迁移；默认只允许稳定锁及空 trash。
owner 审核后可显式使用 `--preserve-approved-recovery-only`，将零字节 `.oc-context-lock-*`、
Desk migration receipt 与既有 trash 原样留在旧 recovery-only 树中，不导入也不删除。
非零锁、symlink、special file 与其他隐藏材料仍阻断；**没有 delete/强制覆盖开关**。
默认 metadata 总上限 10000；超限明确失败，不截断冒充完整清单。

1. 停止所有 Desk/Memory/Task/Project/Goal writer、原生编辑器和任务调度写入；应用及相关调度保持停服，
   不运行旧本地正文后端。迁移仅为离线少量数据设计，不是在线同步，不支持双写。
2. 运行 plan 并处理 blocked。源必须已按既有 owner 生命周期初始化稳定 FileStore 锁；
   copy 不会偷偷给旧树初始化。保留只读源快照、审查 skipped，不读取或删除内部 payload。
3. 新空安装选 fresh，源有文件或用户目录则拒绝 fresh，必须 copy。
   fresh 仅调用现有 Store.initialize 并创建所需基础分支及其父目录，不作为源迁移完成证据。
4. copy 在初始化前检查源可读性，之后 create-only 逐文件写入并公开 download 读回核对
   sha256/大小。中断续跑仅允许目标不存在时新建或同 hash 跳过，异 hash 冲突立即停，
   不覆盖、不删源、不追加、不常驻同步；检查源 metadata/bytes 在操作中未变化。
5. **首次 initialize 就写 active binding**，并非复制完成后才激活。
   中途失败可以是 binding active + 应用仍停服；保持这个边界，不以 active 代表可启动业务。
   pending/unknown 时禁止自动重试，包括同 hash skip 之后的写入。
6. 再跑 verify：逐源文件读回 hash 和目录检查，无任何远端写操作。它证明获准源集合匹配，
   不是远端额外内容/ACL/模型索引的全量审计；切换前还须 operator 检查目标 root 无历史
   非预期内容及正确授权，fresh 不会清空既有远端 root。
7. 无 blocked/pending、完整校验且恢复方案就绪，才以完整 OV 配置启动应用：
   使用同 endpoint/root/key、共享 coordination、Desk owner，`OC_CONTENT_PROVIDER` 只允许 `openviking`。
   验收公开 Desk/Memory/Task/Project/Goal 路由；required project 声明、binding active 都不代替此步骤。
   失败时保持停服并按批准的 OV 恢复方案处理，不能切回已删除的本地实现。

## 备份、恢复和 unknown 对账

### 2026-09-18 后续增量：自动化 OC 子树恢复已本地验证

[recovery.py](recovery.py) owner 与 [pack.py](pack.py) 已提供 backup/verify/restore，
经既有 [Ops recovery](../../../ops/recovery/README.md) 静态 `openviking-content` handler 调用。
这取代早期“OVPack restore 未实现”的结论；operations 的迁移/reconcile 与 recovery 是不同入口，
仍无 blind-clear。GPG、file、pinned SSH 发布合同不变，未新增 HTTPS/LFS 能力。

- 备份覆盖**整个配置 Resource 子树**，不局限于本轮 Project/Goal：主 OVPack + 上游过滤的
   `tasks`/`_system` 目录补充包 + 同名保留文件及 `.oc-meta` 下保留目录的 raw companion 材料。
   备份阶段实际发现 tasks 漏项后补齐覆盖，未删测试、未改成 skip。
- 公开 API 盘点全部源字节、空目录、Desk metadata/trash，导出前后与材料 union 精确核验；
   verify 重验所有包/raw 材料 hash 与范围。`.relations.json` 另作公开 stat 探测，存在即拒绝
   不支持的 authority；不能把 list 未列出视为不存在。
- `.abstract.md`/`.overview.md` 为 provider-reserved 生成 sidecars，仍验证包内完整性，恢复后可重建；
   不承诺源/目标生成字节相等，不当用户原文。默认不保存 dense vectors，无模型质量承诺。
- 私有 envelope/hash 锚定来源和全部材料；源服务、源数据、源 API key 丢失不阻止 verify/restore，
   但仍需备份解密凭据和显式目标凭据。源配置定位的证据不等于需要读取源 key。
- 灾后换机通过独立私有 [destination 模板](recovery-destination.example.json) 和
   `--restore-destination` / `--approve-destination` 两步精确审批；原 sources/manifest 不变。
   旧目标和旧 API key 可以不可用，不能直接修改原来源声明。操作步骤见
   [Ops 目标重定位](../../../ops/recovery/README.md#openviking-灾后恢复目标重定位)。
- 恢复必须使用不同 endpoint，root 叶节点同名，目标远端 root 不存在；本地目标不存在、父目录私密，
   拒绝与 live/state/bundle 重叠。全部材料先本地验证，import 采用 `on_conflict=fail`，不 overwrite/skip。
- 首次 import **之前**写 `PENDING`；失败保留本地材料/状态与远端部分结果，不清理或自动重试。
   全部公开 readback 成功前不写 active binding；成功也不自动启动应用或调度。
- 旧 OC bundle v1、SQL、Notebook 备份仍有效；旧本地正文只恢复为离线 source staging，
   必须显式 reimport 才能供当前应用使用，不恢复本地 fallback。Notebook/native Project Git 不迁。

完整 Provider Home、auth/API keys、模型配置、watch/queue/upload/锁状态不在本子树恢复承诺内；
生产配置/keys、迁移、部署、真实数据删除和 commit/push 均未执行。
非敏感模板：[recovery-sources.example.json](recovery-sources.example.json)、
[recovery-config.example.json](recovery-config.example.json)。复制到私密运维目录后替换全部 fixture 定位；
sources/config/key 文件用 0600、key 父目录和 state 用 0700。示例只配置 OV job，必须合并既有 OC/Notebook jobs，
不能覆盖原配置使其他数据退出备份。OpenViking 包传输要求 literal IP 或 localhost；不隐式使用 DNS/proxy。
容量上限跨主包、补充包和 raw 合计，部署时按全量数据规模明确设置，不自动跳过超限材料。
合同、阶段与结果统一见[备份等价执行计划](../../../docs/briefs/openviking-content-backup-parity-execution-plan.md)。

### 早期手工流程参考与完整 Provider 灾备边界

以下保留早期手工参考，不代替上述自动化 owner，也不是完整生产恢复已验收的声明。
使用固定版 [公开 OVPack 指南](https://github.com/volcengine/OpenViking/blob/v0.4.20/docs/en/guides/09-ovpack.md)，
不调用本客户端私有 `_request`，不让业务窥探 provider 磁盘结构。

1. 冻结所有写入，确认后台请求已经结束；OVPack 非原子时间点快照。记录 image digest、
   account/user IDs、root、模型维度和来源清单；加密保管，日志中不输出 keys/正文。
2. 单 root 用公开 `POST /api/v1/pack/export`，JSON `uri` 为配置的 Resource root，
   `include_vectors=false`，响应是文件流，不是 JSON result。需要纯 dense 快照时先验
   consistency/模型兼容，再选 `include_vectors=true`。管理员凭据放受保护客户端配置，
   不放命令行或 shell history。完整账户备份用 `/api/v1/pack/backup`，不可用普通 export 代替。
3. 下载包至受管加密备份介质并记录 SHA256/签名。额外备份安全配置、用户授权重建说明、
   coordination 和停服后的 opaque native home（整卷策略，不读取内部表）。
   OVPack **不含 auth/API keys、watch/queue/upload/锁等状态**，不能把它视作完整机器恢复。
4. 在隔离的同版服务、空目标进行演练。公开 `POST /api/v1/resources/temp_upload`
   multipart 上传包，取 `result.temp_file_id`；再 `/api/v1/pack/import` 指定
   `temp_file_id`、同 scope 的 `parent`、`on_conflict=fail`、`vector_mode=auto`。
   parent 是包根的父目录，不是最终根。普通 import 的 overwrite 会先删除现有 root，
   默认禁止；完整 backup 包只能用 `/api/v1/pack/restore`，其 overwrite 是 merge-upsert，
   **保留 target-only 文件，不是精确回滚**。未验收前勿在在线 root 上尝试。
5. 等派生处理完成，以公开 stat/list/download 校验全部包条目、目录、二进制 hash，
   独立校验 scoped 查询/ACL、模型/索引状态。`/ready` 200 或 CLI source verify 均不足以
   证明整个备份恢复。重建相同 user IDs 并生成新凭据；OVPack 不恢复账户。
6. 恢复正式 endpoint/root 时保留同一个 coordination 和稳定锁；只有所有 writer 停止后
   才能恢复协调备份。identity 变更不能修改 binding JSON“骗过”校验；需离线恢复方案和
   owner 审批，不新建活跃第二 root 绕过 unresolved pending。

### operations unknown 对账（不是 recovery PENDING 的自动清理入口）

unknown：保留 pending/稳定锁，**停止所有 OC writer、直接 provider writer 和调度写入，
重启 provider 并确认旧请求/后台写入不会继续执行**。即使读回 hash 相同，也不能证明
延迟请求已经结束；下面的 evidence 是 operator attestation，不是机器可验证的数学证明。
无法作出可信停写/终止声明时保持阻塞，不能仅凭 500 或超时声称请求已经结束。

`reconcile` 默认只读：持既有 FileStore 独占 flock，检查 pending identity 与配置相同，
以公开 stat/download/list 读回，输出 pending ID、operation、paths、state、before 摘要、
`identity_sha256`、`receipt_sha256`、`expected_outcome` 和 `aftercheck`。不重放、不清除、不
初始化；缺协调根/稳定锁失败。pending 只含 metadata/hash：write 的前后 SHA256/size，
move 的有界 manifest SHA256/总 bytes/nodes（4096 nodes / 64 MiB，含 owner `.oc-meta`），
delete 的 before metadata 与 after absent，mkdir/initialize 的 after directory。
无 receipt 的旧 unknown 不可自动处理；receipt 摘要用于精确对应，不是签名或防本地篡改系统。

```sh
uv run --python 3.14 python -m storage.providers.openviking.operations reconcile --storage-root /srv/oc-storage
uv run --python 3.14 python -m storage.providers.openviking.operations reconcile --storage-root /srv/oc-storage --acknowledge --pending-id EXACT_PENDING_ID --evidence /private/reconciliation.json
```

acknowledge 前独立复核停写/重启，在 operator 拥有、单硬链接、非符号链接、权限严格 0600
的私有 JSON 文件（最大 32 KiB）中声明下列字段；不放密钥/正文，不将文件内容贴到日志：

| evidence 字段 | 必须匹配 |
| --- | --- |
| `pending_id` | 当前 pending ID，与命令行 ID 同时一致 |
| `identity_sha256` | 默认 reconcile 输出的 identity 摘要 |
| `receipt_sha256` | 当前原操作 receipt 摘要 |
| `expected_outcome` | 原 pending 的完整 after 数组，不是当前任意内容 |
| `writers_stopped` | JSON boolean `true`，确认全 writer 已停 |
| `old_request_terminated` | JSON boolean `true`，确认旧请求及其写入已终止 |
| `provider_restarted` | JSON boolean `true`，确认已重启 provider |

evidence 文件绝不输出；从校验证据到远端 readback 再到 FileStore 删除 pending，全程持同一
独占 flock。**只接受已存 known-after**：write hash/size 相同；move 源不存在且目标完整
manifest 相同；delete 根仍可认证访问且目标不存在；mkdir/initialize 为目录。
仅 known-before、任意替代正文、损坏/部分树、根丢失或实际 I/O 失败都拒绝；不自动 repair、
不提供 accept-any/force/replay。必要人工修复必须独立审批并继续保留 pending，恢复原
expected after 后才能再次验证。不能把 download 404 或 500 当作成功删除。
initialize 的 unknown 可能没有 binding：reconcile 只需原本地协调锁和匹配的 pending
identity；acknowledge 后仍未激活，必须再次显式 initialize（CLI 原 fresh/copy 流程）。
清 pending 只确认这一项 provider mutation，不自动完成 owner 多步骤 trash/restore 等操作；
仍需原 owner 检查 receipt。不得在线删锁/手动 rm pending，也不能切回旧 local 快照丢新写。

## 验证与剩余门

```sh
uv run --python 3.14 python -W error::ResourceWarning -m unittest storage.providers.openviking.test_operations -v
```

测试使用临时根与 fake HTTP：默认冷 plan、fresh 拒绝非空、七来源复制、无 Notebook 访问、
create-only 续传、hash 冲突、unknown 默认不清除、越界/隐藏/trash、脱敏 ready、模式互斥、
配置权限。required project、拒绝 local 与缺配置失败的定向结果见下方 9/18 记录。
真实原版 P3 证据与本测试分开，不能相互替代。

### 2026-09-18 后续恢复增量：local-tested，full 独立阻塞

- 最终重定位增量：pack/recovery **91 PASS /19.311s**，dispatcher **23 PASS /1.336s**；
   真实默认/换机灾备 **2 PASS /201.721s**，分别305/340检查、19/22阶段，源端与旧目标均零连接。
   原 Ops37/final10/SSH13 再验通过；backend architecture20模块/8边/0遗留路径通过。
   下列是此前独立批次，不能相加当作一次全量验收。
- **208 combined PASS / 126.344s**：provider 48 + operations 43 + pack 26 + recovery 55 +
   business 16 + managed 8 + search 7 + retirement 5。
- 固定原版真实 **4 unittest PASS / 241.453s**：双服务 Ops 源丢失 backup/restore **304 checks**
   （含 Project/Goal owner 路由、binary、trash、保留名称 raw），七来源迁移，原 content 14 scenarios + HTTP 5。
- 模型仅 loopback、无付费 tokens，不证明语义质量或生产 ACL。既有 Ops/SSH/Storage 回归明细见
   [计划增量结果](../../../docs/briefs/openviking-content-backup-parity-execution-plan.md#8-实施进度)。
- B0/B1/B2/C1/C2 local-tested；generator/check与registry32已通过。2026-10-30 后 Account 匿名密码重置路由已退役，
   后续8组独立通过，不合称full通过；详见[本轮证据](../../../docs/evidence/openviking-content-backup-parity-2026-09-18.md)。
   SQL baseline/registry已修复验证；独立E2E/frontend旧门未重新通过，不声明全量PASS。
   下方早期 9/18 与 9/17 结果原样保留，不重标为本批结果。

### 2026-09-18 较早退役验证：local-verified

- 统一 **109 tests PASS / 85.325s**：48 provider + 34 operations + 16 business + 7 search + 4 retirement。
- 之后新增 1 个 E2E seed 测试，retirement 独立 **5/5 PASS / 3.635s**；不是单次 110。
   使用真实 seed 入口及输出，正文走 fake HTTP，不是原版 live。
- 固定上述 digest 原版 **18 scenarios / 2 unittest PASS / 111.775s**，含 no-config HTTP 503；
   fixtures 零付费，仅验证协议/存储，不证明语义质量或生产 ACL。
- 新测试覆盖旧文件/导出 absent、cold 无网络/DB/FS 初始化且正文拒绝、legacy 地址 runtime 拒绝、
   automation 同 store 且拒 local。核心 7 个生产文件 + 3 个旧测试已由 WSL 验证删除且无旧 imports，
   公开 HTTP/MCP 保留，无 local fallback；纯 errors/ref 不是 legacy engine。
- 原业务 12 checks、文件/Catalog/备份回归、contracts/domain/owned boundary、role map 与 Ops checks PASS。
   Panel build + 8 tests PASS / 193ms；最终文案修改后 UI 3 tests PASS / 18.7s。
- 完整 backend architecture 20 modules / 8 edges / 0 legacy paths PASS；startup catalog 33 项 PASS。
   原版 copy/resume/verify 1 unittest PASS / 19.503s，容器已清理，不代表生产迁移。
- 全 E2E schema 阻塞、
   SQL/registry 既有合同漂移及前端 full build 旧阻塞未解除。不声明全仓 PASS。

完整结果和剩余门见 [9/18 退役记录](../../../docs/evidence/desk-memory-local-retirement-2026-09-18.md)。

### 2026-09-17 历史验证（不适用于退役后的最终验收）

2026-09-17 本切片验证：15 项 operations tests、46 项原有 provider contracts 通过；
[test_operations_live.py](test_operations_live.py) 的固定镜像真实测试通过（15.749 秒），
覆盖 public ready、fresh、拒绝非空、四来源 copy、同 hash 续传与独立 verify。
该测试用隔离 host-network fixture，不等于生产 Compose 网络/挂载已验收；模型为
loopback 协议夹具、无 VLM、不证明真实模型质量或成本，容器及临时源已清理。
同日 review 收口另跑全部 P2/P4 fake：77 项通过（48 provider + 29 operations），新增
credential 绑定/尾斜线、只读 reconcile、500 已提交的受控 acknowledgement、证据/身份/
错误正文/I/O 负例、初始化无 binding、move manifest 和锁覆盖；不替代上述真实服务测试。
P3 全部 fake 业务回归另跑 16 项通过（32.710 秒），含 owner/trash/Task/Memory 边界。
最终集成补充：P3 content + search/HTTP 在同一固定原版镜像下通过 2 unittest / 18 scenarios
（105.858 秒）；P4 copy 实测仍为上述 15.749 秒记录，并非生产环境验收。
主代理最终后端回归 77 + 16 + 7 = 100 tests PASS，完整 architecture、contracts、
role map/Ops `--check` 通过。完整分层结果与前端并行阻塞见
[验收证据](../../../docs/evidence/desk-memory-openviking-2026-09-17.md)。
Compose `config --quiet` 和 34-store schema 验证通过；startup catalog 原测试要求
新文件先 tracked，本轮未改真实索引，使用临时 Git 索引纳入新 compose 后 33 项通过。
生产前仍需：目标 host 私域网络、防火墙、模型凭据与费用授权、UID/卷权限、受限服务
credential、正式停写清单、原版 compose 启动与恢复演练，以及 clean 发布边界的全量验收。
