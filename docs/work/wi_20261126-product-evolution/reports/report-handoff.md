---
doc: report
report_kind: handoff
title: "产品演进开发汇总与测试部署交接"
status: done
owner: architect
workitem_ref: "workitem://one-creator/wi_20261126"
summary: "原开发及链接补齐证据保留；按用户授权与远端0.5.12集成master，合并源审阅/目录修复及41/44/15界面回归，明确Linux和正式发行接棒门。"
harvest:
  - "design: README、P-0001、模块/协作/Cockpit/Storage/HTTP现状及相关Handbook已同步本轮实际行为。"
  - "todo: docs/TODO.md的桌面优先与朋友分享接棒项保留用户review、真实云/身份/签名/恢复/Agent验收门，详细执行以本报告及专题矩阵为准。"
---

# 开发汇总与交接

> **本阶段开发交付完成，不是线上最终验收报告。** 用户授权主控自主开发；真实部署在用户review之后。
> 后续接手从[实施计划](../context/plan.md)和本文继续，不重新猜测已经确定的边界。

产品体验review先读[六条需求的review指南](report-review.md)；本文负责开发、验证及跨机交接细节。

## 当前开发基线

- 原开发基线：`00a17a75b`；原功能分支：`feat/product-evolution-20261126`。
- 完整功能交付提交：`3a3dcc90c797d8f05d9721474ed24e2d6c785e14`。
  用户现已授权合入master；本次集成基线为远端`5cecfa329`（已发布0.5.12），最终交付以master的合并HEAD为准。
- 原有未跟踪目录、其他worktree、截图stash均保留。
- 全套浏览器合同时重生成了跟踪的测试截图；这是当前UI测试输出，不是恢复或覆盖stash中的用户原始版本。
  原截图仍完整留在`stash@{0}`，本轮没有pop/apply或删除。
- 没有生产部署、购买资源或真实向第三人发送内容。
- “未提交/推送”属于此前开发阶段状态。当前源码按本次授权提交、集成；
  测试机须以交付回复的SHA和`origin/master`核对，不把Git合并等同于签名发行或生产部署。

## master集成与测试发布机接棒（2026-11-27）

### 源码边界

本轮不是直接覆盖旧master：先将317个交付文件固化为上述功能提交，再将master快进到
`5cecfa329dc1623be9e14870ea4033fa54139c24`，保留其新增8个提交，最后合入本轮功能。
原截图stash对象`975ab8ff11a820a31ad64b397f704e4fccb66a65`完整保留，未pop/apply/drop。
依赖缓存、SDK克隆、运行时、旧工作目录、额外测试截图不属于源码交付；
两张review指南使用的已跟踪截图随功能提交，其余本地输出保留，不上传为发布载荷。

保留的远端变化包括0.5.12发布元数据/签名/精确下载路由、原生剪贴板、
Agent卡片墙与两个全局只读Action、附加核心节点迁移及目录读取隔离修复。
6处冲突按两边语义合并，未整文件选一侧覆盖：能力图和动作fixture从实际声明重生成，
源审阅只显式增加两个既有Agent程序的新公共指导摘要，没有跳过PIN或把未知引用变成Text。

合并后的实际形状为：

- 56个Action：33个Agent、23个direct；分享动作和远端新增只读动作均存在。
- 142个源审阅程序、36个公共Operation指导程序、385个精确类型化导航跨度；
  只读指导仍明确“不开始Operation”，不获得写入或发送权限。
- Runtime MCP为59 Role / 83 Skill / 132 Tool，共274个节点；
  Architecture仍15 / 1 / 5。10个业务module、11条依赖边界未膨胀。

### 集成后的实测与限制

| 检查 | 结果 |
|---|---|
| 支持Windows的核心集成选择 | 22/22：源PIN/模板、稳定ID、真实附加核心迁移、未迁移拒绝和发布映射 |
| 真实分享/托管路由/幂等 | 19/19：签名中心、Project与原生Team导入、managed HTTP和跨进程CAS |
| 共享前端与原生接口 | 197/197单测，剪贴板及新旧应用协议4/4 |
| 客户端 | 40条既有及分享接入合同通过；新增1条桌面Agent卡片墙/全局动作与用户中心并存回归通过 |
| 私有Web/手机与官网 | 轻量44/44，官网真实Cookie/API/存储/浏览器15/15 |
| 构建与生成物 | 三端production构建及官网类型通过；MCP映射/能力清单`--check`、56动作与模块架构门通过 |
| 发布元数据 | 原0.5.12版本、描述符、签名和fallback路由逐文件保持；精确下载路由检查通过 |

没有把不支持的平台测试说成通过：

- 原生审阅持久化的两个测试明确要求Linux父runner提供本地`/tmp`，
  Windows直接调用按设计拒绝。保持该门，不改为skip或宽松模式。
