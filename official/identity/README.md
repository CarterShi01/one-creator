# official/identity — ContextOctopus 官方后台

团队运营的官方身份服务，官网账户区（`/account`）背后的 `/api/*`。Node/TypeScript；
分享包的有界只读 ZIP 解析使用锁定版本的 `yauzl`，身份、签名与加密仍使用 Node 内置能力。

负责：WorkOS 登录、官方会话 `oc_home_session`、官方账号、实例注册/认领、预览支付与激活、
为已归属实例签发一次性身份交接（Ed25519），以及可选的官方用户分享信箱。

硬边界：**官方后台从不调用任何用户实例的 OC App，也从不设置实例 cookie。**

- WorkOS 回调只建立官方会话并跳回 `return_to`。
- `/api/home/cockpits/:id/open` 一律 303 到 `<实例 origin>/v1/auth/start?return_to=<路径>`，
  由实例经身份交接自行登录；交接回调为 `<实例 origin>/v1/auth/callback`。
- 实例归属只来自认领流程（没有 bootstrap 实例）；没有桌面原生登录（客户端不登录官网）。

## 命令

```bash
npm ci
npm test        # tsc 构建 + node --test
npm start       # node dist/src/server.js
```

运行部署必须保留 `package.json` 与生产依赖，不能沿用只复制 `dist` 的旧做法。
Docker 构建会在编译后 `npm prune --omit=dev`，运行层只带生产依赖，不带 TypeScript 或测试工具。

## 环境变量

| 变量 | 说明 |
|---|---|
| `OC_IDENTITY_HOST` / `OC_IDENTITY_PORT` | 监听地址，默认 `127.0.0.1:18787`（与私有 OC 的 `127.0.0.1:8787` 隔离；兼容 `OC_PANEL_HOST/PORT`） |
| `OC_SESSION_TTL_SEC`、`OC_COOKIE_SECURE` | 官方会话时长；`OC_COOKIE_SECURE=0` 仅限本地 |
| `OC_PREVIEW_ACCESS_CODE_SHA256`、`OC_PREVIEW_SESSION_SECRET_B64` | 临时官网内测门禁，必须成对设置；只保存内测码 SHA-256 与至少 32 字节随机会话密钥 |
| `OC_PREVIEW_SESSION_TTL_SEC` | 内测访问 Cookie 时长，默认 30 天，允许 5 分钟至 30 天 |
| `OC_IDENTITY_PROVIDER=workos` | 启用 WorkOS；需 `WORKOS_CLIENT_ID`、`WORKOS_API_KEY`、`WORKOS_REDIRECT_URI`、`WORKOS_LOGOUT_RETURN_URI` |
| `OC_HOME_ENABLED=1` | 启用 Home；需 `OC_HOME_PUBLIC_ORIGIN`、`OC_HOME_STATE_DIR`、`OC_HOME_CLAIM_HASH_SECRET_B64`、`OC_HOME_HANDOFF_SIGNING_PRIVATE_KEY_B64` |
| `OC_SHARING_ENABLED=1` | 可选分享组件；必须先启用 Home，并设置以下两个变量；默认 disabled，分享 API 返回 503 |
| `OC_SHARING_STATE_DIR` | 分享独立私有绝对目录；正文/信封与包均 AES-256-GCM 加密，不进入 Home state |
| `OC_SHARING_MASTER_KEY_B64` | 严格、带 padding 的标准 base64，解码恰好 32 字节；错误或遗漏时启用配置拒绝启动 |
| `OC_SHARING_STORAGE_MAX_BYTES` | 全局受管持久文件字节预算，默认 10 GiB（10737418240） |
| `OC_SHARING_SENDER_MAX_BYTES` | 每发件账号的加密包＋保守信封字节预算，默认 512 MiB（536870912） |
| `OC_SHARING_SENDER_MAX_ITEMS` | 每发件账号同时有效（未撤回、未到期）的分享条目数，默认 1000；已撤回/到期记录不占名额 |
| `OC_BILLING_PROVIDER=preview` | 预览支付；需 `OC_HOME_ACTIVATION_SIGNING_PRIVATE_KEY_B64`、`OC_HOME_ACTIVATION_ISSUER` |
| `OC_HOME_INSTALLER_*`、`OC_HOME_PERSONAL_RELEASE_*`、`OC_HOME_MARKETPLACE_URL` | 安装选项发布信息（全有或全无） |

