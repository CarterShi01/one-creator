---
doc: report
report_kind: handoff
title: "BYOC 官网私有云部署工作包交接"
status: in-progress
owner: architect
workitem_ref: "workitem://one-creator/wi_20261126"
summary: "交付BYOC主线及显式独立密钥的AES-GCM备份/恢复纵切；native本轮41项、Web脚本18项通过并实际构建18页手册；保留默认/自动回退明文ZIP，真实云与完整发布门禁待后续验收。"
---

# BYOC 开发交接

日期：2026-11-26。范围：`official/site`、必要 native 定向修复/合同测试及安装/手册/设计文档；
同任务补齐 `frontend/web/scripts/build-handbook*` 的文档构建注册/直接相关测试，不改产品 UI。
已先读本工作项的 `outputs/private-deployment-and-surfaces.md` 与 `context/plan.md`。

## 1. 交付结论与边界

本轮不是研究建议：官网已经有可操作的准备表单、命令生成/复制、步骤推进/回退、
本地断点续接、失败分型、客户端深链接和受确认约束的恢复命令生成，并运行真实
DOM 浏览器测试及本地 Bash 命令执行测试。

- **已有机器是主线**：腾讯云、阿里云、百度智能云或其他 Linux 机器；填写公网 IPv4
  或合法 DNS，域名可选。新文案明确这是完整私有 OC 实例部署，**不是本机 Agent 托管**。
- **部署模板是另一条诚实入口**：可查看官方机器/网络指南并回到通用主线；明确尚未
  发布厂商模板、镜像、云 API 或购买服务。不索取 AK/SK 或长期 SSH 私钥。
- 新装必须使用完整匹配的获批 catalog。**本仓库 source-only 默认仍为 unavailable**，
  没有伪造可用发行或放开未验签/未确认目录。准备和已有实例续接仍可用。
- 进度是浏览器本地的**用户自查记录，不是官网实时监控/机器检测/认领回执**；
  官网页面不自动访问用户输入的 host。外部可达、证书、归属、业务恢复均需真实证据。
- 没有执行真实云 API、SSH 登录、云部署、购买、公开分享或上传用户数据；
  没有修改 `official/identity`、`official/site/account`、Account、workspace 导航、
  Web/mobile UI、组合根或 vendor。没有 switch/stash/commit/push/回滚。
- 不重建 Docker/云 PaaS。安装器、Caddy IP/domain edge、claim、updater、backup、
  restore 继续使用现有 native 实现。
- 后续批准的自助运维安全收口已增加**可选**加密备份/恢复，详见第7节；没有改写任何用户/
  线上备份。默认 ZIP 与自动更新的本地 `pre-update` 明文回退语义不变，不宣称全部备份已加密。

## 2. 精确文件改动