- Linux导向HTTP夹具在Windows的SQLite临时目录退出时出现WinError 32；
  设置测试中`/srv/g`的POSIX绝对路径假设在Windows也不成立。
  没有因此修改生产存储保护或增加盲目重试；这组需在测试发布机运行。
- 下方原阶段229项、保护包hash和长稳记录仍只是各自阶段证据，
  不能用其代替本次合并代码在Linux、真实OAuth、OS协议和正式安装包上的验收。

### 测试发布机从哪里开始

先在干净工作树或独立worktree拉取并核对交付SHA，不能从本开发机的未跟踪目录拼装源码：

```powershell
git fetch origin
git switch master
git pull --ff-only origin master
git rev-parse HEAD
git log -3 --oneline
```

按仓库锁恢复SDK、Python和各前端/官方服务依赖，然后执行下方分专题回归及正式交付门。
Linux父runner至少补跑：

```bash
export OC_RUNTIME_REVIEW_NATIVE_STORAGE="$(mktemp -d /tmp/oc-master-review.XXXXXX)"
uv run python -m unittest oc_app.tests.test_runtime_instruction_reviews_native oc_app.tests.test_graph_http oc_app.tests.test_graph_managed -v
```

该目录必须是Linux本地临时存储，不是仓库/9p或生产数据。退出后只核对清理本次分配的目录。
后续必须为此次集成分配**新版本**并重新构建、签名、密封与验收，
不得覆盖已发布0.5.12的任何字节或签名，也不得把前轮未签名候选当新源码产物。
GitHub推送触发的校验没有生产发布权限；正式发布/部署仍按受控测试发布机流程人工触发。

## 官网链接分享与导入接入追补（2026-11-27）

### 纠正原交付范围