已删除（不再读取）：`OC_APP_BASE_URL`、`OC_IDENTITY_ASSERTION_SECRET`、`OC_HOME_BOOTSTRAP_INSTANCE_*`。

## 临时官网内测门禁

门禁不是浏览器里的字符串比较。`POST /api/preview/access` 在本服务内以常量时间比较内测码摘要，
成功后签发独立的 `HttpOnly + SameSite=Lax + Secure` Cookie；
`GET /api/preview/session` 只供 Nginx `auth_request` 的 loopback 子请求使用。
同一来源 15 分钟内连续失败 8 次会锁定 15 分钟。内测码、明文会话密钥和有效 Cookie 都不得进入 Git、镜像或静态网站。

生成一组运营配置时，在受控终端生成随机内测码与独立会话密钥，将内测码的 SHA-256 和会话密钥
写入官方 Home 的私有环境文件。结束内测时，从
`official/site/operations/contextoctopus.unified.nginx.conf` 移除 preview gate 区块，重新发布边缘配置，
再删除这三个环境变量；无需修改用户的私有 OC。

`contract/home.ts` 是官网前后端共享的 Home 合同。状态文件 schema 仍为 `contextoctopus.home-state/6`
（保留 `nativeGrants` 字段以兼容现有状态与备份，但不再有任何服务写入它）。

## 官方用户分享（可选）

`contract/sharing.ts` 冻结跨语言 DTO 与预算；`src/sharing` 独立于 Home 账户存储。
只接受人类在私有实例确认发送后的完整资源包，不做预上传、执行或到私有实例的回调。
存储仍保留不可变包；官网查看时才在内存有界解压、检查清单与每个文件摘要，不向磁盘释放包内路径。
不接受 Bearer/Agent token；实例签名只代表该实例绑定的官方 owner，不证明真人物理点击。
私有实例必须另外验证当前人类的 issuer+subject 与绑定 owner 一致，不能以管理员或邮箱匹配代替。

| 接口 | 身份与结果 |
|---|---|
| `GET /api/sharing/status` | Cookie 或实例签名；`enabled,account{id,email,display_name},instance_id,limits`，Cookie 的实例 ID 为 `null` |
| `POST /api/sharing/send` | 仅实例签名；新接受 201，幂等重试 200，`{item,replayed}` |
| `GET /api/sharing/mailbox?folder=inbox\|sent[&cursor=&limit=]` | Cookie 或签名；`{schema:'oc.share-mailbox/1',folder,items,next_cursor}` |
| `GET /api/sharing/item?share_id=…` | 仅发件人或收件人；`{item}`。撤回/到期后收件人得到同形记录，`subject`/`body` 为空串 |
| `GET /api/sharing/package?share_id=…` | 同上，且未到期/未撤回；`{package_base64,digest,size}` |
| `GET /api/sharing/preview?share_id=…[&path=…]` | 同上；`{account_id,item,preview}`，仅文本、文件元数据与声明依赖，无 HTML 执行或自动导入 |
| `GET /api/sharing/send-status?intent_id=…` | 只查当前 owner 的意图；`{state:'accepted',item}` 或 `{state:'not_found'}` |
| `POST /api/sharing/revoke` | 发件人 Cookie 或签名，JSON `{share_id}`；`{item}`，重复撤回保留首次时间 |

Cookie 不支持 Send。Cookie 撤回同时要求 `application/json`、`Sec-Fetch-Site: same-origin`
和严格匹配 `OC_HOME_PUBLIC_ORIGIN` 的 `Origin`。不提供跨源 CORS 放行。
有任何实例签名头时必须完整验证，失败不回退到 Cookie。所有分享响应为 `no-store`。

返回的 `item` 在 HTTP 边界派生 `share_url`：
`<OC_HOME_PUBLIC_ORIGIN>/share/<share_id>`，不信任请求 Host，不修改存储 schema 或幂等摘要。
URL 只是定位符，不是访问凭证：只有发件人、指定收件账号登录后可看；转发不扩权，
首版没有匿名“持链接可看”模式。旧私有客户端可忽略这个新增字段。

预览预算与 `oc.resource-package/1` 对齐：压缩包不超过 8 MiB、2000 个文件、
文件合计解压不超过 32 MiB、清单不超过 1 MiB；文本单文件只读预览不超过 64 KiB。
二进制和大文件明确提示下载完整包，不将截断内容当成完整文件。
非法路径、链接、重复条目/JSON 键、非有限数、深层结构及摘要不符返回 422；
无权或不存在统一 404，撤回/到期返回 410。最终导入仍由私有 Project/原生 Team owner 裁决。