| 文件 | 实际改动 |
|---|---|
| `official/site/src/private-cloud.js`（新增） | 固定云商指南、Linux target、步骤/失败码；公网 IPv4/IDNA DNS 校验；shell 单参数引用；HTTPS/客户端链接、health/restore 命令；有限期部署记录的校验与续接。 |
| `official/site/src/server-install.js` | 保留 v2 catalog 合同；完整 catalog binding；先校验 bootstrap SHA-256 再 sudo、显式 `--host` 的命令；两条部署路径、六阶段交互、自查提示、本地续接/清除、失败恢复、已安装实例跳过新装、restore 路径和破坏性确认。步骤切换有焦点续接。 |
| `official/site/scripts/server-downloads.mjs` | 保留目录/有界常规文件/单链接/字节摘要/public proof 门禁；补齐 signature 文件公开验证证据必须有合法摘要、无重定向且 immutable。 |
| `official/site/index.html`、`official/site/src/main.js` | 将服务器入口接到 BYOC；删除“一行即自动安全可用”的保证；明确不是 Agent 托管；仅要求公网 TCP 80/443，不再指导暴露 8443；容量按实际工作负载测试。 |
| `official/site/src/styles.css` | 表单、阶段、自查/错误、长命令、按钮和小屏样式，沿用现有品牌/暗色变量。 |
| `official/site/tests/private-cloud.test.mjs`（新增） | IP/DNS/IDNA/注入/保留地址、链接、恢复路径/引用、记录边界和过期/篡改测试。 |
| `official/site/tests/server-install.test.mjs` | 目录/签名公开证据/完整 binding/未发布门禁；真实 Bash 执行命令：正确字节及 host argv、摘要错误、HTML、下载非零退出。测试夹具位于项目目录并清理。 |
| `official/site/scripts/test-browser.mjs` | 用现有 Playwright 跑三家指南/模板边界、目标/host 验证、完整阶段、重载/错误续接、目录失效和恢复、无目录的已有实例续接、深链接、restore、剪贴板/存储拒绝、320px 中文、无任意探测/安装 cookie 等。 |
| `deployment/native/state.py` | 两处必要输入修正：拒绝 multicast IPv4；IDNA 转码后再次检查 DNS 总长不超过 253。 |
| `deployment/native/server.py` | 初轮修正回退数据保证；本阶段增加 keygen/verify/key-file、root持钥的私有stdin传递、恢复前预检和UTF-8 CLI输出。未重构自动更新/内部回退控制流程。 |
| `deployment/native/backup_crypto.py`（新增） | 复用 cryptography 和 portable 边界，提供版本化、有大小上限的流式 AES-256-GCM 容器；私密32字节key生成/读取、树内key拒绝、认证后临时明文交接及定向清理。 |
| `deployment/native/lifecycle.py`、`deployment/native/__main__.py` | 旧 plain ZIP 路径不变；显式 key-file 才加密，新增只读 verify/keygen；完整认证后才进入原 ZIP 校验/restore，隐藏且有界的进程间密钥输入不对用户宣传。 |
| `deployment/native/tests/test_encrypted_backup.py`（新增） | 20项真实临时备份/SQLite往返、标准AESGCM互验、wrong-key/tamper/truncated/append不改目标、key树/别名/权限、流式读边界、真实子进程CLI及清理故障测试；服务器系统效果模拟。 |
| `deployment/native/tests/test_byoc_contract.py`（新增） | 7 个可移植合同测试：host/CLI/透传、不触发地址探测、真实 Ed25519 校验及篡改拒绝；有/无备份回退均不作虚假数据保证。系统效果被替换，不冒充 Linux systemd 实装。现有 product source 收集规则排除 `tests`。 |
| `official/site/README.md`、`deployment/README.md` | 同步实际向导、安全安装合同、续接、隐私与验证边界，移除直接推荐不带 host 的裸命令。 |
| `docs/handbook/16-private-cloud.md`（新增）、`docs/handbook/README.md` | 用户可执行的准备、安装、可达、认领、连接、维护及失败恢复手册和索引；静态手册只链接已发布的手册页，不跳到未发布的 design 相对路径。 |
| `docs/handbook/13-recovery.md`、`docs/handbook/16-private-cloud.md` 的直接相关段落 | 同任务补充 plain/encrypted 选择、生成私密key、同一key验证/恢复、丢钥/异机责任、临时明文及自动回退仍明文的准确说明；不改主控持有的其他隐私/领域文档。 |
| `frontend/web/scripts/build-handbook.mjs`、`frontend/web/scripts/build-handbook.test.mjs` | 在精确 `JOURNEY_FILES` 中注册第16号私有云章节，三处总页数期望由17改18，并验证新章实际 HTML、标题、索引链接、恢复链接及 manifest 发布目标；不放宽缺章/未知文件/断链门禁。 |
| `docs/design/50-delivery/instance-deployment.md` | 官网到既有 native 底座的接线、两条路径、fail-closed 与真实云验收边界。 |
| 本报告 | 命令、结果、限制、测试部署机矩阵与 review 点。 |

没有修改 dependency manifest/lock、release 公钥、发布 catalog schema、原生 bootstrap
模板或 Caddy 配置生成机制。

## 3. 安全安装与阶段合同

### 安装命令

1. 构建侧继续要求既有可信 publication 输入：`catalog.json`、`install.sh`、
   `verification.json`；不接受目录链接、非常规/超界/多链接文件或错误 bootstrap 字节。
2. 浏览器 credential-free、no-store、禁止重定向读取 `/server/catalog.json`，对比
   manifest/signature/runtime 的不可变 URL、摘要、大小、版本、release ID、bootstrap，
   而不只是版本相等。异常时撤回新装命令/复制与文件入口，可重查。
3. 生成前校验云商枚举、已有机器路径、受支持 Linux target、准备确认和规范 host。
   拒绝协议/端口/路径、私网/回环/保留/组播 IPv4、IPv6、错误 DNS、控制符和 shell/HTML 注入。
4. 命令在子 shell 保存 bootstrap 的**原始尾换行字节**，用 `sha256sum --binary` 比对
   获批摘要，匹配后才交给 `sudo bash -s -- --host '<规范 host>'`。所有动态插值均被
   验证并安全引用；摘要不符、HTML 或 curl 失败，不进入 sudo。
5. 原生 bootstrap 继续固定 runtime 归档大小/摘要并以 `"$@"` 透传 host，既有发布/
   更新签名链未放宽。官网不会直接展示 catalog 的 legacy 裸 `command` 作为用户安装命令。

