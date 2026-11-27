---
doc: report
report_kind: handoff
title: "官方 Sharing 后端：本机开发验证与客户端交接"
status: in-progress
owner: architect
workitem_ref: "workitem://one-creator/wi_20261126"
summary: "已完成官方 Sharing、账号 Web 轻量信箱、存储预算与受控包清理；identity 68/68、账号 DOM/真实 API 8/8；官网全量另有两项 Windows Bash 路径失败，未部署。"
---

# 官方 Sharing 后端交接

> 2026-11-27追补已补齐官网链接页、受限内容预览和目标 OC 导入接入。
> 本文保留首轮专题交付记录；涉及“仅信封/下载”“未新增分享协议”等首轮限制，
> 以及68/8项旧计数，应以[主交接最新补齐章节](report-handoff.md#官网链接分享与导入接入追补2026-11-27)为准。
> 新增行为仍不代表已部署或已开放匿名分享。

日期：2026-11-26。分支保持 `feat/product-evolution-20261126`。
本包实现与本机验证完成；整个工作项仍在组合验证，故文档状态保持 `in-progress`。

## 1. 修改边界与交付

首轮仅修改 `official\identity` 和本报告；后续按主控授权补充 `official\site` 的 account 专属页面代码和测试。
未修改 BYOC、operations、Python/private Account、frontend/workspace 或仓库 Python 组合根；
未切分支、stash、commit、push、部署或调用线上服务。

| 文件面 | 交付 |
|---|---|
| `official\identity\contract\sharing.ts` | 冻结 DTO、schema 与公开预算 |
| `official\identity\src\sharing\config.ts` | 默认关闭；Home 前置条件；32-byte 严格标准 base64 主密钥 |
| `official\identity\src\sharing\file-store.ts`、`repository.ts` | 独立加密状态/包；原子提交；跨进程锁；重启恢复与 fail-closed |
| `official\identity\src\sharing\auth.ts` | Ed25519 六行原始字节签名验证；绑定 Home owner；持久 nonce |
| `official\identity\src\sharing\service.ts`、`http.ts`、`errors.ts` | 七条固定 API、收发 ACL、幂等查单、分页、到期/撤回 |
| `official\identity\src\config.ts`、`server.ts` | 在既有 identity/Home 进程中装配可选 sharing，没有新增端口或账户系统 |
| `official\identity\tests\sharing*.mjs` | 20 项存储/服务/签名/预算/维护测试与 4 项真实 identity HTTP 集成测试 |
| `official\identity\README.md`、`sharing.env.example` | 配置、协议、保留/备份、边界及本机验证说明 |
| `official\site\account\SharingMailbox.tsx`、`api\sharing.api.ts`、account CSS/HomeApplication | 后续获授权的 Cookie 官方信箱、下载/撤回及错误恢复；不修改 BYOC/operations |

为在本 Windows 环境复用真实 Home 仓库完成 HTTP 验证，补充了直接相关的平台兼容：

- Home state/backup 的 POSIX mode 检查和目录 fsync 仅在非 Windows 执行；
  Windows 必须由运营配置私有 NTFS ACL，不能把 Node 的 mode 位冒充 ACL 检查。
- 三个既有 HTTP 测试以 `fileURLToPath` 生成 Node 入口路径，避免 Windows 的 `/C:/…` 错误。
- 既有 Home/backup 的 POSIX mode 断言仅在可表达该权限的平台执行，其他持久、签名、备份与恢复断言保留。
- 没有改变 Home schema（仍为 `/6`）、账户/会话/认领语义或 POSIX 权限策略。

## 2. 身份、人工确认与客户端 owner 比对

- 复用 `HomeRepository.accounts/instances`、已认领实例 `publicKeyPem` 与 `oc_home_session`。
- 实例必须持久状态为 `ready`、持有 Ed25519 公钥、其 `ownerAccountId` 仍在 accounts 中。
- 发送主体只取这个绑定 owner，payload 的 `sender` 等未知字段直接拒绝。
- **`status.account.id` 正是该实例绑定的 `ownerAccountId`；`status.instance_id` 是实际验证的实例 ID。**
  账号含 `{id,email,display_name}`。Cookie 账号的 `instance_id` 为 `null`。
- 私有 client 必须先验证当前人类的 issuer+subject 与 pairing binding 的 owner 匹配，
  再比对 status 的 account ID/instance ID；不能用邮箱或“管理员”身份冒充 owner。
- 中心验证的是实例签名和实例对精确版本的人类确认声明，不声称证明真人物理点击。
- Authorization/Bearer/Agent token 一律不是分享凭据；不在分享 API 上转换为用户权限。

**发送只支持实例签名。** 官方 Cookie 支持 status、inbox/sent、详情、下载、查单与本人撤回，
不提供 Cookie Send。Cookie 撤回同时要求 JSON、`Sec-Fetch-Site: same-origin`、
严格匹配 `OC_HOME_PUBLIC_ORIGIN` 的 `Origin`；不放行 CORS。

## 3. 固定 HTTP 合同

所有响应 `Cache-Control: no-store`。没有重命名用户冻结的字段或路由。

| 请求 | 成功结果 |
|---|---|
| `GET /api/sharing/status` | `{enabled,account,instance_id,limits}` |
| `POST /api/sharing/send` | 201 新接受 / 200 重放；`{item:ShareRecord,replayed:boolean}` |
| `GET /api/sharing/mailbox?folder=inbox\|sent[&cursor=&limit=]` | `{schema:'oc.share-mailbox/1',folder,items,next_cursor}` |
| `GET /api/sharing/item?share_id=…` | `{item}` |
| `GET /api/sharing/package?share_id=…` | `{package_base64,digest,size}` |
| `GET /api/sharing/send-status?intent_id=…` | `{state:'accepted',item}` / `{state:'not_found'}`，只查当前 owner 的意图 |
| `POST /api/sharing/revoke` JSON `{share_id}` | `{item}`；仅原发件账号，重复撤回返回第一次撤回时间 |

`ShareRecord` 保留冻结字段：

```text
id,sender_account_id,source_instance_id,recipients,subject,body,
package_digest,package_size,created_at,expires_at,revoked_at,
draft_id,draft_revision,intent_id
```

Send 必需字段：

```text
intent_id,draft_id,draft_revision,recipients,subject,body,
package_base64,package_digest,human_confirmation
```

`expires_in_days` 可省略，默认 7，范围 1–30；revision 为正整数。
`intent_id/draft_id` 非空、至多 256 字符、不可含 ASCII 控制/空白。
`human_confirmation:{draft_revision,package_digest,confirmed_at}` 必须匹配本次包与 reviewed revision。
时间接受 ISO-8601（支持 Python 微秒及 `Z` / `+00:00`），新发送接受时为 ±300 秒窗口。
中心不解析 opaque 包，不做解压、执行、依赖展开或到私有地址的请求。

预算：

- 最多 10 个去重后仍必须由调用方明确提供的不重复、已存在官方账号 ID；未知收件人拒绝整个发送。
- subject 最多 160 Unicode code points，body 最多 65,536 UTF-8 bytes。
- 包最多 8,388,608 bytes；标准 base64 必须规范、带必要 padding、无空白，不接受 base64url 替代。
- 原始 JSON 请求最多 12,582,912 bytes；Content-Length 和 chunked streaming 均限制。
- `package_digest` 为小写 SHA-256 hex，并与解码后的完整包实际摘要一致。
- 分页默认 20、最大 100；cursor 绑定当前账户、folder 和已授权结果中的锚点，原样带回即可。
- 未知 JSON 字段、未知或重复 query 字段拒绝；`GET` 必须没有 body。

## 4. Python transport 对接样例

复用私有实例已有 Ed25519 私钥对象，不新增密钥对、不用 Agent token，不上传未确认的草稿。

```python
import base64
import hashlib
import json
import secrets
import time
from datetime import datetime, timezone


def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def encode_json(payload: dict) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def sharing_headers(private_key, instance_id, method, pathname_and_search, raw=b""):
    timestamp = str(int(time.time()))
    nonce = b64url(secrets.token_bytes(24))
    message = "\n".join((
        "oc.sharing-request/1",
        method.upper(),
        pathname_and_search,
        timestamp,
        nonce,
        hashlib.sha256(raw).hexdigest(),
    )).encode("utf-8")  # 六行，无末尾换行
    return {
        "x-oc-instance-id": instance_id,
        "x-oc-timestamp": timestamp,
        "x-oc-nonce": nonce,
        "x-oc-signature": b64url(private_key.sign(message)),
    }


def send_payload(package_bytes, recipient_id, intent_id, draft_id, reviewed_revision):
    digest = hashlib.sha256(package_bytes).hexdigest()
    return {
        "intent_id": intent_id,
        "draft_id": draft_id,
        "draft_revision": reviewed_revision,
        "recipients": [recipient_id],
        "subject": "明确 review 后的主题",
        "body": "明确 review 后的正文",
        "package_base64": base64.b64encode(package_bytes).decode("ascii"),
        "package_digest": digest,
        "expires_in_days": 7,
        "human_confirmation": {
            "draft_revision": reviewed_revision,
            "package_digest": digest,
            "confirmed_at": datetime.now(timezone.utc).isoformat(),
        },
    }
```

发送时先固定 `raw = encode_json(payload)`，对实际 `"/api/sharing/send"` 和这些 raw bytes 签名，
HTTP client 使用 `content=raw` / `data=raw`，设置 `Content-Type: application/json`。
**不要签名后再用 `json=payload` 触发另一轮序列化。**
GET 使用 `raw=b""`，query 顺序与 `%` 转义必须与真正发出的 URL 一致。
官方 URL/target 由受信连接配置构造，不允许信封提供任意中心到私有实例的回调 URL。

建议流程：

1. 私有端先核实当前交互人类与 pairing owner 的 issuer+subject，不匹配即本地拒绝。
2. 签名 GET status，校验 `account.id == binding.account.owner_id` 与正确的 `instance_id`。
3. 人类最终确认后持久化最初 `reviewed draft_revision`、精确正文/收件人/包与 intent；
   本地后续状态 revision 增加不能替换这个 reviewed revision。
4. 签名 Send；网络超时/丢响应先用**新 nonce**按同一个 intent 查单。
5. 已 accepted 直接采纳原 `item`；not_found 才以同业务意图重试。重试仍使用原 reviewed revision。

幂等摘要包含 draft ID/revision、排序后的收件人集合、subject/body、包 digest/size、expiry 天数；
**不含 `human_confirmation.confirmed_at`、运输 nonce 或来源实例 ID**。
重新人工确认可刷新时间而不产生虚假 409。已接受的同内容迟到重试可返回原记录，即使旧确认已过期，
因为它不会再次接受/投递新内容。修改任何冻结业务内容则为 409，不静默覆盖旧发送。

常见错误：

| HTTP / code | 客户端处理 |
|---|---|
| 503 `sharing_disabled` | 明确显示中心未配置，不伪装为空信箱或发送成功 |
| 401 `invalid_instance_signature` / `sharing_signature_expired` | 校验绑定、密钥、实际字节/URL、时钟，不退回 Agent token |
| 409 `sharing_nonce_replayed` | 新 nonce；业务 intent 不变 |
| 409 `sharing_intent_conflict` | 保留旧结果，提示业务内容冲突，不能盲目复用同 intent 覆盖 |
| 400 `human_confirmation_expired` | 未接受的新发送需要重新交互确认，冻结业务内容不变时可刷新时间 |
| 400 `unknown_recipient` / `invalid_package_base64` / `package_digest_mismatch` | 显示输入/包问题，未接受的意图查单仍为 not_found |
| 413 `sharing_package_too_large` / `sharing_body_too_large` / `sharing_json_too_large` | 明确超限，不截断 |
| 404 `share_not_found` | 不暴露其他账号的信件是否存在 |
| 410 `share_revoked` / `share_expired` | 禁止新下载，仍可显示授权信封及不可召回说明 |
| 503 `sharing_storage_busy` / `sharing_storage_unavailable` | 有界重试/运营排障，绝不明文降级或静默重建损坏状态 |

## 5. 加密与持久性

```text
OC_HOME_STATE_DIR
  home-state.json            # 既有 accounts/instances/sessions；不写入分享正文或包

OC_SHARING_STATE_DIR
  sharing-state.enc         # 所有信封/正文、幂等摘要、nonce 摘要全部加密
  packages
    share_<opaque id>.enc   # 单包单独加密
```

- Node built-ins：AES-256-GCM，主密钥经 HKDF-SHA256 派生独立 state/package key，
  每次写入随机 96-bit IV；AAD 绑定 schema、用途和包 ID。
- 落盘不含明文 subject、body、包字节/包 base64 或收发账号索引；文件名仅有随机 share ID，
  明文 envelope 只有 schema、IV、tag、ciphertext。文件大小/时间等侧信道仍存在。
- 整个读改写在排他文件锁下重新从磁盘加载；不同 repository 对象/worker 不使用陈旧缓存。
- 包先 fsync+原子 rename，最后索引 fsync+原子 rename 为接受提交点；POSIX 同步父目录。
  Windows 不支持该目录 fsync 语义，仍同步文件并 rename；本机验证是进程重启，不是断电实验。
- 未提交事务不发布信件；崩溃遗留的加密 orphan/staging 在持锁重启时清理。
  索引丢失而包仍在时 fail closed，不初始化为空然后删除用户包。
- 活锁最多等 1 秒后 503；退出 PID 的主锁可恢复，并复核随机锁 token 防止误删替代写者的活锁。
  损坏锁、PID 复用或 recovery guard 遗留保持 fail closed，由运营停进程确认后清理。
- 不依赖索引明文 checksum 充当密码学完整性；错误主密钥、GCM tag/ciphertext 篡改、
  包文件对换都被拒绝。

这不是 E2EE/零知识：官方进程持有解密密钥。外部网络仍需 HTTPS。
官方从不主动请求任意私有实例。

## 6. 配置、备份与已知限制

必须已有有效 Home 配置，再设置：

```text
OC_HOME_ENABLED=1
OC_SHARING_ENABLED=1
OC_SHARING_STATE_DIR=C:\oc-state\sharing
OC_SHARING_MASTER_KEY_B64=<标准 padded base64，解码恰好 32 random bytes>
```

主密钥本地生成命令（输出不得提交）：

```powershell
node -e "console.log(require('node:crypto').randomBytes(32).toString('base64'))"
```

完整可选项见 `official\identity\sharing.env.example` 与 README。
没有显式 enabled 时返回 `enabled:false` / 503；显式启用但缺 Home/目录/key 或 key 非规范时拒绝启动，
不会生成临时密钥、明文后备存储或绕过重放检查。

运营/测试机待验收：

1. 私有目录权限：POSIX 0700 / 文件 0600；Windows 由 NTFS ACL 限定服务身份。
   本包不会声称 Node 的 mode 能验证 NTFS ACL。
2. 备份时停写，同时备份整个 sharing 目录与独立密钥；既有 Home backup 不含 sharing。
   恢复旧快照可能回退 nonce/撤回/已接受意图，至少等待 300 秒窗口并核对备份后接受/撤回事实，
   不能声称恢复旧备份自动恢复之后的业务事实。
3. 撤回/到期仅阻止未来下载；双方授权列表/详情保留信封和正文，已下载副本无法召回。
   首版不自动物理删除；现有显式维护 CLI 只清合格包，不清原信封或正文，见后续收口章节。
4. 单个加密索引序列化上限 64 MiB，同时保留的 live nonce 上限 100,000；满时 503。
   后续已增加全局/每发件账号字节与条目预算及受控包清理，见第 9 节；
   仍无数据库索引、自动保留期任务或在线密钥轮换。
5. sharing repository 有跨进程锁，不等于旧 Home 仓库支持多副本并发；
   仍按单个 identity/Home 服务进程部署，不在本包偷偷扩展 Home 多写者协议。
6. Linux/POSIX、测试部署机 HTTPS 边缘、真实 WorkOS/账号认领与完整 Python/UI 组合验收
   仍由主控/用户 review 后的测试机处理，本包没有在线验收或生产变更。

## 7. 实际验证记录

仓库根执行。首次 build 按任务要求先运行，确实失败后才安装 manifest 已有的工具依赖：

| 命令 | 实际结果 |
|---|---|
| `npm --prefix official\identity run build`（首次） | 失败：`tsc` 不存在，exit 1 |
| `npm --prefix official\identity ci --ignore-scripts --no-audit --no-fund` | 成功，恢复 3 个既有开发依赖；未新增依赖/改 manifest |
| 随后 `npm --prefix official\identity run build` | 成功 |
| 定向 `node --test official\identity\tests\sharing.test.mjs official\identity\tests\sharing-http.test.mjs`（迭代执行） | 加密/服务与实际 HTTP 测试通过；最终分享项共 18 项，包含在下面全量结果中 |
| `npm --prefix official\identity test`（平台兼容完成后最终执行） | **62 tests / 62 pass / 0 fail / 0 skipped**，包含完整 build；约 4.26 秒 |
| `git --no-pager diff --check -- official\identity` | 通过 |

为使既有 `tmpdir()` 测试也只在项目内生成数据，全量命令实际以如下环境运行：

```powershell
New-Item -ItemType Directory -Force official\identity\.validation-state | Out-Null
$env:TEMP=(Resolve-Path official\identity\.validation-state).Path
$env:TMP=$env:TEMP
npm --prefix official\identity test
```

早期基线在本 Windows 上因 mode/入口 URL 问题失败并留下测试 listener，已停止后完成上述窄修正。
另有一次既有 preview cookie 测试出现 60/61：断言用固定 `x` 替换 base64url 最后字符，
可能只改变未使用 padding bits 而不改变解码签名。该测试单独复跑 3/3，
随后两次全量分别 61/61 与最终新增锁竞态测试后的 62/62。
本包未为掩盖该已存在的概率性断言问题修改 preview 的验签逻辑或该断言。

新增验收覆盖：

- 真正的 AES 加密落盘无正文/包明文；错误 key、状态/包 tamper、包 context 对换。
- 持久重启后 inbox/item/package/send-status 一致，Home state 未写入分享数据。
- 实例签名精确六行、空 GET 摘要、method/path/query 顺序/原始 body 篡改、
  时间窗、未知/inactive/unowned 实例、非法 header/base64、重启 nonce 重放。
- 收件/发件/陌生账号 ACL、未知收件人、拒绝 sender 伪造/Agent token/Cookie Send。
- 160 字符 Unicode、64 KiB UTF-8、8 MiB 包实际通过；超限、非规范 base64、
  12 MiB declared/chunked HTTP、非法 JSON/UTF-8 被拒绝。
- 同意图并发发送只有一个接受记录；新 nonce 重试、刷新确认时间、丢 HTTP 响应后查单恢复，
  不同业务内容 409。
- 到期/撤回禁止新包下载；列表/详情证据保留、撤回首次时间稳定、下载副本不可召回。
- 真正的子进程 identity server + loopback HTTP + Home FileRepository + Ed25519 往返，
  包括 Cookie 读、同源撤回、停止/重启后的 nonce 与 accepted/revoked 持久状态。
- 多 worker 读改写不丢状态；事务失败不发布包；死锁恢复不误删替代活写者锁。

所有本机测试服务均已停止，项目内验证残留已清理；未留下长期服务器或在线任务。

## 8. Python ↔ Node 真实组合验收入口（后续同任务补充）

新增 `official\identity\tests\support\sharing-python-center.mjs`，不进入 `tests\*.test.mjs` 默认发现。
启动方式及完整 fixture JSON 见 identity README 的“Python ↔ Node 组合验收 fixture”。
唯一 argv 是 JSON：`{root,sender:{id,publicKeyPem},recipient:{id,publicKeyPem},master_key_b64?}`。
root 必须在仓库内专用子目录；若需同 root 重启，由调用方显式传入并复用同一个测试 master key。
可选双方 `issuer/subject/email/display_name`；stdout 返回实际规范化后的身份。

复用既有 `seedInstance`、真实 Home FileRepository、AES SharingRepository 与 production
`SharingHttp/SharingService/SharingInstanceAuthenticator`，只监听 `127.0.0.1` 随机端口。
stdout 恰好一行 `{origin,sender:{account_id,instance_id,issuer,subject,email,display_name},recipient:{…}}`；
错误仅 stderr。调用方保留 stdin pipe，关闭它或发送终止信号时退出；不调用外网。
不运行 WorkOS/claim/activation，只有测试播种，没有替换 sharing 处理器或修改冻结 API。

本机执行 `npm --prefix official\identity run build` 成功，随后以 Node 父进程进行一次真实 HTTP 冒烟：
签名 status → send → send-status → 收件 inbox → package，确认 AES 文件不含明文，
stdout 仅一行、stdin EOF 退出 0；同 root+key 重启后账号 ID 与 accepted 记录保持一致。
本次不是 Python client 验收：真实 `SignedSharingClient + Account + Project` 的组合测试仍由主控实施。

## 9. 官方存储预算与受控清理收口

不改变冻结的 ShareRecord、任何 HTTP DTO、签名字节或持久 schema；sharing state 仍为 `/1`。
没有新增自动删除保证，没有把信封正文替换成空字符串冒充原内容。

| 配置 | 默认 | 校验 |
|---|---:|---|
| `OC_SHARING_STORAGE_MAX_BYTES` | 10737418240（10 GiB） | 正的安全十进制整数 |
| `OC_SHARING_SENDER_MAX_BYTES` | 536870912（512 MiB） | 同上 |
| `OC_SHARING_SENDER_MAX_ITEMS` | 1000 | 同上 |

拒绝空值、0、负数、符号、小数、科学计数法、前导 0、空白及超安全整数。
主控的 compose 若需可调值，应按需透传这三个变量；不透传则使用默认，本包不改 compose/Nginx。
`OC_SHARING_STATE_DIR` 允许 Home 下独立子目录，兼容主控的既有持久 mount；
未启用 sharing 时不会为 sharing 创建目录或增加 mount 要求。

### 9.1 计量与接受边界

- 全局是加密索引文件＋受管包文件的实际字节数；未引用但仍存在的受管包也占全局空间。
  临时锁、文件系统分配/journal、原子索引重写的暂存空间另留容量，建议至少额外 256 MiB，
  还需考虑同 mount 的 Home 和运营文件。
- 账号计量为每行 StoredShare JSON 的 base64 大小上界（预留将来的撤回时间）＋该账号实际加密包大小。
  正文/信封不是免费旁路；8 MiB 裸包的加密 base64 文件约 10.7 MiB。
- 新发送额外保留全局预算 10%（上限 32 MiB）给 nonce/撤回控制写入，避免常规配额满后无法记录撤回。
  控制状态增长本身仍受全局总预算与 64 MiB/100,000 nonce 既有上限约束。
- 所有检查均在原排他锁内，读磁盘最新状态后、任何新包写入前完成。
  超限 413：`sharing_total_storage_exceeded`、`sharing_sender_storage_exceeded`、
  `sharing_sender_items_exceeded`；没有部分信封或因超预算产生的孤儿包。
- 同意图回放不增加行/包，也不重写未变更索引；新运输 nonce 的安全事实仍须保存，不重复扣业务包额度。
  并发争用最后一个条目时，只有一个新意图可接受。
- 全局调低至既有用量以下不销毁数据，只允许不增长的控制状态写入；新发送拒绝。
  正常操作仍需监控卷容量，不承诺操作系统磁盘空间预分配。
- 到期/撤回信封仍计入条目预算；包清理只释放对应包字节，不释放查单/撤回记录的条目额度。
  达到保留条目预算后必须由运营显式调整，或后续另审归档/保留策略，不能静默抹掉接受事实。

### 9.2 运维 dry-run / confirm runbook

入口：`official\identity\src\sharing\maintenance.ts`，构建后 `dist\src\sharing\maintenance.js`。
不引用全局 Home/WorkOS 配置、不读取 Home、不初始化新 sharing 状态、不执行普通启动 orphan 回收。

1. 仅在用户 review 后的测试机/受控运营环境执行；先停止 identity 写入，核对系统时间。
2. 备份 sharing 目录与独立密钥；逻辑 Home backup 即使 sharing 在其子目录中仍不包含分享数据。
3. 保留已有 `OC_SHARING_STATE_DIR` 和 `OC_SHARING_MASTER_KEY_B64` 私密环境，不把 key 传入 argv/日志。
4. 仓库根运行并审阅：

   ```powershell
   node official\identity\dist\src\sharing\maintenance.js --dry-run
   ```

   无参数同样只 dry-run。结果包含 opaque share_id、expired/revoked 原因、可回收文件字节，
   没有正文、包、账号邮箱或密钥。
5. 确认候选正确，再显式执行同入口 `--confirm`，之后再次 dry-run 复核。
   容器中的对应入口为镜像 `/app` 内 `node dist/src/sharing/maintenance.js --dry-run` / `--confirm`。
6. CLI 拒绝其他/重复参数，不能传目录遍历、glob 或“清理所有”目标。
   它只删除认证索引中明确已过期/撤回、路径 ID 合法、regular/no-symlink/no-hardlink、
   通过 AES 与包摘要检查的单个文件，逐个 unlink，不递归删目录、不清 Home。
7. 干跑不改索引/包；confirm 也不改原信封、正文、nonce、intent 或撤回事实。
   活跃包、未知文件和未被索引引用的文件都不属于该 CLI 清理对象。
8. 中途 I/O 故障可能只完成部分合格文件删除；重跑 dry-run 可看到 `already_missing_count`，
   再 confirm 幂等完成。原 API 继续返回 accepted/详情与 410，不会重新激活已撤回/到期包。

本轮只在生成的 fixture 上执行过 dry-run/confirm，未清理任何用户或线上数据。
仍没有信封正文物理删除、自动保留期任务、备份副本回收或 E2EE 保证。

## 10. 官方账号 Web 轻量信箱收口

在原 My OC 列表下增加 account 专属 React 组件，未修改 account.html 的启动/品牌壳，
未修改 BYOC、operations、全站 JS/CSS 或任何新桌面协议。

- Cookie status → inbox/sent 有界分页 → 详情；不依赖实例健康或拥有实例。
- 稳定账号 ID 可复制；剪贴板拒绝时显示手动选择复制，不谎报成功。
- 主题、正文、收发账号 ID 都是 React 文本节点；真实恶意 HTML fixture 不产生 img/script 节点或执行。
- 只有用户点下载才 GET package，浏览器验证 base64、长度与 SHA-256 后交给浏览器下载。
  无预取、无 Cookie Send，不把下载说成安装/导入。
- 到期/撤回标签、绝对时间、禁下载与不可召回说明；发件人二次确认后发同源 JSON revoke。
- 引导回本人 OC「用户中心 → 收件箱」预览导入。只用现有官方 OC launcher；
  没有构造未支持的 inbox 深链、私有业务汇总或桌面协议。
- disabled/503、网络、无权限、会话变化与协议错误均保留明确错误/重试入口，不 catch 成空列表。
  请求有 30 秒有界超时；账户切换的 status ID 不匹配会拒绝加载旧账户命名空间。
- 原登录、实例/认领、套餐和功能 Sheet 代码不变。账号页旧“官方只保存账户和套餐”的绝对文案
  改为说明明确发送的分享也由官方保管，未发送工作留在 OC。

新增 `account-sharing.test.mjs`（3 项 API 客户端契约）与 `account-sharing.browser.mjs`
（1 个真实浏览器父测试＋4 个场景），合计 8/8：
无实例收件、ACL、HTML 文本、复制、显式真实字节下载、到期/撤回、390px 无溢出、
原 OC launcher、同源真实撤回、真实 disabled HTTP 与网络故障恢复。
分享 HTTP 使用 production SharingHttp/Service/Authenticator + Home FileRepository + AES 文件，
不是假 sharing handler；网络故障仅在故障场景注入中断。

验证命令：

```powershell
npm --prefix official\identity test
npm --prefix official\site run check:account
npm --prefix official\site run build
node --test official\site\tests\account-sharing.test.mjs official\site\tests\account-sharing.browser.mjs
npm --prefix official\site run test:browser
npm --prefix official\site test
```

本轮已观测 identity **68/68**、账号 DOM/API **8/8**、account typecheck 和 Vite build 通过。
最终另定向验证预算配置的尾换行/空白拒绝：
`npm --prefix official\identity run build` +
`node --test --test-name-pattern="sharing budgets" official\identity\tests\sharing.test.mjs`，
**1/1 通过**；没有新增依赖。
既有 `test:browser` 同样通过，覆盖原登录、空实例、套餐/功能 Sheet、实例认领与自动继续、
服务器认领、connect chooser、双语和 390px，确认新增信箱没有破坏这些路径。
旧 browser harness 未提供 sharing 上游，所以其几次 `/api/sharing/status` 出现 loopback
ECONNREFUSED 日志；新增组件明确显示错误而非空信箱，原账号回归仍通过。
新分享行为不以该旧 mock harness 作证，而由上述独立真实 HTTP/存储 DOM 测试验证。
站点全量为 **64 pass / 2 fail / 1 skip（67 tests）**：
两项 `release-candidate-publication.test.mjs` 在 Windows 将 `.sh` 路径传给 Bash 后丢反斜线，
报 `C:Users…publish-staging-candidate.sh` / `install-staging-candidate.sh: No such file`；
属于主控拥有的既有发布运维范围，本包未修改它们。另一个 skip 明确因为真实原生工件缺失。
不把这些失败宣称为全量通过，也不让它们掩盖新信箱的独立 DOM/真实 API 证据。

## 11. identity 镜像构建入口核对

仓库已有 `official\identity\Dockerfile`，构建上下文就是 `official\identity`，
两阶段构建并使用可覆盖的 `ARG NODE_IMAGE`；当前检入的默认值已带 `@sha256:…`。
不新增第二套 Dockerfile，不声称本包验证了该 digest 的来源、新鲜度或 operator 审批。

测试机应先由 operator review 并准备允许的 digest-pinned Node 基镜像，再显式覆盖现有参数：

```powershell
# 以下是交接步骤，本轮未执行。不要替换成浮动 tag 或报告虚构的 digest。
if ($env:OC_REVIEWED_NODE_IMAGE -notmatch '^node:[^@\s]+@sha256:[a-f0-9]{64}$') {
  throw 'Set the operator-reviewed digest-pinned Node image first'
}
if (-not $env:OC_REVIEWED_SOURCE_REVISION) { throw 'Set the reviewed source revision first' }
docker image inspect $env:OC_REVIEWED_NODE_IMAGE
if ($LASTEXITCODE -ne 0) { throw 'Approved base image must already be prepared by the operator' }
docker build --pull=false --build-arg "NODE_IMAGE=$env:OC_REVIEWED_NODE_IMAGE" `
  --build-arg "SOURCE_REVISION=$env:OC_REVIEWED_SOURCE_REVISION" `
  -t contextoctopus/official-identity:sharing-review -f official\identity\Dockerfile official\identity
```

`--pull=false` 不被描述为完整离线构建保证；npm ci/构建缓存与外部依赖允许策略由测试机 operator review。
本包没有运行 Docker build、pull、push、compose 或任何部署命令。
新增维护入口随已有 Dockerfile 的 `COPY src` / `tsc` 进入镜像 dist，不新增运行时依赖。