### 实例签名字节

使用 Home 已认领实例的 `publicKeyPem`（Ed25519）验证；持久实例状态必须为 `ready`，
且绑定 `ownerAccountId` 仍存在。`status.account.id` 正是该绑定 owner ID；忽略/拒绝 payload 的 sender。
实例所有者之外的实例成员不能借此成为另一个官方账号。

四个头：`x-oc-instance-id`、`x-oc-timestamp`（epoch 秒十进制整数）、
`x-oc-nonce`（16–64 随机字节的无 padding base64url）、`x-oc-signature`（64 字节 Ed25519 签名的无 padding base64url）。
签名输入为以下六项 UTF-8 以 `\n` 连接，**没有末尾换行**：

```text
oc.sharing-request/1
METHOD
实际 URL 的 pathname+search（原样 query 顺序和转义）
timestamp
nonce
原始 HTTP body 的 sha256 小写 hex（GET 为 b''）
```

时间窗 ±300 秒；nonce 摘要加密持久化，窗口内重放返回 `409 sharing_nonce_replayed`。
重试必须换 nonce，业务 `intent_id` 不变。先序列化 HTTP body 再签名，签后不能改用另一份 JSON 编码。

### Send 与重试

必需字段：`intent_id,draft_id,draft_revision,recipients,subject,body,package_base64,package_digest,human_confirmation`；
可选 `expires_in_days` 默认 7。未知字段拒绝；revision 为正整数。
收件人 1–10 个已存在 OC 账号 ID，不能重复；subject 最多 160 Unicode 字符，正文最多 64 KiB UTF-8，
包最多 8 MiB，标准 base64 必须规范且无空白，JSON 原始请求最多 12 MiB（含 chunked 请求）。
中心仅校验包字节的 SHA-256，不解析包格式。

`human_confirmation:{draft_revision,package_digest,confirmed_at}` 必须匹配本次版本/包，
`confirmed_at` 为 ISO-8601（支持微秒），新意图接受时必须在 ±300 秒内。
这是受信私有实例的人类确认声明，不是独立的物理点击证明。

同 owner+intent 的业务摘要绑定 draft ID、最初 reviewed revision、收件人集合（排序）、subject/body、
包 digest/size 和 expiry 天数；不含 nonce、确认时间或来源实例 ID。
同内容返回原记录，即使原确认已过期；新的 `confirmed_at` 也不改变幂等语义。
信封在保留期后被清除（见下），此后同一原始请求因确认早已过期返回 `human_confirmation_expired`，不会静默重建分享。
不同内容返回 `409 sharing_intent_conflict`，不会覆盖旧信封。
网络超时先查单，`not_found` 后再以同业务意图、同 reviewed revision、新 nonce 重试。

### 落盘、保留与部署边界

- `sharing-state.enc` 加密保存所有信封/正文、幂等摘要与 nonce 摘要；
  `packages\share_….enc` 单独加密包。明文仅有文件 schema、随机 IV/tag、opaque 文件 ID、大小与文件时间。
- 使用独立 HKDF 派生 state/package AES-256-GCM key、每次写入随机 96-bit IV、绑定文件用途/ID 的 AAD。
  这是服务端存储加密，服务持有解密密钥，**不是 E2EE 或零知识**。外部访问仍必须经过 HTTPS 边缘。
- 每次操作从磁盘读取并验证状态。排他文件锁保护跨进程读改写；先 fsync 加密包，再原子 rename 提交
  加密索引。重启移除未引用加密包和未提交加密 staging；不会静默重建丢失但仍有包的索引。
- Linux/POSIX 目录 0700、文件 0600、文件/目录不可为 symlink。Windows 以 NTFS ACL 保证私有，
  POSIX mode 在 Windows 不可表达；文件 fsync+rename 保留，但目录 fsync 仅 POSIX 支持。
  Home 存储也采用这项平台区别；不能把 Windows mode 值误当 ACL 验证。
- 锁持有进程仍存活时最多等待 1 秒，返回 `503 sharing_storage_busy`；已退出 PID 的主锁可安全恢复。
  损坏锁、PID 复用或 recovery guard 遗留会 fail closed：停止服务、确认相关 PID 均已退出后再由运营清除锁。