实际调用链为 `deployment/native/release.py:342` 的 bootstrap →
`deployment/native/server.py:823` 的 CLI main →
`server.py:522,534–539` 的 install 新建分支：先 `choose_address(system, host)`，
再执行 `create --public-host <address>`，由 `deployment/native/__main__.py:72–73`
传给 `control.create(public_host=...)`。
后备实现在 `deployment/native/server.py:299`：有显式 host 就直接返回，否则经
`detect_public_address`（`:269`，本机接口优先、必要时外部 echo）探测并询问；
无可询问终端且未探测到地址时才报 `address_required`，不是把 None 静默传成 local。
因此“无 host 必然 local／无探测”的旧断言不适用于 server 安装链路；本轮官网显式
传 host 是固定用户选择、消除对后备探测/询问的依赖，不代表公网可达或 TLS 已真机验证。

### 状态与恢复

- 准备 → 安装 → 外部可信 HTTPS/health → 当前官方 claim 链接 → 客户端实例认证/回读
  → 更新/备份/恢复。前进按钮都表述为用户确认，不声称官网已验证目标机。
- 安装中断/已有安装可跳过重装，从检查继续；新发行不可验证不妨碍已有实例使用固定的
  native 诊断、finish-setup、连接及恢复合同。
- 官方登录/认领与实例登录分开。只将规范 HTTPS origin 放入
  `contextoctopus://connect?origin=…`；浏览器去目标实例 `/v1/auth/start`。
  认领使用目标终端当前链接和安全码，官网向导不收集 claim code。
- 失败码覆盖下载/安装摘要/启动/网络/TLS/地址/官方不可达/claim 过期/已有归属/
  客户端认证/更新/备份/恢复/发行变化。保留当前自查步骤，不靠重装或删除身份解决。
- 本地 key 为 `oc.private-cloud-journey.v1`，仅写
  `schema/provider/path/platform/host/prepared/release/entry/stage/error/updatedAt`。
  已有安装的 release 可为 null（未知）；记录最多保留最后变更后 14 天，读入重新校验。
  不保留自由错误正文、凭据、认领码、restore 路径或破坏性确认。
- 默认明文 ZIP 含身份秘密且默认同盘；本阶段可显式加密，仍需要受保护异机副本与独立 runtime。
  restore 需合法绝对 `.zip` 路径和新确认，单参数引用支持空格/中文/单引号；
  拒绝路径穿越、控制符和 shell 载荷。保留 pre-restore 并回读业务。

## 4. 实际运行的命令与结果

环境：Windows；Node `v26.13.0`、npm `11.20.0`、Python `3.12.10`；
离线 shell 用 `C:\Program Files\Git\bin\bash.exe`。没有用旧 cba Contexture 缓存。
Python 后续验证均使用主控提供的锁定框架：

```powershell
$base=(Get-Location).Path
$env:PYTHONPATH="$base\.gen\product-evolution-contexture-202b414d0318;$base\.gen\product-evolution-deps"
$env:PYTHONDONTWRITEBYTECODE='1'
```

### 定向与浏览器验证：通过

以下命令在仓库根执行。现有测试会创建临时夹具，因此验证前将 TEMP/TMP 定向到项目内；
新建的 Node/BYOC native 夹具本身也显式位于项目目录。测试后已清理这两个 scratch 目录。

```powershell
$scratch=Join-Path (Get-Location) 'official\site\.validation-byoc'
New-Item -ItemType Directory -Force -Path $scratch | Out-Null
$env:TEMP=$scratch
$env:TMP=$scratch
node --test .\official\site\tests\private-cloud.test.mjs .\official\site\tests\server-install.test.mjs
```

**12/12 通过，0 skip**。本地真实 Bash 的 curl/sudo 是无网络、无提权的记录型 stand-in，
不是云安装；证明实际 shell 解析、精确字节校验和 argv 透传，坏字节/HTML/下载失败不执行。
首次测试发现 Git Bash 默认 stdin digest 标记与 Linux 不同，已改为显式 binary 模式，
保留严格校验；后续定向及全套中的该用例均通过。

```powershell
$base=(Get-Location).Path
$env:PYTHONPATH="$base\.gen\product-evolution-contexture-202b414d0318;$base\.gen\product-evolution-deps"
$env:PYTHONDONTWRITEBYTECODE='1'
$scratch=Join-Path $base 'deployment\native\.validation-byoc'
New-Item -ItemType Directory -Force -Path $scratch | Out-Null
$env:TEMP=$scratch
$env:TMP=$scratch
py -3.12 -m unittest -v deployment.native.tests.test_byoc_contract deployment.tests.test_native_runtime.PrivateCloudPlacementTest deployment.tests.test_native_runtime.LifecycleTest deployment.tests.test_native_runtime.UpgradeBackupTest
```

**21/21 通过**：新增合同/真实验签、IP/domain edge 配置、换址、证书存储读取、
实际备份恢复往返/篡改拒绝/卸载保留数据、升级前备份。CLI/系统服务/回退效果中的
替换部分不算真实 systemd 或真实升级证据。新增测试没有引入领域 pooled DB。