此前“朋友分享完成”针对指定OC账号的站内投递、接收与导入，并不等于已完成官网链接产品链路。
本次按用户确认补齐[追加项L01-L04](implementation-matrix.md#官网链接与导入接入追加项)：

```text
私有OC选对象 → 本地草稿/附件副本 → 人工Send
  → 官方加密存储不可变资源包，返回官方share_url
  → 当前已发送草稿/详情复制链接 → 好友打开官网分享页
  → 收件账号登录并回到原URL → 只读查看快照
  → 选择自己的OC → 客户端接入或目标OC自己的浏览器登录
  → 核对实际目标实例ID → 准备/恢复本地预览
  → 人工最终确认 → 原Project/原生Team owner导入 → 本实例回执
```

### 当前合同与归属

| 工作面 | 当前实现与权威位置 |
|---|---|
| 官方分享URL | `<OC_HOME_PUBLIC_ORIGIN>/share/<share_id>`；由[官方HTTP边界](../../../../official/identity/src/sharing/http.ts)派生`share_url`，不改存储schema/幂等摘要，不信任请求Host |
| 官网内容查看 | [ShareApplication](../../../../official/site/account/ShareApplication.tsx)复用官网账号renderer；`GET /api/sharing/preview?share_id=…[&path=…]`按账号ACL检查后返回清单、依赖和受限文本 |
| 安全只读解析 | [resource-preview](../../../../official/identity/src/sharing/resource-preview.ts)使用有界ZIP读取及摘要核验；内存解压，不写出包内路径，不执行HTML、技能或任何业务安装 |
| 私有URL校验 | [SignedSharingClient](../../../../oc_app/modules/account/adapters/sharing_client.py)只接受配置官方origin下的精确分享路径；规范化主机大小写/默认端口，国际化域名要求配置ASCII/IDNA形式 |
| 发送后复制 | 用户中心已发送草稿及收发详情直接提供链接；未发送草稿不生成链接。URL缺失/读取失败明确显示，不把内部API或ID拼成已发布网页 |
| 客户端接入 | [原应用协议解析器](../../../../frontend/client/host/lib/app-link.cjs)增加闭合`import-share`分支；[连接界面](../../../../frontend/client/src/connection/ConnectionApplication.tsx)保留正常同意并核对官方实例ID，再进入精确分享预览 |
| 浏览器接入 | `GET /api/home/cockpits/:id/open?share_id=…`同时检查目标归属和分享权限，经目标OC自己的登录保留`share/share_intent/share_instance`；没有浏览器地址返回409，不退回官方OC |
| 本地导入 | 继续由Account协调、Platform解析包、Project/原生Team owner裁决；准备副本/SQL预览回执不等于写入Project/Team，最终接受仍需人工确认 |

没有新增OC App业务module，仍为10个。没有新增公开后台端口、独立账号系统、私有实例代理、
匿名分享模式或“默认全部上云”。官网上的“公共服务”不代表包可匿名读取。

默认权限仍是发件人和指定收件账号；转发URL不扩权。没有OC或OC不在线也能先在官网阅读，
但导入必须有自己的已认领实例及有效私有会话。官网文本预览为64 KiB上限，
二进制和大文件下载完整包查看，不把截断文本冒充全文。
撤回/到期停止后续查看和下载，已看过或下载的副本不能被召回；旧信封/正文保留语义不变。

本地OC没有登记网络地址时，客户端链接只携带实例ID；必须在其安装电脑上打开，
不会凭空替另一台电脑选一个loopback地址。客户端若当前连接其他OC，不会自动切换；
先明确断开、连接并完成原设备登录。过渡时宿主清空普通路由，不会丢失这份非授权性的分享意图，
但只有实际实例ID匹配后才读取该分享；取消接入即撤销意图。
私有Web/手机仍不承担Team治理，能保留同一分享和目标，交接客户端继续。

**范围隔离：**Web/手机收缩不改变客户端原功能、交互和工作流。
新分享接入属于L03的明确新增，不得混称为端侧收缩。原`connect/open/account/connection`
协议及正常首启、设备同意、回执处理均保留并回归。

### 本次实际验证

以下集合有交叉，不相加冒充独立场景总量：

| 检查 | 结果与证据范围 |
|---|---|
| 官方identity全套 | Windows串行92/92通过，含原身份、内测门禁、旧分享及新增预览/URL/无地址目标拒绝；未改变生产门禁 |
| 官网真实浏览器 | 15/15通过：真实Cookie、加密仓库和HTTP；9个新链接旅程覆盖登录返回、无权转发、无OC/手机、两合法账号切换隔离、撤回与到期 |
| 客户端定向回归 | 40/40通过；Hook依赖稳定化后再跑6个关键用例通过，覆盖人工Send后立即复制、精确接入、错实例拒绝、路由重置续接及原连接行为 |
| 私有Web/手机 | 44/44通过；不加载桌面surface/floorplan/图；只预览不自动commit；错目标不读取分享，Team仍交接桌面 |
| Python及真实装配 | 46/46通过；包含真实Python选择导出→签名Node→官网内容预览→Project/原生Team导入、同账号多实例和managed HTTP；最终传输9例另复验通过 |
| 共享前端与架构 | 197/197单测；本次受影响前端oxlint零警告；10模块/11依赖/0旧路径架构门通过 |
| 构建与真实产物 | 客户端、轻量Web、官网production构建及官网类型通过；生产官网分享深链已在浏览器加载构建JS/CSS并保留登录返回 |
| 依赖闭包 | 隔离目录仅安装锁定生产依赖，实际导入编译HTTP/service并预览真实资源包格式通过；专用目录已清理，不借用开发依赖 |

追加后的轻量Web生产证据：139个实际rendered modules、6个应用JS chunk、合计437,301B，
与chunk字节求和一致；禁止桌面/图模块为0。该数不包括独立Service Worker、CSS或字体，
不是全量下载大小，也不是以字节阈值代替功能边界。客户端图能力仍实际打包。

本机复现要点（仓库根执行；Python环境先按下文“验证环境”设置）：

```powershell
npm --prefix official\identity run build
Push-Location official\identity
$tests = Get-ChildItem .\tests -Filter '*.test.mjs' -File | ForEach-Object { $_.FullName }
node --test --test-concurrency=1 @tests
Pop-Location
npm --prefix official\site run test:sharing
npm --prefix frontend\workspace test

$env:OC_DESKTOP_PLAYWRIGHT_PORT = "5397"
npm --prefix frontend\client run test:ui-contract -- first-run.spec.ts navigation-sharing.spec.ts sharing-local-receipts.spec.ts sharing-postcommit.spec.ts --workers=2
$env:OC_NEXT_PLAYWRIGHT_PORT = "5398"
npm --prefix frontend\web run test:ui-contract -- --workers=2

$env:OC_SHARING_CENTER_INTEGRATION = "1"
py -3.12 -X utf8 -m unittest oc_app.tests.test_account_sharing oc_app.tests.test_sharing_client oc_app.tests.test_sharing_http oc_app.tests.test_sharing_center_integration oc_app.tests.test_team_sharing_center_integration oc_app.tests.test_sharing_managed_http -v
```

测试中实际纠正了Vite middleware返回值、跨语言fixture假origin、连接切换时分享意图丢失、
没有地址却跳回官方实例等接线问题。既有内测cookie测试仅改Base64url末位可能只改变无效尾位，
现改为确定修改签名字节；生产验签与门禁未改。
一次Windows默认并行全套遇到既有Home原子rename的瞬时`EPERM`；
按上述串行命令92项通过，没有加业务写入重试或削弱文件保护。

### 测试部署机必须接棒的事项

1. 更新官方identity、官网静态产物及其`/share/`路由、私有OC代码/前端，并发布含新宿主分支的客户端。
   仅更新服务端/网页不能让旧客户端认识`import-share`。旧中心没有`share_url`时UI会明确提示。
2. 官方服务已新增生产ZIP依赖：按更新后的Dockerfile构建，或在运行目录保留
   `dist`、包清单与`npm ci --omit=dev`结果；不能再只复制`dist`。
   隔离Node生产依赖验证不是Docker镜像/容器已运行的证据。
3. 保留官方分享默认关闭、现有网站内测门禁和独立加密状态目录/密钥。
   官网入口与`OC_HOME_PUBLIC_ORIGIN`须同一规范化origin。是否结束内测门禁仍由运营明确决定，
   本轮没有删除`auth_request`或借新页面绕过它。
4. 在真实HTTPS/Nginx、两个真实官方账号、不同私有OC与多实例下，验收原URL登录返回、
   无权/过期/撤回、本地无地址目标、错实例拒绝、丢响应恢复和最终人工接受。
   Windows/macOS系统协议唤起、签名安装与真实跨机器接入仍待真机验收。
5. **前轮保护包候选不是此次追补的重新发行产物。**
   下文229项、保护包hash和3小时1080次探测是11-26首轮阶段证据，不覆盖本次所有新增接线。
   本次Python签名client及客户端宿主已更新，分发前须按当前源码重建保护runtime与安装器；
   未重签、发布生产、对真实第三人发信或声称做了新的长稳观测。

## 已落地与本机验测

| 工作面 | 当前实现 | 当前验证 |
|---|---|---|
| 资源包 | 共享安全ZIP；选择性Project/原生Team、摘要/预算/类型依赖、严格JSON/Unicode/保留路径 | 独立14例及最终229项组合通过；实际双领域/真Node往返通过 |
| 私有Account分享 | SQL草稿/CAS/副本、人工Send、签名client、查单、下载与本实例导入回执 | 纳入229项最终组合；真实Python↔Node↔Project/Team、同账号两实例通过 |
| Contexture披露 | Account私有草稿Resource和6个工具；8个Operation工具；无Agent平台信箱/Send | 272节点/4 Resource；140 PIN、371个精确导航引用、零IO冷lower等12例通过 |
| 官方分享组件 | 既有identity进程内可选AES-GCM、签名/nonce/ACL/幂等、预算/清理与轻量账号信箱 | 实现者68例identity、8例真实DOM/API、构建通过；主控跨语言往返通过 |
| 运行变更 | Operation、版本证据、授权diff、文件及Project/Work/Team投影、HTTP/MCP/右栏 | 主控完整116例通过；实现者前端28例通过；保留底层失效和既有治理 |
| 私有部署 | 官网host/安全安装/可达/claim/恢复；显式用户持钥加密备份/验证/恢复 | 实现者native41例、Web脚本/手册构建通过；云真机未冒充已测 |
| 导航/类型/市场/多端 | 运行中心、用户中心、类型CAS、5个真实专家包；独立轻量Web及孤儿清理 | managed HTTP 3例、轻量Web42例通过；桌面全套已跑并如实列出原有断言漂移 |

专题证据：[NAV/UI](report-navigation-ui-handoff.md)、[CHANGE](report-change-handoff.md)、
[官方分享](report-official-sharing-handoff.md)、[私有部署](report-private-cloud-handoff.md)。
后续信任/账号委托、删除轮换及未来全云的详细设计见
[数据保护长期路线](../outputs/data-protection-roadmap.md)，这是后续设计门而非本轮额外上线承诺。

## 验证环境

系统默认`python`是3.8，应使用`py -3.12`。已有vendor源码与当前source lock不一致，
本轮未覆盖它；按锁在隔离目录取得精确`202b414d0318773d304e3b54724ff4e1ba46f077`。

本机Python命令前缀：

```powershell
$base=(Get-Location).Path
$env:PYTHONPATH="$base\.gen\product-evolution-contexture-202b414d0318;$base\.gen\product-evolution-deps"
```

隔离target补齐了实际缺失的rfc8785和watchfiles，没有更换全局Contexture。
最终229项合并使用发行锁定的CPython 3.12.16与`core.lock`依赖运行，
不是默认3.8，也不是靠给测试打诊断补丁通过。构建缺失uv后按仓库CI固定`0.13.7`装到独立前缀，
公共PyPI TLS失败时使用当前机器已有受信镜像，未关闭TLS/哈希校验。
旧Account/owner回归部分在Windows短路径TEMP及跨线程SQLite清理上失败；新增测试使用规范长路径、
显式关闭池与回收后清理，不能把旧失败隐瞒为通过。

## 实施期间的事实校正

初轮只追CLI→control时把“官网未传host”推断成“native一定本机放置、没有探测”，过于绝对。
继续追踪发现既有native server有`choose_address`探测/询问后备。
本轮实际修复的是：**官网明确收集/验证并传入用户选择的host，不再依赖目标机猜测地址**。
详见[BYOC报告](report-private-cloud-handoff.md)；旧断言不能继续作为事实引用。

## 已关闭的关键主控组合问题

1. **不是只改导航文案。** Project Type目录已进真实QueryController，类型写进既有
   `revise_project`与人类HTTP闭集，保留revision/CAS及新旧类型并集校验。
   未授权、旧revision、缺失Role、内部字段注入、误创建均不放行。
2. **不是只跑静态编译。** 统一Operation指导影响34个程序；逐项移除共同指导并恢复原ENTRY后，
   原正文SHA256全部与旧PIN相同。只审核了共同指导、目标级授权和可恢复回收的有意改变，
   更新140个程序中的对应PIN，增加精确NodeRef；没有关闭源审阅门或把未知引用当Text接受。
   旧seed ID全部保留，新增15个节点、无删除/改名，当前272节点/4个Resource。
3. **Resource真的满足SDK合同。** Operation分页工具有参数，不能直接当Resource。
   已提供零参只读`change-operations-index`，分页工具继续保留，不把所有可选参数误认成无参数。
4. **原生Team实际可用。** 修复精选原生Directory缺图身份、稳定Profile业务key与可读中文名不一致、
   从literal指令改为typed template时未清除旧表示的问题。真实FileJournal/Owner的预览、
   接受、跨实例往返、禁止覆盖/旁支及后续typed方法更新已执行，不止mock。
5. **进入生产组合的HTTP也可用。** 实际managed Host纵切发现新类型、分享owner与变更历史漏入
   catalog lease；已补精确路由闭集，报告HTTP复用host-owned worker执行器，取消时不能让裸线程逃出lease。
   status、平台信箱、本地预览回读和撤回保持不依赖Team图的边界。
6. **实际接受后热发布。** 新增真实SQL+managed HTTP+Native Owner测试，从类型目录到5包市场、
   精确预览/接受、真实generation更换、Team名/标题、私有分享草稿及一份Operation报告全部通过。
   身份验证器是明确测试夹具，不冒称真实OAuth已测；所有领域owner和发布路径使用生产实现。
7. **提交后失败不是没发生。** 公共HTTP保留`committed:true/retry_safe:false`，
   MCP保留结构化失败；分享未知发送先查原intent。SSE按整份报告的精确GET鉴权，
   不拿列表访问权当整份报告可读。
8. **冷编译没有业务存储副作用。** 不在Operation构造时执行恢复并创建写锁；
   实际报告读取/恢复入口仍执行恢复，12项源审阅及完整Operation恢复回归通过。
9. **实际载荷依赖闭合。** 绑定签名所需4个共享deployment模块随app载荷进入，
   隔离`-I`子进程无仓库fallback导入通过；当前源码选择650 app/18 native通过。
   没有放宽禁止退役provider、源文件/链接/编译产物的边界。

## 产品行为与自主决定

### 默认私有与两种消息

- 用户中心的收发是人与人之间的Project/Team分享；Automation消息仍是Agent工作/待处理。
- 未发送草稿、附件副本和普通业务不调用官方上传。只有用户复核并Send的那个包/信封进入官方。
- 官方Web提供已发送信件的轻量收发/下载/撤回，不把官网变成用户私有实例的数据代理。
- “托管运营”本轮交付自有云机器的安装、可达、认领、连接与恢复流程，不等于本机Agent托管，
  也不宣称已上线云账号代购、厂商API或全天人工运维服务。

### 目标授权，不逐次索批

用户明确要求“不需要人去审批”。因此不仅没有新增改动审批UI，也移除了公共Action
“每次写入先给全文、逐项等同意”的通用前言。明确目标/既有权限内的可恢复修改直接完成，
事后查实际报告；缺授权、扩范围、不可逆影响及owner/具体Action明确门仍先停下。
Team定义治理、会话归档采纳和分享人工最终Send没有被取消。

### 类型、市场与工作

- Goal仍是Project+required Team Role；类型不是常驻进程，不另建Goal或Type事实表。
- 多类型、Tag筛选和required成员是不同概念；缺失Role不能靠先删除类型绕过。
- 专家目录首期5个真实一方包：项目推进、证据审阅、上下文整理、Codex执行、Claude Code研究。
  通用/专用兼容是声明，未拿方法文本或单元测试冒充真实模型行为验证。
- 市场和朋友Team包走相同原生Directory/owner；不携带凭据、不执行方法、不自动运行Agent。
- 同名Team不静默覆盖，首期没有自动升级/合并或公共投稿/付费市场。
- 工作保留一套看板+选中Task/DAG，不为对称硬凑二级Tab。
  轻量“完成结果”用真实done列游标，不冒充含归档的全量历史。

### 三种端

| 端 | 本轮职责 |
|---|---|
| 桌面 | 完整创作、项目类型、团队/市场、DAG、运行管理、用户中心 |
| 私有Web/手机 | 待处理、进度/回答/控制、只读资料、分享与必要账号；重型链接明确交接桌面 |
| 官网 | 身份/实例入口、已发送平台信件、自有云部署/下载/恢复说明；不汇总私有业务 |

Web不是只隐藏菜单：实际独立轻量renderer，删除5个孤儿源码与4项直接依赖。
最终构建证据为138个渲染模块、6个应用JS chunk共433,547 B、桌面surface/floorplan/图实现0；
不把这个值冒充总下载量或宣称清理孤儿降低了已不在bundle中的字节。

## 必须如实保留的边界

- 当前实例签名安全代表已验证绑定的官方所有者；私有账户必须匹配issuer/subject，
  不能按邮箱/管理员标志冒充。一般实例成员的全局委托grant不在首期。
- 最终Send由受信`account_session/app_session`门实现，Agent/MCP/Hand不开放Send；
  这不是对已被攻陷OS证明“物理鼠标点击”的承诺。
- 官方是TLS+服务端AES-GCM加密，不是E2EE。撤回/到期只阻未来下载，不能召回收到的副本；
  包清理保留信封、正文、nonce、intent/撤回事实，不等于整信物理删除或备份擦除。
- 默认/自动更新回退ZIP仍为私有本地明文。手工加密备份要显式用户key文件，
  密钥与密文分离；丢钥不能由官方重置，不能把整份backups目录当作已加密。
- Project导入默认新建副本，长期文档先入未信任资料；真实失败保留暂停目标/已写文件/原因。
- 同账号不同实例共享官方信件，不共享私有草稿、下载预览或导入回执。
- Work的Project关联当前不可迁移；历史ACL依赖这个经真实SQL/metadata注入测试的不变量。
  未来真正迁移必须先设计前后授权证据，不能只检查目标项目。
- Work/Team结构报告保留安全元数据、版本和方法/binding摘要；不复制账号配置、原prompt或租约秘密。
  文件正文diff有明确大小/格式/截断边界，不把摘要冒充无限原文。
- 原生SQL/Graph提交与文件报告不是共同事务。正常postcommit错误明确committed；
  硬杀在原提交之后、hook持久化之前的窗口不能宣称完整outbox已存在。

## 本机验证记录的读法

各轮有重叠，**不能相加当全仓独立通过数**；完整命令见专题报告与后续最终表。

| 已实际观测 | 结果与解释 |
|---|---|
| 最终Python关键组合 | **229/229通过，119.110s**；发行锁定CPython 3.12.16、完整core.lock环境，无诊断补丁；含真实Project/Team/Node/managed HTTP、双实例、Operation、跨进程CAS、源PIN与构建合同 |
| Operation+owner投影+resource changes/stream | 主控116例通过，含原114及本轮精确报告SSE回归 |
| Runtime源审阅+Operation | 38例通过，其中12源审阅、26Operation；与上一行重叠 |
| 新类型HTTP+resource stream | 37例通过；包括真实提交后报告故障，不误报可重试 |
| 实际managed类型/市场/发布/草稿/报告 | 3例通过，12.987s；全部owner真实，认证器是明确夹具 |
| managed composition全集 | 21例中19通过；重启、热发布、核心更新、跨实例Team等通过。2项Windows平台门保留 |
| 完整轻量Web | 42/42通过；含setup/link、旧链接恢复、离线、持久回执、错误与下载 |
| 桌面132项全集 | 当轮123 pass/6 fail/3 skip；其中真实流失败为框架环境，重配后两秒阈值通过；3项在专用production冷启动配置通过；剩5项原有断言漂移如下 |
| 桌面生产冷启动 | 3/3通过；消息/项目/工作初始API次数8/15/13，是观测基线，不冒称真实云TTI或机器性能认证 |
| Workspace/构建/a11y | 主控196单元及资源页提示浏览器复验通过；双端实际构建与实现者27 axe等通过，不冒称真实设备/模型认证 |
| Web源图/PWA/手册 | 20/20通过；实际18页手册构建，所有本地Web模块有真实入口，删除孤儿未把桌面能力误删 |
| 两个保护runtime | Windows及Linux x86_64均真实Zig/Cython交叉构建，662 native模块、解释行占比1.19%；两包实际artifact gate通过 |
| 真正保护版行为 | 8组新增核心在Source/保护版均通过；另在两者上实跑managed HTTP热发布、真实跨进程CAS/幂等与最新资源包14例，全部通过；3个正向既有check一致通过 |
| 保护版CLI备份 | 真实keygen→加密→只读verify→错key拒绝且目标不变→原key恢复原文件通过；临时密钥/密文已清理 |
| 最终保护版真实服务 | 连续观察10800s，1080次live HTTP成功，oc-app与storage-health均healthy、无traceback；已停服并验证ready=false/services={}、live入口不再响应 |

两个managed Windows未通过项：旧owned backup要求POSIX `O_NOFOLLOW`；
doctor拒绝当前平台不能提供的owner权限证明。未去掉保护、加skip或把Windows假作Linux。
完整原生review reopen/强杀矩阵与Linux权限仍交测试机；本轮新原生Team FileJournal定向不是这些认证的替代。

桌面剩5项是既有测试/行为漂移，不掩盖成全绿：4个本机Agent托管用例仍找旧的
“完成，开始托管”，而未改动的组件现为“完成，自动继续托管”；1个离线用例仍找旧CSS节点，
实际统一状态栏已明确显示离线。托管组件/测试未被本轮修改，DesktopShell仅改说明，
离线断言所在测试本轮只改导航/账号菜单，失败块未改。未为本轮UI工作顺手改无关托管行为。

其他完整门禁的已知剩余：官网全套有2个Windows Bash路径失败；Web全lint受既有official favicon陈旧门阻挡；
全生命周期文档仍有旧research ADR/banner和delivery锚点错误。当前Product→Handbook→Design
69份文档链接/能力图检查通过，不把它冒充整个旧归档已修完。
最终另核对本工作单元13份文档schema、95个实际正文相对链接，全部通过；完整生命周期仍有22个既有全局错误，
本工作单元没有新增错误。工作索引已生成，`git diff --check`通过。

宿主CPython 3.12.10的一次229项集中运行曾有5个与Windows file-identity guard冲突相关的测试失败，
随后原26项、25项定向重复和保留比较语义的229项诊断均未复现；发行锁定3.12.16最终229项全过。
没有据此削弱Store安全检查、吞掉错误或盲加业务重试。Windows高频写入/安全扫描环境仍按测试机矩阵复验。

### 本地候选物身份（不是正式发行）

共同开发版本`0.0.0-product-evolution-00a17a75b53d`只标明基线，不伪装成新源码提交；
工作区代码仍未commit/push。产物在本会话`files/`下，未签名、未上线，不进公开下载清单。

| 候选 | 库文件SHA256 | 实际验证 |
|---|---|---|
| `native-runtime-review-windows` | `b5a6ef20578e0276808104f1bc2bffb79aade99e3fcac2a77840708a98435672` | 538模块导入/667 native检查，真实服务与保护版用例 |
| `native-runtime-review-linux-x86_64` | `bdd5073d4f089c5478450a884f7ceef790e83b0297e5768b6ea49ca5937f5a8d` | 受锁CPython及Caddy2.11.9交叉构建、artifact gate；Windows不能执行Linux库，未宣称已导入 |

两份保护收据的`resource_package.py` SHA一致并包含最后UTF-8检查。
Linux归档原先的termInfo大小写POSIX别名会在Windows冲突；构建现在**先验证全部tar成员路径/链接**，
再跳过原本就会裁剪的`python/share`，保留产物语义、不放开路径检查；新增正反例及构建12例通过。

### 关键组合的可重复命令

在仓库根执行；`$RuntimePython`必须是已核对的3.12.16解释器，不用系统默认3.8。
源码SDK按当前source lock取得。若使用bundle内Python运行源码测试，还须把该bundle的
`envs\core`依赖目录加入`PYTHONPATH`；不能误用旧vendor/旧`.gen`源码。
以下是本轮最终229项的准确选择器，不代表整个旧仓库测试全部通过：

```powershell
$RuntimePython = '<已配置3.12.16依赖环境的python.exe>'
$env:OC_SHARING_CENTER_INTEGRATION = '1'
& $RuntimePython -X utf8 -m unittest -q `
  oc_app.tests.test_resource_package `
  oc_app.tests.test_account_sharing `
  oc_app.tests.test_project_portability `
  oc_app.tests.test_sharing_http `
  oc_app.tests.test_sharing_client `
  oc_app.tests.test_account_sharing_mcp `
  oc_app.tests.test_sharing_center_integration `
  oc_app.tests.test_team_portability `
  oc_app.tests.test_team_sharing_center_integration `
  oc_app.tests.test_project_type_http `
  oc_app.tests.test_sharing_managed_http `
  oc_app.tests.test_runtime_instruction_reviews `
  oc_app.tests.test_graph_team_drafts `
  oc_app.tests.test_operation_processes `
  oc_app.tests.test_change_operations `
  oc_app.tests.test_change_owner_projections `
  oc_app.tests.test_resource_changes `
  oc_app.tests.test_resource_stream `
  deployment.tests.test_official_sharing_contract `
  deployment.tests.test_product_sources `
  deployment.tests.test_build_bundle
```

真实Node中心测试依赖先构建`official\identity`，它只起loopback fixture并生成隔离账号/key，
不连接生产身份、用户云或个人付费Agent：

```powershell
npm --prefix official\identity test
npm --prefix frontend\workspace test
npm --prefix frontend\client run build
npm --prefix frontend\web run build
$env:OC_NEXT_PLAYWRIGHT_PORT = '5518'
npm --prefix frontend\web run test:ui-contract -- --workers=1
$env:OC_STREAM_FIXTURE_EXEC = '["py","-3.12","-X","utf8"]'
$env:OC_DESKTOP_PLAYWRIGHT_PORT = '5519'
npm --prefix frontend\client run test:ui-contract -- --workers=1
$env:OC_DESKTOP_COLD_PORT = '5521'
npm --prefix frontend\client run test:cold-start -- --workers=1
```

NPM启动的Python fixture继承当前`PYTHONPATH`；必须事先配置当前SDK/依赖，
不要把`contexture.usage`缺失解释成SSE业务失败。桌面全集的5个旧断言单列，不改成skip掩盖。
端口是可替换的私有fixture端口，冲突时换新端口，不能杀掉别人的服务。

原生完整验证工具现支持`--observe-seconds`（默认90，90至43200），适合受控机器持续观察。
其`--work`必须是**新的、专属验证目录**，会重建里面的`live`子目录，不能指向生产实例、
用户备份或现有业务目录。观察输出只证明实际探测次数/日志，不是互联网可用性SLA。

## 测试部署机交接顺序（用户review后）

1. 固定review后的源码提交及构建摘要，先检查工作区差异与保留的截图stash，不把本地分支当远端已推送。
2. 隔离官方identity与私有实例候选：独立数据根/密钥/账号/端口；不要在生产数据上做故障注入。
3. 备份原私有实例及官方Home；Sharing目录和master key另备。新增迁移按frozen前缀追加，
   旧二进制回退可能需要匹配的pre-update数据库/数据备份，不手工删新表或迁移收据。
4. 私有native runtime/客户端与官方identity镜像分别构建固定版本。现有identity Dockerfile可复用，
   不新增公开后端端口；Nginx给`/api/sharing/`独立签名流量位置，不拿浏览器preview cookie拦机器。
5. 先保持Sharing关闭验证旧登录/认领/私有资料可用，再显式配置开关、独立32字节key和预算。
6. 用两个测试账号/实例完成：私有草稿未上传→附件复核→人工Send→收件→预览→导入→回读；
   重复intent、未知响应、权限撤回、同账号两实例、到期/撤回/清理和磁盘故障逐项核对。
7. 按[BYOC矩阵](report-private-cloud-handoff.md)验证腾讯/阿里/百度的IPv4及可选DNS，
   外网TLS/IP SAN/续签、claim、桌面协议、手机直连、签名升级与异机恢复；不使用`curl -k`代替信任。
8. Linux运行真实权限、FileJournal/reopen/强杀及恢复；真实Agent逐一记录版本、模型/授权/技能及结果，
   不调用个人付费账号做自动验收，不将方法声明当实测。
9. 只保存脱敏证据；不在日志/工单/报告中放session、claim、master key、备份key或私有业务正文。

### 官方Sharing新增配置

| 配置 | 规则 |
|---|---|
| `OC_SHARING_ENABLED` | 默认关闭；review后的环境才显式启用 |
| `OC_SHARING_STATE_DIR` | 独立加密状态目录；compose复用Home持久卷下的sharing子目录 |
| `OC_SHARING_MASTER_KEY_B64` | canonical base64，恰好32字节；不进仓库/argv/日志 |
| `OC_SHARING_STORAGE_MAX_BYTES` | 默认10 GiB，总加密字节预算 |
| `OC_SHARING_SENDER_MAX_BYTES` | 默认512 MiB/发件人 |
| `OC_SHARING_SENDER_MAX_ITEMS` | 默认1000/发件人，保留信封继续计数 |
| 私有 `OC_SHARING_REQUEST_TIMEOUT_SECONDS` | 默认120，合法1–300；不是发送成功或自动重试开关 |

清理只由受控operator按[官方runbook](report-official-sharing-handoff.md)先dry-run再confirm，
先停止identity写入并备份，不递归清数据根。Key轮换、信封删除与备份擦除不能从此CLI推导。

## 实际持续执行与完成边界

- 自主实施起点：`2026-11-26T10:24:36Z`。
- 最终Windows包长时观察：`2026-11-26T15:32:20.516284Z`至
  `2026-11-26T18:32:54.434721Z`，含启动/停止总10833.797秒。
- 到该验证结束，已实际持续**8小时08分18秒**；不是把并行Agent工时相加，也不是提前写“已运行8小时”。
- 观察窗口10800秒内有1080次成功live探测，日志无traceback；之后独立核实进程管理状态已停、
  `ready=false/services={}`且原live入口不再响应。测试用`home.invalid`及独立数据根，
  没有生产身份、用户云或个人付费Agent调用。
- 已清理本轮停止的临时实例/密钥、比较用source副本和诊断；保留代码、交接文件、最终开发候选与QA摘要。
- 本阶段P0至P5开发/本机验证关闭；P6之后由用户review及测试部署机推进。

真实公网、OAuth/claim、Linux镜像/Nginx、云TLS/迁移与真实模型行为仍须review后的测试机验收；
缺这些环境不是伪造通过或中途把未完成本地接线留给测试机的理由。