- 分享索引明文序列化上限 64 MiB，同时在窗 nonce 最多 100,000；满时 503，不降级禁用防重放。
  全局/每账号预算另见下节，均在同一跨进程锁内、发布任何新包前验证。
- 撤回/到期阻止后续包下载与预览，并且不再向收件人返回主题和正文：`mailbox`/`item` 仍给出同形记录与
  撤回/到期状态，`subject`、`body` 为空串；发件人照常读取自己的记录。已下载副本无法召回。
- 撤回或到期满 30 天（`SHARING_TERMINAL_RETENTION_DAYS`）的信封连同其包，在下一次普通写入时自动清除，
  没有后台任务；只读请求不清除。清除后 `item` 返回 404、`send-status` 返回 `not_found`。
  运营仍可用维护 CLI 提前清理到期/撤回包的字节。
- 备份须停写后同时备份整个 sharing 目录与独立保管的密钥；Home backup 不含分享数据。
  恢复旧备份可能回退 nonce/撤回事实，恢复后至少等待 300 秒时间窗并核对撤回记录后开放访问。
  本组件支持写锁不意味着既有 Home 支持多实例部署；当前仍按单个 identity/Home 进程运营。

启用样例见 `sharing.env.example`。生成独立随机 key（不要把输出提交仓库）：

```powershell
node -e "console.log(require('node:crypto').randomBytes(32).toString('base64'))"
```

本机验证（新分享测试只在项目内 `.validation-state` 创建测试数据，结束清理）：

```powershell
npm run build
node --test tests\sharing.test.mjs tests\sharing-http.test.mjs
```

### 存储预算与受控清理

三个预算环境变量仅接受正的安全十进制整数，不接受空值、0、符号、小数、指数或空白。
全局计算为加密索引与所有受管包文件的实际 `size`；账号字节计算为每条信封 JSON 的 base64 大小上界
加上该账号的实际加密包字节，正文/信封不是免费旁路。账号条目只计未撤回且未到期的分享，
已撤回/到期记录不占条目名额，但在被清除前仍计入字节。
账号信封预留首次撤回时间的字节；全局新发送预留预算的 10%（最多 32 MiB）给 nonce/撤回控制写入，
减少正常配额耗尽时连撤回都无法记录的问题；所有持久增长仍不能超过全局总预算。
8 MiB 原包经加密 JSON/base64 落盘后约占 10.7 MiB，因此预算不等于裸包总和。
超限返回 413 与 `sharing_total_storage_exceeded`、`sharing_sender_storage_exceeded`
或 `sharing_sender_items_exceeded`，不提交信封或产生孤儿包；并发争用最后配额也不能超卖。
同 owner+intent 原样回放不新增行/包，甚至不重写未变更索引；运输新 nonce 仍须持久防重放。

降低全局预算至低于既有用量不会抹除数据，只允许不增长的控制状态写入；新发送仍拒绝。
全局满时防重放状态的增长也可能拒绝，需运营清理合格包或显式调整预算，不能绕过 nonce。
文件系统应另留至少一个最大加密索引的原子写入余量（建议额外 256 MiB），以及 Home/文件系统自身开销。
未知运营文件不计入受管预算，也不会被维护 CLI 删除，仍须监控所在卷容量。
`OC_SHARING_STATE_DIR` 允许 Home 目录下独立子目录；逻辑 Home backup 仍不含 sharing。

维护 CLI 仅加载已有 sharing 目录与密钥，不读取 Home 或启用身份供应商：

```powershell
# 先由运营停止 identity 写入，核对时钟并备份分享目录与独立密钥。
# 运行位置：仓库根；环境中已有 OC_SHARING_STATE_DIR / OC_SHARING_MASTER_KEY_B64。
node official\identity\dist\src\sharing\maintenance.js --dry-run
# 审阅 candidates 的 share_id/reason/bytes 后，明确执行：
node official\identity\dist\src\sharing\maintenance.js --confirm
```

不传参数也是 dry-run。不存在的目录不创建，CLI 不执行启动时 orphan/staging 回收。
只处理经过认证索引引用的、已撤回或已到期、regular/no-symlink/no-hardlink 且通过 AES/digest 验证的包；
逐文件 unlink，不递归删除目录，不删除活跃包、未知文件、信封、正文、nonce 或 Home。
计划先完整验证，再执行删除；中途 I/O 失败可重新 dry-run/confirm，已缺失的合格包计入
`already_missing_count`。信封/意图/撤回事实不改，所以原 API 继续返回详情、accepted 和 410。
释放的是包字节；信封本身按上述 30 天保留期自动清除，不承诺清除已下载副本。
首版仍没有数据库分页索引或在线密钥轮换。