```powershell
# 以下在 official\site 中；TEMP/TMP 仍指项目内已创建目录
npm run build
npm run test:browser
npm run check:download-routes
$env:VITE_BASE_PATH='/contextoctopus/'
npm run build
npm run test:browser
```

**默认 base 构建与浏览器通过；`/contextoctopus/` base 构建与浏览器也通过**。
浏览器验证包括完整 BYOC 交互和失败恢复，不只检查静态截图；原桌面下载、账号夹具、
中英文、暗色、小屏、无 JS、目录故障、dev/preview HTTP 及 relative-base 回归均通过。
`check:download-routes` 通过。
本地证据位于忽略的 `official/site/test-results/website/`，包括 `byoc-320-zh.png`；
截图不是云可用性证据。

**验证进程已停止并复核。** `official/site/scripts/test-browser.mjs:638–642` 的 finally
会 await 关闭 browser 及所有登记的 dev/preview servers，相关同步验证命令均已结束。
本次补充用 `Get-CimInstance Win32_Process` 按本包 `test-browser.mjs`、官网 Vite 命令行及
项目内 `.validation-byoc` 浏览器 profile 检查，结果无本包 browser/server 残留；
本次没有再启动服务，也没有停止其他共享工作区进程。

首次 `npm run build` 因缺少 Vite 失败后，才按现有 manifest 运行：

```powershell
# 在仓库根设置，再进入官网目录；当时因缺少 Vite 才执行恢复
$scratch=Join-Path (Get-Location) 'official\site\.validation-byoc'
New-Item -ItemType Directory -Force -Path $scratch | Out-Null
$env:TEMP=$scratch
$env:TMP=$scratch
$env:npm_config_cache=Join-Path $scratch 'npm-cache'
Push-Location .\official\site
npm ci --ignore-scripts --no-audit --fund=false
Pop-Location
```

恢复 27 个现有包后构建成功；npm cache/TEMP 均设在项目内 scratch，随后已清理。
没有安装/替换 Python 依赖，没有改 vendor。

### 全量/辅助检查：如实保留的环境限制

```powershell
# official\site 中，先把 TEMP/TMP 指到项目内目录
$env:PATH='C:\Program Files\Git\bin;'+$env:PATH
npm test
npm run check:unified
# 仓库根，独立运行品牌检查
node .\tools\verify-contextoctopus-visual-contract.mjs
```

- **`npm test`：64 项，61 pass、2 fail、1 skip。**
  - fail：`staging plan consumes only a sealed candidate and refuses production targets`。
    未修改的 staging 发布脚本在 Windows 含空格的 Node 路径处报 `C:\Program: No such file or directory`。
  - fail：`remote staging install switches only verified bytes and preserves the previous release on failure`。
    未修改的 Linux staging 安装器拒绝 Windows 夹具根：`remote installer refuses a non-staging root`。
    两项不调用本轮 BYOC 向导；未放松生产目标/目录保护，也未顺手改无关发布逻辑。
  - skip：未提供真实 native acquisition 产物；不可把该真实产物测试算通过。
  - 不将整套标绿。日志在本地 `official/site/test-results/byoc-all-node-tests.log`。
- `check:unified` 首次在默认 `/` build 下正确提示 assets 未隔离；按其合同重建
  `/contextoctopus/` 后，停在既有 `desktop-auth` 配置的 literal-LF 比较。
  只读验证显示该配置 **raw 匹配 false、CRLF→LF 后 true**。未修改其账号/路由配置。
- 独立品牌检查停在既有 `favicon.svg` 的精确字节比较；只读验证同样是
  **raw false、CRLF→LF 后 true**，不是本轮改 logo 或 token。未运行会改多端资源的
  brand generator，也没有把这两项辅助检查记成通过。
- 初始 native 基线还实际运行过
  `deployment.tests.test_native_release.ReleaseTest.test_signature_binds_the_manifest_to_the_pinned_key`：
  Windows 私钥文件不能满足发布签名器的 POSIX owner-only 文件门禁，报
  `the release key must be an owner-only regular file`。保留该保护；新增内存测试用真实
  Ed25519 验证正确签名、错误 key、错误 digest、坏签名和 HTML，未冒充生产签名发布。
- `git --no-pager diff --check` 对本轮授权文件面通过。

### 同任务补充：handbook 文档构建接线

NAV 集成反馈的 `unexpected=[16-private-cloud.md]` 是本轮新增手册未登记的真实遗漏，已修复，
不把新章节排除掉，也不将精确源集合改成任意文件通配。只修改上述两个 handbook 构建脚本/
测试和本包第16号文档；未修改 NAV 的 `01-account.md`、`04-project.md`、`12-team.md`。
同时移除第16号文档指向非发布目录的相对 design 链接，保留实际发布的恢复章节链接，
确保严格的静态链接校验可通过。

实际从仓库根执行：

```powershell
$scratch=Join-Path (Get-Location) 'official\site\.validation-byoc-handbook'
New-Item -ItemType Directory -Force -Path $scratch | Out-Null
$env:TEMP=$scratch
$env:TMP=$scratch
node --test .\frontend\web\scripts\*.test.mjs
$env:OC_HANDBOOK_OUTPUT_DIR=Join-Path $scratch "publication-$PID"
node .\frontend\web\scripts\build-handbook.mjs
```

**Web scripts 18/18 通过，0 fail/skip**，包含全部6个 handbook 构建/精确集合/断链测试。
独立真实构建输出 **18页（README + 00至16章）**；另读回 manifest，确认18个 documents 及
`docs/handbook/16-private-cloud.md → /handbook/16-private-cloud.html`。
构建使用项目内隔离输出，未覆盖共享 Web dist；验证后清理该 scratch。
本次未启动 browser/server，没有扩大修复前述两项 Windows staging 平台限制。

## 5. 用户 review 后的测试部署机执行顺序

本节是交接矩阵，**本轮未执行真实云部署**。

1. 由有权限的发布流程提供已有 native 发行的真实签名/公开重下载 proof 输入；配置
   `OC_SERVER_DOWNLOAD_DIR` 后构建官网。无真实获批输入时保持 unavailable，不手改 JSON 放行。
2. 在用户自有测试账号准备隔离 VM，记录云商/地域/系统版本/架构/runtime release、
   客户端版本、公网入口。不要给官网 AK/SK 或长期私钥；不要在生产实例做故障注入。
3. 从官网走已有机器主线；记录实际命令的规范 `--host`、实例 ID/公钥指纹（按内部规范脱敏）、
   服务用户、origin、系统服务和实际 release。检查重跑不换身份/不清数据。
4. 按下表从第二网络核对 TLS 与 health，再走当前 claim、安全码比较、客户端实例登录和回读。
   不拿 curl `-k`、证书文件存在、官网自查勾选或旧实例登记替代成功。
5. 有可恢复异机备份后再测试受信任升级/失败回退。迁移恢复前隔离原实例，避免同身份双活。
6. 保存脱敏证据：时间、命令/退出码、release、HTTP/健康响应、证书 SAN/issuer/有效期/
   续签前后序列信息、更新回执、备份摘要、恢复前后关键对象/正文回读。不要公开 claim、
   session、私钥、备份正文或用户业务内容。

### 云商 × 架构 × IP/DNS / 网络 / TLS

| ID | 测试机组合 | 必须采集/通过的事实 | 本轮状态 |
|---|---|---|---|
| C1 | 腾讯云 CVM，Linux x86_64，直接公网 IPv4 | 明确 host 透传；NAT/具体接口 bind；安全组和 OS firewall 80/443；IP SAN 的可信证书、外网 health、短期证书续签 | 待测试机 |
| C2 | 腾讯云，同实例可选 DNS | 正确 A 记录；DNS SAN 与自动 HTTPS；不把 DNS 当 C1 的强制替代；换址后客户端/Agent 重连 | 待测试机 |
| C3 | 阿里云 ECS，Linux x86_64，直接公网 IPv4 | 同 C1，并记录地域下载/CA/官方身份出站网络和平台公网规则 | 待测试机 |
| C4 | 阿里云，同实例可选 DNS | 同 C2；不宣称已接入计算巢购买或托管运维 | 待测试机 |
| C5 | 百度智能云 BCC，Linux x86_64，直接公网 IPv4 | 同 C1；实测该地域的包下载、CA 签发/信任/续签，不拿通用 Linux 测试冒充 | 待测试机 |
| C6 | 百度云，同实例可选 DNS | 同 C2；不宣称已实现 cloud-init 模板/API | 待测试机 |
| C7 | 各云在所选地域确有受支持 ARM64/systemd VM 时，分别测 IPv4 与可选 DNS | 实际架构与归档/Caddy 匹配；重复 C1/C2。无该 SKU/地域就记录不可用，不能写 pass | 待测试机 |
| C8 | Windows 已安装受支持 OC 客户端；手机第二网络 | 注册协议真实唤起并带入正确 origin；实例自身认证/回读。手机浏览器直接连接，不经过官方数据代理。其他桌面平台仅在实际有受支持产物时验 | 待测试机 |

IP 测试必须保留：**不能因为没有自备域名就判产品不支持，也不能把 IP shortlived
配置单测当作已签发/续签成功**。需正常信任链、正确 IP SAN 及真实续签观察。

### 故障 / 更新 / 数据恢复矩阵