### 官方账号 Web 轻量信箱

`official\site\account` 在既有账号/实例列表之后显示 Cookie 收件箱、已发送、详情及账号 ID 复制。
无需实例在线或拥有实例即可阅读；状态未配置/网络/会话失败会显示可恢复错误，不转换为空信箱。
资源包只在明确点击“下载资源包”后请求，并在浏览器检查长度、base64 与 SHA-256；
正文/主题由 React 文本渲染，不解释 HTML。仅发件人可经二次确认同源撤回，官方 Web 没有 Send。
`/share/<share_id>` 是独立只读分享工作面，登录往返保留原链接；没有实例也能查看。
它与 `/account` 共用官网 renderer，不加载私有桌面工作台，仍服从现有网站内测门禁。
官网可选择自己已认领的 OC：

- 客户端使用 `contextoctopus://import-share?instance=<id>&share=<share_id>[&origin=<encoded-origin>]`。
  本地 OC 未登记网络地址时只传实例 ID，要求在安装它的电脑上打开，不能拿其他电脑的 loopback 代替。
- 浏览器使用 `GET /api/home/cockpits/:id/open?share_id=<share_id>`。
  服务同时检查目标归属和分享读取权限，经目标 OC 自己的登录保留
  `share/share_intent=import/share_instance`；没有浏览器地址返回 409，不退回官方 OC。
- 客户端连接与设备授权仍须使用既有人工流程；只在目标实例身份匹配后进入此分享的本地预览。
  下载副本/保存预览回执不等于导入 Project/Team，最终接受仍需人工确认。
- 私有轻量端不恢复 Team 治理；预览后可把同一分享、同一实例交接给客户端继续。

```powershell
npm --prefix official\site run check:account
npm --prefix official\site run test:sharing
```

浏览器测试复用仓库既有 Playwright 工具链；真实 Cookie HTTP 与真实加密仓库，不替换分享业务处理器。

### Python ↔ Node 组合验收 fixture

先 `npm run build`，再从仓库根执行：

```powershell
node official\identity\tests\support\sharing-python-center.mjs '<fixture-json>'
```

唯一命令行参数是一整个 JSON（Python `Popen` 可直接把 `json.dumps(fixture)` 作为一个 argv）：

```json
{
  "root": "official\\identity\\.validation-state\\python-center",
  "sender": {"id": "python-sender", "publicKeyPem": "<Ed25519 SPKI PEM>"},
  "recipient": {"id": "python-recipient", "publicKeyPem": "<Ed25519 SPKI PEM>"}
}
```

root 相对当前 cwd 解析，必须是仓库内专用测试子目录；不自动删除，由调用方结束后清理。
可选 `master_key_b64` 为 32-byte canonical base64；同 root 重启必须显式复用此 key，
否则首次启动使用内存随机 key，不把主密钥写入磁盘或 stdout。
双方还可选 `issuer/subject/email/display_name`；默认 issuer 为 `https://identity.sharing-fixture.test`，
subject 为 `sharing-python-sender` / `sharing-python-recipient`，输出包含实际规范化身份。

脚本复用既有 `seedInstance`、真实 `FileHomeRepository`、`FileSharingRepository` 与 production
`SharingHttp/SharingService/SharingInstanceAuthenticator`，只绑定 `127.0.0.1:0`，不构造假 sharing 响应，
不连接外网，也不进入 `*.test.mjs` 默认发现。stdout 恰好一行：

```json
{"origin":"http://127.0.0.1:<随机端口>","sender":{"account_id":"acct_…","instance_id":"python-sender","issuer":"…","subject":"…","email":"…","display_name":"…"},"recipient":{"account_id":"acct_…","instance_id":"python-recipient","issuer":"…","subject":"…","email":"…","display_name":"…"}}
```

Python 应使用 `stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE`，
读完该行再用真实 `SignedSharingClient` 请求；保持 stdin 打开。
stdin EOF/close 或 SIGINT/SIGTERM 时关闭 HTTP 服务退出，错误仅输出 stderr。
此 fixture 不运行 WorkOS/claim/activation；仅用共享测试播种建立真实 Home 账号和 ready 实例。
若要测 Cookie mutation，同源 `Origin` 固定为既有 HTTP 测试使用的 `https://official.example.test`。