| ID | 场景与操作 | 成功/安全失败判据 | 本机证据与待验边界 |
|---|---|---|---|
| F1 | 目录不可达/HTML/重定向、版本或任一摘要/大小变化 | 不生成新装；重查可恢复；已有实例能继续，不清身份 | Node/浏览器通过；真实发布网络待验 |
| F2 | bootstrap 字节变化/HTML/下载非零退出；runtime 签名/归档摘要错误 | 坏 bootstrap 不到 sudo；native 拒绝不受信任发行，不手工跳过校验 | Bash/真实验签通过；真实包/主机待验 |
| F3 | 下载断线、重复安装、错误 OS/架构、磁盘/依赖不足 | 明确停止/续传；重复不换实例 ID/身份、不静默重置 | 原生合同/官网恢复通过；真实断点与环境待验 |
| F4 | 分别阻断安全组和 OS firewall 的 80/443；端口占用；DNS/NAT 错误 | 服务 ready 不被当成公网可用；停在可达步骤，保留管理入口并正确分型 | 浏览器分型/保留步骤通过；真实网络待验 |
| F5 | CA 出站故障、时钟错误、未签发/过期、短期续签 | 有 edge 诊断；不加 `-k`、不忽略证书警告；恢复后外网正常验证 | 配置/存储合同通过；真实 CA/TLS/续签待验 |
| F6 | 官方不可达、claim 过期/中断、已有归属、错账号/安全码 | `finish-setup` 续接/换当前链接；不重装、不删身份、不强绑；官方与终端确认一致 | 官网/账号夹具与 argv 通过；真实身份服务待验 |
| U1 | 正常签名升级（先备份） | 固定官方源/公钥；实际 current release、ready、HTTPS、业务回读均符合，不把下载完成当成功 | 原有备份回归通过；真实下载/切换待验 |
| U2 | 隔离环境的受信任测试候选启动失败；分别有/无匹配备份 | 健康失败回退；有备份时核对真实 restore，无备份不声称数据恢复；回退后业务回读 | 两分支合同通过；Linux systemd/真实迁移待验。不得把故障候选发布到生产公开目录或跳过验签 |
| B1 | 在线备份、容量/权限失败、坏 `.partial` | 只有成功归档可用；记录摘要/release；原包含秘密且未加密；独立保护异机副本 | 实际本机备份往返通过；云磁盘容量/异地策略待验 |
| R1 | 正常/篡改备份恢复；恢复路径有空格/中文/单引号 | 停服务；安全路径/引用、文件摘要门禁；坏包不替换现状；保留 pre-restore；成功后回读 | 本机真实 round-trip/坏包拒绝及 shell 引用通过；服务器服务账号权限/停启待验 |
| R2 | 第二台机器/跨云恢复 | 先隔离原身份；兼容 runtime 另备；恢复同一实例身份与数据，明确改地址，再验证 TLS、claim 归属/登录、项目和关键正文；禁止双活 | 待测试机，不能以本机 ZIP 单测宣称跨云恢复完成 |
| R3 | 默认卸载与官方解绑 | `uninstall --confirm` 默认保留数据；官方登记/分享缓存/磁盘删除是不同动作 | 本机卸载保留数据通过；测试 VM 端及账号登记核对待验 |

## 6. Review 与剩余门禁

- 可以 review 本轮实际实现与定向结果；真实云、OS 协议唤起、IP TLS/续签、升级回退和
  第二实例恢复仍是独立门禁，故报告保持 `in-progress`。
- 三家云的指南不等于 API 集成；未来模板/镜像不在本轮伪装上线。
- Linux/LF 环境需重跑全套发布/统一入口/品牌检查；Windows 两个 staging 执行前提和
  两个 literal-LF 检查已准确记录，不在 BYOC 包中修改账号/发布/品牌公共逻辑。
- 只有用户 review 后，由测试部署机按矩阵取证；本轮到代码、实际本机验证、文档和本报告为止。

## 7. 同任务下一阶段：可选加密备份/恢复

### 7.1 范围与复用

本阶段只改 native、两个获准手册的直接相关部分及本报告；所有备份、密钥、数据库与恢复试验
都在项目内临时实例上，未读取、转换、覆盖用户或线上备份，也没有远端上传、云账号连接或新调度。
没有改 Product/Modules/Collaboration/Privacy、official master key、Agent 凭据、vendor 或 dependency lock。

先核对现有 `lifecycle` 的 ZIP/SQLite online backup、路径/文件摘要检查、pre-restore 保全及
`deployment/portable.py` 的 `private_file/safe_parent/no_follow/fsync_directory`。
没有借用其他领域的主密钥或重建归档格式；保留原 ZIP 载荷，以现有 `cryptography`
的 Cipher/GCM 流式接口包裹，keygen 使用 `AESGCM.generate_key(bit_length=256)`。

公开 native Python 接口是 `backup(..., key_file=None)`、`restore(..., key_file=None)`、
`verify_backup(..., key_file=None)` 和 `generate_backup_key(..., key_file=...)`。
不传 key 的 backup/restore 保留旧参数和旧 plain 返回字段；显式加密才额外返回
`encryption: "contextoctopus.encrypted-backup/1"`。
只读 verify 返回 `verified/instance_id/files/encrypted`，不等于已恢复或跨存储一致性证明。

### 7.2 容器和私密文件合同

| 项 | 实际实现 |
|---|---|
| v1格式 | `>8sB12sQ` 的29字节头：`OCBACKUP`、version=1、随机12字节nonce、ZIP字节数；后接密文和16字节tag。算法固定AES-256-GCM，整个头作为AAD。未知版本不降级。 |
| 有界流式 | 内容最多按1 MiB读写；ZIP载荷限 `(2**36)-32` 字节，即小于64 GiB，不整包读入内存。ZIP中央目录/manifest仍保留原有按文件数量增长的元数据开销。 |
| 密钥 | 用户明确指定的32字节原始文件。POSIX要求当前操作用户所有、0600、单链接常规文件和安全父目录；no-follow及fd身份/变化检查。Windows沿用既有profile ACL前提，密钥和工作输出限受保护profile，不宣称验证任意外盘ACL。 |
| 位置 | 原生接口拒绝整个实例树内的key（含config/data/state/backups），同时检查逻辑路径与解析后路径；拒绝符号链接及多硬链接；拒绝用归档覆盖key。服务器还拒绝整个data_root，避免软件维护/卸载影响工作key。 |
| 生成 | 父目录须已安全存在；O_EXCL创建私密新文件，持久写入32字节，不覆盖旧key。仅返回创建结果、文件路径、长度、算法，绝不返回/打印key内容。 |
| 进程传递 | 服务器由root读取独立key文件，不给服务用户放宽文件权限、不复制到实例。仅以有界base64行送入私有stdin；raw key及其编码不进入argv/env、结果JSON或诊断。隐藏内部选项不出现在CLI帮助中。 |
| 大包执行 | 显式加密的用户命令仍同步执行，但不套用旧实例命令20分钟超时；plain旧调用及自动pre-update保持原超时/调用语义，不新增后台任务。 |
| 认证/恢复 | 先完整认证/解密到600工作文件，关闭源密文文件，再交给原ZIP路径/摘要校验和restore。错误key/tag、头/密文变化、截断、追加、坏ZIP均不能替换实例数据。 |
| 停机 | 服务器用户restore先运行只读verify，成功后才stop；正式restore再读并认证，不把一次预检当永久证明。若两次读取间输入变化，正式认证仍拒绝数据替换，服务由finally重新启动；不承诺跨两次命令的原子在线状态。 |
| 清理 | 明文/加密工作文件私密创建，按本次文件身份清理；本次独立ZIP工作目录由其创建上下文清理。不会遍历删除其他备份或清理整个用户目录；连close故障也会尝试移除本次文件。不是介质安全擦除。 |

普通文件与数据库仍不是全局同刻快照，crypto没有扩张备份覆盖范围。
GCM认证也不是防止持钥者重放其他合法旧备份的审计机制；用户仍需保存包摘要、时间、
实例/release对应关系并回读业务。

### 7.3 用户操作与保管

完整可复制示例已写入[恢复手册](../../../handbook/13-recovery.md#可选加密备份与密钥)及
[私有云手册](../../../handbook/16-private-cloud.md#显式选择加密备份)：

```text
contextoctopus backup-keygen --key-file <新私密文件>
contextoctopus backup --key-file <同一文件> [--archive <新.ocbackup>]
contextoctopus backup-verify --archive <.ocbackup> --key-file <同一文件>
contextoctopus restore --archive <.ocbackup> --key-file <同一文件> --confirm
```

服务器用sudo/root私密目录，原生客户端用当前用户私密文件；命令没有raw key参数。
现有官网向导仍生成 **plain ZIP** 备份/恢复命令，不接收key；加密包走明确的CLI路径，
不能仅改成`.zip`就交给明文恢复。格式按内容识别；无key的加密包、对plain ZIP误传key均拒绝。

**自动更新 `pre-update-*.zip` 继续是本地明文回退点、受既有文件权限保护**。
创建/恢复加密包不会自动改写旧ZIP、设置全局默认或使自动回退依赖新密钥；
相关既有路径和实测回归保持原语义。运行中的数据根和Caddy/身份秘密也没有因此全盘加密。

用户必须独立异机/离线保管原key，与密文分开，并演练读回；丢钥官方无法重置，
重新keygen不能解开旧包，换key后仍需保留旧包所需旧key。不要手动把key字节副本复制到
任何被备份内容；路径/硬链接检查不是对所有文件内容进行秘密扫描。
打包/认证暂存及restore/pre-restore需要额外本地明文空间，不能抵御已控制主机、管理员、
交换区、转储或介质残留；Python进程内密钥不承诺可证明的安全清零。
强制终止、断电或OS拒绝删除时仍可能留下私密工作文件；不能承诺异常断电后的自动安全擦除。
只转移成功校验的目标密文文件，不能把整个backups目录视为已加密或为了清理而批量删除。

### 7.4 实际验证和修复

依然使用主控提供的锁定框架、`py -3.12`，没有恢复旧vendor/cba缓存或安装新依赖：

```powershell
$base=(Get-Location).Path
$env:PYTHONPATH="$base\.gen\product-evolution-contexture-202b414d0318;$base\.gen\product-evolution-deps"
$env:PYTHONDONTWRITEBYTECODE='1'
$scratch=Join-Path $base 'deployment\native\.validation-encrypted-backup'
New-Item -ItemType Directory -Force -Path $scratch | Out-Null
$env:TEMP=$scratch
$env:TMP=$scratch
py -3.12 -m unittest -v deployment.native.tests.test_encrypted_backup deployment.native.tests.test_byoc_contract deployment.tests.test_native_runtime.PrivateCloudPlacementTest deployment.tests.test_native_runtime.LifecycleTest deployment.tests.test_native_runtime.UpgradeBackupTest
```

**41/41通过，0 fail/skip**：20个本阶段用例 + 21个保留回归。

- 真实临时SQLite/ZIP/AES-GCM往返；独立用标准`AESGCM.decrypt`互验v1；源身份和数据恢复、
  旧状态保全、plain API/CLI兼容与本地pre-update仍plain。
- wrong key、nonce/ciphertext/tag/版本篡改、多处截断、追加；校验与restore后目标文件清单/
  内容摘要不变，旁边无关文件不动，临时文件清理。
- 正确GCM包内的坏ZIP路径/摘要仍拒绝；key树内/目录别名/符号链接/硬链接/长度/平台私密权限、
  key-archive冲突；流式read上限监测及超界不发布。
- 真实Python子进程跑keygen → stdin加密backup → wrong-key失败 → 同key恢复；
  强制`PYTHONIOENCODING=cp1252`仍只返回UTF-8 JSON，stderr无traceback，不泄漏raw/hex/base64 key。
- 服务器root/runuser/System.run效果模拟：私有stdin、不进argv/env；预检失败不调用systemctl；
  正式流程verify→stop→restore→start。未把模拟写成Linux root实装。
- 首轮新测试实际发现stdin通道被旧函数局部`base64` import遮蔽，已改为统一模块import；
  真实子进程又发现cp1252下中文认证错误会导致输出异常，已在两个CLI入口固定UTF-8。
  源密文必须在ZIP恢复前关闭，并新增Windows友好的目录覆盖回归；close故障清理亦有定向回归。

手册改动后再次实际运行：

```powershell
node --test .\frontend\web\scripts\*.test.mjs
$env:OC_HANDBOOK_OUTPUT_DIR=Join-Path $scratch "handbook-$PID"
node .\frontend\web\scripts\build-handbook.mjs
```

**18/18通过，0 fail/skip；隔离输出实际构建18页**，包含新加密章节锚点/链接检查，
未覆盖共享Web dist。所有本阶段临时实例、key、SQLite连接/CLI子进程与隔离输出都已关闭/清理；
没有再启动browser/server。

### 7.5 本机不能冒充通过的门禁

- 对4个改动native生产文件，使用现有policy/include/exclude/violations做定向只读检查通过；
  `deployment/native/*.py`已覆盖新crypto模块，不需要更改product-source manifest。
- **完整 `deployment.product_sources.select(Path.cwd(), "native")` 未通过**：在其继承app的
  禁止项检查先报下列3个主控文件，未轮到完整native payload产出：
  `oc_app/bootstrap/space.py`、`oc_app/modules/team/application/expert_catalog.py`、
  `oc_app/modules/team/application/portability.py`
  （均为`retired or optional feature leaked into product payload`）。
  没有改这些域/放宽policy/绕过该门禁，不能把定向检查冒充完整打包通过。
  **主控后续已关闭此阶段堵点**：修正精选目录的退役harness与载荷依赖，完整650 app/18 native源码门、
  Windows/Linux实际保护包及artifact gate均通过；未放宽policy。真实保护CLI加密/错钥/恢复亦已通过。
  当前摘要/环境与仍待Linux真机的边界以[主交接](report-handoff.md)为准，不再将上述3文件当作当前漏修。
- 本机是Windows：真实POSIX owner/0600、root→runuser的服务账户及停启、目标Linux大包磁盘空间/
  权限、受保护二进制打包后CLI均待测试机。当前测试使用真实文件/GCM/子进程，但并未实装云VM。
- 本阶段没有重跑未改动的官网全套发布流程；第4节两项Windows staging及literal-LF限制照旧，
  未扩大修复。云网络/TLS/升级/跨云恢复仍按第5节取证。
- 主控持有的Product/Privacy/Owner等其他说明若将“原生备份未加密”当一概断言，需据此区分
  **默认/自动回退明文**与**显式手工加密**；本包只改获准的两个手册，不替其他域下隐私结论。
