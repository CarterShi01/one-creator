# OC 开放事项台账(TODO)

> 项目级"挂着的事"单一清单 —— 已定但没做完 / 等某条件 / 等创始人拍板的开放项。
> 规矩:一项一行块,写清 **状态 · 归属 · 堵点 · 下一步 · 引用**;做完就删(不留已完成噪音,历史在 git)。
> 详情各归其位(ADR / runbook / design),这里只放指针 + 当前卡在哪。**不写真 IP/凭证**(见 [[dont-commit-ips-acl-to-git]])。

最近更新:2026-11-27

---

## 桌面优先与朋友分享：用户review及测试部署机接棒

- **状态**:🟡 用户已授权源码合入master；与远端0.5.12集成及定向回归完成，待测试发布机签名发行与真实部署验收 ·
  **归属**:architect / desktop / deployment / founder
- **当前事实**:运行中心/用户中心、项目类型、精选专家、私有草稿/人工Send/真实双领域分享、
  目标级改动报告与独立轻量Web已开发。官方Sharing复用既有identity进程、默认关闭；
  Windows保护runtime实际启动/探测/停止，Linux保护runtime交叉构建，不冒称Linux真机已运行。
  11-27追加官网URL、权限内容页、发送后复制、选目标OC及精确导入接入；原保护包是追加前阶段证据，分发需重建。
  已保留远端原生剪贴板、Agent全局动作与附加核心/目录隔离修复；发布0.5.12元数据未改写。
- **堵点**:真实OAuth/claim、OS协议唤起、签名安装、Linux原生runner/权限/镜像/Nginx、云TLS/迁移与真实Agent矩阵未验。
- **下一步**:以交付SHA拉取master，按主交接和专题矩阵交测试发布机，分配新版本并重建；隔离账号/数据根/密钥，
  不在生产做故障注入。普通实例成员的全局委托、Team同名升级/合并和远期全云另有明确设计门。
- **验收**:两账号/多实例完成选择导出→私有草稿→人工Send→复制官网链接→权限查看→选择自己的OC→预览导入回读及失败恢复；
  默认私有、权限撤回、幂等、diff与回退不越界。测试机不能拿本机数量替代真实环境证据。
- **引用**:[主交接](work/wi_20261126-product-evolution/reports/report-handoff.md) ·
  [原47项与链接追加矩阵](work/wi_20261126-product-evolution/reports/implementation-matrix.md) ·
  [长期计划](work/wi_20261126-product-evolution/context/plan.md)

---

## Mac 客户端对齐 Windows：真机验收、合并与放出

- **状态**:🟡 代码已对齐到 Windows `0.4.20`，2026-11-20 已合入并推送到 master（`406d6eaf`）；没有在任何 Mac 上运行过 ·
  **归属**:frontend / deployment / founder
- **当前事实（2026-11-20）**:窗口（红绿灯、拖动、全屏）、Mac 标准菜单、关闭后留在程序坞、应用内更新（换入、
  健康检查、失败换回）、本机 OC 运行时的四处 Mac 路径都已实现；Windows 的行为没有改，共用代码的改动逐文件
  列在交接清单 §1.1。开发机上的单测、界面合同测试和替身环境下的更新脚本测试全部通过。
- **当前事实（补）**:开发机上已为 Apple 芯片交叉构建出受保护的运行时和未签名的应用包，结构逐项核对通过，
  包留在 `/home/kexing/oc-mac-preview/`；它没有在 Mac 上运行过。Intel Mac 的运行时构建不出来：依赖锁里的
  `cryptography==50.0.0` 没有 Intel Mac 的二进制包（交接清单 R13）。
- **待决定**:是否继续支持 Intel Mac（不支持 / 降低 `cryptography` 版本 / 只对它破例从源码构建）；ADR 0165 是否接受。
- **堵点**:没有 Mac 环境；没有 Apple 开发者签名与公证资质；CI 的 Mac 车道关闭（没有 Actions 额度）。
- **约束**:官网发布清单在已安装的 Windows 客户端都升到包含本分支的版本之前必须保持 `windows-first`，
  否则旧 Windows 客户端的应用内更新会失效（交接清单 R1）。
- **下一步**:(1) 在 Windows 上重跑 `test:lifecycle`、`test:packaged` 和一次升级回归（T-W1、T-W2），要在下一个 Windows 版本发布之前做完；
  (2) 拿到 Mac 后按 runbook 做 T-M1–T-M6；(3) 签名资质到位后做 T-M7，再按 R1 的顺序把 Mac 放进清单和下载页；
  (4) Windows 再打磨一段后按交接清单 §6 再追一次。
- **验收**:runbook 各节全部通过并记入交接清单 §7；Mac 签名包能从官网下载、安装、应用内升级和回滚。
- **引用**:[`对齐计划`](briefs/mac-client-catchup-plan.md) · [`交接清单`](briefs/mac-client-catchup-handoff.md) ·
  [`Mac 验收步骤`](runbooks/oc-desktop-mac-acceptance.md)

---

## 受保护发行：Windows / macOS 真机验证与激活私钥安置

- **状态**:🟡 已实现；Linux 与 Windows x64 受保护运行时已在真机运行，macOS、平台签名与安全扫描仍待完成 ·
  **归属**:deployment / founder
- **当前事实**:安装包不再携带 Python 源码（ADR 0153）：产品编译为每平台一个原生库，授权只信任产品内置公钥，
  受保护构建里校验不可关闭。正式激活公钥 `activation-v1` 已内置；私钥在开发机的仓库外目录。
- **当前事实（2026-11-10）**:`0.4.1-private.18-a5a076c1e13f` 在 Windows VPS 以全新实例通过 4/4 服务、
  自动化流、零 Traceback、停止和 mock Owner/免费激活链路；产品目录 `.py=0`、source map=0。该 VPS 的
  Defender/实时保护关闭，且没有 Authenticode 身份；macOS x64/arm64 真机与签名身份仍缺。
- **堵点**:缺 macOS 真机、Windows/macOS 签名身份、启用的 Windows 安全扫描环境和真实付费激活验收；
  本月没有 GitHub Actions 额度。
- **owner 决定（2026-11-09）**:改动已合并并推送到 master；真机验收交给部署测试机；激活私钥先留开发机。
- **下一步**:在启用 Defender 的受控 Windows 和 macOS x64/arm64 真机上完成签名包安装/升级/卸载及安全扫描
  （**对外发布的前提**）；启用付费前把激活私钥装到官方 Home 并删除开发机副本（T4）；owner 确认方案满足
  ADR 0152 的源码保护门（T5）。
- **验收**:Windows 与 macOS 的受保护安装包真实启动；付费账号在受保护的包上 `/v1/plan` 返回 `active`。
- **引用**:[`受保护发行设计`](briefs/protected-release-design.md) · [`交接清单`](briefs/protected-release-handoff.md)

---

## 官方 Home Owner 认领最终人工验收

- **状态**:🟡 生产切换与 WorkOS 路由已完成，等待 Founder 一次账号验证 · **归属**:founder / deployment
- **当前事实**:官方 Home 已运行独立 `official/identity` 镜像；官网 `/account`、`/api/home`、WorkOS 登录、Personal offer
  与无 Panel rc14 均已部署。Windows 浏览器已从 Account 进入 WorkOS 和既有 Google 账号密码页；个人中心登录入口只交接到
  官方 identity，不再依赖旧 Panel。
- **堵点**:Google 密码/二次验证必须由账号本人完成；现有短期 claim 已按设计过期。
- **下一步**:Founder 在当前 Windows Chrome 完成 Google 验证；随后重新生成短期 claim，执行 `claim-status --apply`、
  `activation-refresh --apply`，验证个人中心浏览器会话与 Workbench SSO。
- **验收**:官方 Home 以 identity 镜像运行，私有 OC 的"打开 Workspace"经 `/v1/auth/start` 与身份交接登录成功。
- **证据**:[`rc14 个人中心部署与 Onboarding 验收`](evidence/contextoctopus-rc14-personal-center-e2e-2026-11-09.md)

---

## 前端改造：新目录在发布/签名工作流中跑通一次

- **状态**:🟡 Linux/Web/Client 合同已复验，正式原生签名 lane 待提供 · **归属**:desktop / deployment / operator
- **当前事实**:目录已迁移：`frontend/client`（界面）+ `frontend/client/host`（Electron 主进程、preload、打包、原生测试），
  Python 本机控制门面仍是顶层 `desktop/` 包（`build_runtime.py --build-root` 写入 host 的 `build/`）；`official/site`（原 `website/`，
  含其 operations）；`deployment/official`（原 `deployment/release-host`）；`deployment/server`（原 `deployment/personal`）。
  当前 Linux 机器已完成 Web UI 85/85、a11y 51/51、Client UI 49/49、Client host 49/49、官网 isolated edge、
  rc14 发布/回滚/快照及真实八服务部署。Windows VPS 没有 Authenticode 身份；Mac x64/arm64 原生 lane 尚未提供，官网三项
  原生下载因此继续 fail closed 为 `artifact-missing`。
- **下一步**:在三台受控原生构建机按 `docs/runbooks/oc-desktop-owned-native-release.md` 生成同一 master-bound handoff；
  Linux 导入后执行签名产物复核、官网候选组装、public-native acquisition 与 interactive native acceptance。
- **验收**:签名安装包、官网发布候选与服务端 release 在新路径下各跑通一次。
- **引用**:[`前端改造交付报告`](briefs/contextoctopus-frontend-restructure-delivery.md)
  · [`rc14 个人中心部署与 Onboarding 验收`](evidence/contextoctopus-rc14-personal-center-e2e-2026-11-09.md)

---

## 原生运行时接替容器发布（本地版与私有云版）

- **状态**:🟡 Linux 私有云与 Windows 开发预览已验收；平台签名、公司工作站和 macOS 仍待完成 · **归属**:founder / deployment / desktop
- **当前事实**:2026-11-09 Founder 决定产品只有一个交付物——内置 CPython 的原生运行时，装在自己电脑上是本地版，
  装在自己的云服务器上是私有云版（公网 IP 或自有域名），两者都不需要 Docker、WSL、Nginx、PostgreSQL、Kanboard。
  容器发布链（Compose、镜像、`update`/`rollback`/`backup` 等）已从仓库删除（ADR 0150）。这取代了 2026-11-08
  "Linux 服务端保持容器化"的决定。
- **线上事实（2026-11-13）**:Founder 的个人中心已是原生 systemd `0.4.9`，通过真实 HTTPS 域名访问，
  doctor 全通过且产品只运行 edge + oc-app。官网、Account 与中心相互独立。Linux 双架构签名包和 Windows x64
  `0.4.9` unsigned 开发预览已经由官网精确机器接口无凭证提供；内测码只保护人类网页。安装包不含产品 Python 源码。
- **堵点**:Windows/macOS 平台签名与安全扫描、公司工作站日常体验、macOS 真机。
- **下一步**:在公司 Windows 工作站完成首次安装/升级日常闭环；随后补 Authenticode 与 macOS 签名真机门。
  内测网页门可继续保留，但不得重新进入安装、更新或客户端协议。
- **引用**:[`交接清单`](briefs/local-native-runtime-handoff.md) · [`终态设计`](briefs/oc-commercial-end-state-design.md) ·
  [`部署总览`](../deployment/README.md)

---

## 官网重新设计（面向普通用户）

- **状态**:🟡 已部署并完成 Linux/Windows HTTP、真实浏览器和登录验收；正式平台签名仍待完成 · **归属**:founder / deployment
- **当前事实**:2026-11-09 Founder 决定官网按大众化产品重新设计：只剩首页、「我的 OC」（`/account`）和隐私页三个页面，
  中英双语，跟随系统明暗；已登录用户打开首页直接进入「我的 OC」。首页的地址表单、Agent 指令、「Recommended cloud」、
  `start.html` 和账户区的部署位置向导已删除。同日 Founder 要求用章鱼做品牌标志并在所有地方统一：标志只有一份定义
  （`tools/brand/mark.mjs`），官网、网页版、桌面客户端、手册、图标和分享卡片都已换成它，由视觉契约检查保证一致。
- **当前事实（2026-11-13）**:首页、`/account`、WorkOS 登录与中心 SSO 已在真实浏览器验收；Windows x64
  `0.4.9` 开发预览与 Linux `0.4.9` 已上线，Mac 继续冻结。网页文档需要内测会话；catalog、签名、安装脚本和
  精确机器码归档无凭证可得，并由签名、大小、摘要与精确 Nginx 路由约束。
- **堵点**:Windows/macOS 的平台签名、扫描与真机发布门仍未完成。
- **下一步**:用公司 Windows 工作站完成真实日常安装、升级与回报闭环；取得 Authenticode 后再提升发布通道。
- **验收**:D1–D12 全部通过（D9–D12 是统一的章鱼标志）。交接说明 §5 的四项内容（价格、首页文案、联系方式、第三方产品名）Founder 已于 2026-11-09 确认按现状发布。
- **引用**:[`交接说明`](briefs/official-site-redesign-handoff.md) · [`官网 README`](../official/site/README.md)

---

## Muse Connector：产品成熟后申请成为日常入口

- **状态**:⏸ 调研完成，等待产品、主体与安全材料成熟，不在当前阶段实施 ·
  **归属**:founder / product / resident-agent
- **当前决定**:目标链路是 `用户 → Muse Personal Agent → OC Connector → OC MCP → OC`。
  Muse 支持以 MCP 作为 Connector 后端，但公开流程要求提交审核；普通个人账号没有已公开的任意
  私有 MCP 自助添加入口。获批只代表第三方 Connector 在已审工具范围内获准分发，不等于 Meta
  背书、合作或排他坑位。
- **重启条件**:① OC 的 Project/Goal/Task/Document 日常闭环稳定；② Meta 当时接受的真实申请主体、
  自有域名工作邮箱、产品网站、隐私政策、条款、支持与安全联系人齐备；③ Muse V1 固定为窄工具面，
  独立 principal、最小权限、撤权、测试 tenant、数据删除和审计链通过验证；④ 重新核实当时的地区、
  主体、MCP、Connector 与审核政策；⑤ 已有真实用户价值证据，而非仅因平台可接入而接入。
- **未来第一步**:先进入最新 Connector 申请表核对可接受主体类型和所需证明，再设计只含项目/目标/
  任务/文档读取及少量普通写操作的 V1；不把完整 Runtime MCP、Code Agent 委托、删除、外发、Shell、
  浏览器或 Computer Use 一并送审。
- **验收**:通过 OC 自身安全自审和 Meta 的风险评估、逐工具审核、端到端 QA；获批后只做小范围真实
  使用，证明身份、权限、审批、失败恢复和日常价值稳定，再按迁移门决定是否提升为主入口。
- **引用**:[`Muse Connector、MCP 与审批准备度调研`](research/muse-connector-platform-approval-readiness-2026-10-28.md) ·
  [`常驻 Agent 优先方向备忘`](research/resident-agent-first-product-direction-2026-10-27.md)

---

## Mobile Cockpit Web Push 与冷启动收尾

- **状态**:🟡 iPhone 语音、移动播报、聊天恢复及 Resident 控制已于 2026-10-13 完成 Founder
  实机验收；Web Push 与空闲 Runner 冷启动仍缺独立证据 · **归属**:founder / mobile-cockpit / runtime
- **当前事实**:阶段 11 已证明真实手机采集、转写、播放及共享 Session 对话可用，原台账中“真实
  iPhone 尚未验收”的笼统表述已经失效。现有验收记录没有证明 APNs 实际送达，也没有记录电脑退出
  后由手机新建 Session 并重新拉起空闲 Runner 的终态，因此这两项继续开放，不沿用 9 月运行状态
  冒充当前事实。
- **下一步**:① 从主屏幕 PWA 开启通知并发送测试 Push；② 点击通知回到 `/m`；③ 在电脑退出后，
  从手机新建 Project Session 并发送 canary；④ 回读权威 Session，确认同一现场、
  `runner_online=true` 与多轮连续控制；⑤ 保存回执后删除本条。
- **验收**:真实 iPhone 收到 Push 且点击可回到 `/m`；手机创建的 Session 在 PC Web 可见；空闲
  Runner 可由手机链路拉起，并仅通过对话完成发令、结果读取和一次结构化问答。
- **引用**:`frontend/web/src/mobile-next/MobileSessionLauncher.tsx` ·
  `frontend/web/src/mobile-next/MobileMessagesSurface.tsx` ·
  `oc_app/capabilities/hands/role.py` · `hands/providers/omnigent/provider.py` ·
  `docs/runbooks/cockpit-next-system-e2e-review.md` §阶段 11

---

## 全量盘点并清理仓库冗余实现

- **状态**:▶ Cockpit Legacy 已完成仓内退役；其余外部运行态候选待验证 ·
  **归属**:architect / repository-hygiene
- **范围**:盘点并收敛仓库中的历史与重复实现，至少覆盖：① Cockpit Web 已按 ADR 0138 收敛为
  `frontend/web`（原 `cockpit/web-next`）单一 canonical 产品，删除 Legacy 源码、发布、测试和 dormant fallback；②
  `ops/`、`distribution/`、`tools/` 中约 4–5 万行配置/运维资产，逐项区分线上仍在用的
  部署/恢复/探针合同、仅测试或演练、生成物、依赖锁文件和已失效的历史实现；③ 线上
  `oc_app` 的模块、adapter、route、provider glue 与重复存储/兼容路径，核对真实 import、
  启动装配、生产请求和恢复流程后再判断是否冗余。
- **原则**:先做可审计 inventory 和引用/运行证据，再形成删除分批、回滚点和验收清单；
  不因为目录名像 legacy、文件没有近期修改或静态搜索无命中就直接删除。开源组件原始
  实现不纳入 OC 自有代码清理范围，除非确认是 OC 自己复制且已不再被组件运行链使用。
- **当前结果**:逐组 inventory 已覆盖双 Web、生成物/lockfile、`ops/`、`distribution/`、`tools/`；
  已纠正双产品真相、收敛 Python 3.11 锁定冗余、修复 Infra 生成来源和断裂 MCP wire 工具。
  Cockpit Legacy Web 与专属运维资产已退役；现役 package lock、Ops/Distribution 投影与发布资产保留；六组 Hand
  runtime/architecture 发布包已按当前编译输入重建，并新增确定性 freshness 常驻门。
- **下一步**:在可达核心/北京/Singapore 宿主核两个 tunnel compat copy 和一次性迁移的真实安装/完成状态；
  继续迁移 workflow seam 断言再删其测试脚手架。
  `oc_app/**` 按本轮 Founder 指令排除，另行授权后审计。外部证据齐全前不删除上述候选。
- **验收**:全量测试、生产启动/发布/回滚/恢复演练、核心 Founder E2E 和存储 Doctor
  通过；删除前后保留可追溯 commit 与可执行回退路径。
- **盘点**:[`docs/research/repository-redundancy-audit-2026-09-12.md`](research/repository-redundancy-audit-2026-09-12.md)

---

## Founder Communication V2 是否需要、以及如何引入

- **状态**:⏸ 只保留待评估项，V1 使用期内不施工 · **归属**:founder / founder-communication
- **当前决定**:V1 只有确定性硬编码 Producer、持久 Inbox、Founder 全量 Pull；不包含订阅、屏蔽 Policy、
  幕僚长/Chief of Staff、Candidate/handled/escalated 状态机、模型判断、Agent Role/Tool 或通用 Push API。
- **为什么不预设 V2**:先观察 V1 的真实信号量、漏报、噪声、处理延迟与重复模式；没有证据前，不能默认中央
  Policy 或幕僚长一定必要，也不能提前决定采用规则还是模型。
- **以后重开时先回答**:① V1 的具体痛点是什么；② 能否继续由 Producer 合同解决；③ 若确需中间层，谁拥有
  判断及审计责任；④ 如何保证 owner truth 仍只通过 ref 访问；⑤ 如何避免 Agent 自称重要即可直投 Founder。
- **引用**:[ADR-0134](adr/0134-founder-communication-bus-v1.md) ·
  [`Founder Communication V1 详细设计`](briefs/founder-communication-bus-v1-detailed-design.md)

---

## LOOP 自进化真实 Provider 实验

- **状态**:⏸ 2026-10-13 Founder 决定延期为独立实验，不阻塞 Phase 1–11 发布收口 ·
  **归属**:founder / team-learning
- **当前事实**:阶段 7 已证明候选、人工审核、建设记录和来源链的确定性合同；这些 mock/contract
  结果不能证明真实 Provider 生成的候选质量，也没有证明应用 Team 声明后新 Session 的行为变化。
- **下一步**:先选定真实实验对象并定义可判定的成功标准、预算、停止条件和回滚方式，再执行
  “Session 证据 → 受限候选 → 人工审核 → 应用回执 → 新 Session 行为验证”的完整闭环。
- **验收**:真实 Provider 实验留下可追溯的输入、候选、Founder 决策、应用版本与行为变化证据；
  失败或无改善也形成明确回执，不以合同 mock 冒充质量结论。
- **引用**:`docs/runbooks/cockpit-next-system-e2e-review.md` §阶段 7、阶段 12 ·
  `frontend/web/e2e-system/journeys/team/draft-governance.spec.ts`

---

## 统一 Session 沉淀与 Project / Team 整理入口

- **状态**:⏸ 产品方向已确认；Founder 决定 2026-11-04 只记录，今天不实施 ·
  **归属**:product / project-knowledge / team-learning / cockpit
- **当前决定**:把“沉淀”作为面向当前或最近 Session 的统一用户动作；系统从已授权工作中提取长期价值，
  与现有 Project 文档和 Team 声明对账后，形成 Project knowledge promotion、Team construction 或
  no-action。“挖掘”降为内部分析与条件式外部发现，“整理项目 / 整理团队”是存量维护入口，“升级”是应用并
  验证后的结果。运行中心默认首页未来收敛为跨机器、跨 Agent、跨 Provider 的统一“工作记录”目录，作为
  Project/Team 沉淀的 Session 原材料池；Project 和 Team 各自把“沉淀”上移为一级产品入口。不得为此创建第二份
  Session 存储、Project 文档树、Team Blueprint、中央审批真相或通用工作流引擎。
- **当前基础**:`/learn` 已能从当前 Session 分流 Project Resource 与 Team draft；Root Task 已能把精选
  findings 提升为六文种 Project 长期文档；TeamLearning/TeamAcquisition 已有 Session 推荐、候选建设、
  目标验证、Draft 和 receipt。Runtime Center 的“全部现场”已经能分页汇总不同机器、Agent、Workspace、Project
  和 Task，并支持筛选；缺口是它仍偏实时运维，Resident/Notebook 等 Session 索引分散，尚无统一工作记录语义、
  受控 Project Session 提升来源、Project 文档整理器、Team 结构整理器和极简产品面。
- **下一步**:现在不做。未来重新立项时先完成 research §12 W0：冻结 Runtime Center / Project / Team 的极简
  IA，枚举用户可见 Session 来源，并为现有 Runtime Center、`/learn`、Project Knowledge、TeamLearning/
  TeamAcquisition 建立复用/缺口矩阵。只有真实恢复、幂等或跨 owner 回执缺口被证明后，才决定是否增加
  `WorkCurationApplication` 或 Curation record；再按 W1→W5 推进，不能先造新内核，也不能只改导航形成假入口。
- **验收**:真实完成“跨机器/Agent/Provider Session → 统一工作记录”“Project Session → 长期文档”
  “Root Task → Project Git receipt”“近期 Session → Team Skill → 应用 → 新 Session 行为变化”
  “整理 Project/Team 产生可审 diff”五类 journey；无价值内容返回 no-action；刷新、中断和并发不重复应用；
  普通用户不需要选择 Session 清单、落点、文种、Provider 或 Team change kind。
- **引用**:[`Session 沉淀、Project 文档与 Team 演进的统一产品抽象`](research/session-curation-project-team-simplification-2026-11-04.md) ·
  `oc_app/modules/project/application/knowledge_promotion.py` ·
  `oc_app/modules/team/application/learning.py` ·
  `oc_app/modules/team/application/acquisition.py`

---

## ★ 推进次序(总纲 —— 先读这条,再读下面任何一项)

创始人定 2026-08-03。**下面每一项「什么时候轮到它」由这三阶段裁决,不由条目自己的紧迫感裁决。**
一项技术上无堵点、且很想做,不等于现在该做 —— 先看它落在哪一阶段。

**阶段 1 · 跑通 + 用起来(← 当前所在)**
把现有流程端到端跑一遍、连续用一段时间,确认基础功能没问题。
只做:让主路能跑通、修挡路的 bug、补**会静默失效**的可观测(静默失效在使用期里等于没在用)。
不做:成本/用量统计、新自动化能力、任何优化。

**阶段 2 · 把自动化流程搭起来**
auto-company、graph engineer、loop engineer 那一类。
⚠️ 后两个**仓内零落点**(全仓 grep `graph.engineer` / `loop.engineer` 无命中)—— 它们目前只是名字。
进本阶段前先各自定义:是什么、边界在哪、与现有 Workflow/WorkItem 什么关系。
auto-company 那批提案已有出处(见「目标层/组合层治理」节的挂起下游)。

**阶段 3 · 拿用量成本去优化自动化流程**
到这一步才建用量探头,用真实成本反过来削自动化流程里贵而不值的环节。

### 这条次序自己的代价与欠账(记下来,别到时候重新推一遍)

- **已知接受的代价:token 是时间序列,不采就没有、补不回来。** 阶段 3 之前不建探头 =
  阶段 1、2 期间的真实成本分布**永久缺失**,阶段 3 起才开始攒,且要再等一段才够判断。
  **这是明知的选择,不是遗漏** —— 将来别把它当"当时漏了"重新捡起来吵。
- **阶段 3 的探头有两个消费者,别只照一个设计**:① 目标层的 S4 注意力份额要的是
  **per-project**(我说 50% 创业,实际烧在哪);② 本阶段自己要的是 **per-step / per-workflow**
  (自动化流程哪一环贵而不值)。两者维度不同,设计时一并考虑,别建完 ① 再返工。
- **阶段 2 与「注意力配额错配」那条直接相撞,未裁决**:那条把 auto-company 提案批挂起,
  理由是「全部作用在 amplifier 域,裁决前推进等于给配额为 0 的域加料」;而本次序的阶段 2
  正是要推进它们。**实质等于选了该条的 A 案**(承认当前就是要建工具),但 `budget` 只有创始人能手改。
  → 待创始人在阶段 2 开工前明确:改 amplifier budget 到真实值,还是知情地在 0 配额域上推进。
- 原 Goal/Area S4 份额估算已随 Project Tree 收敛退役；当前 Portfolio 只报告可验证的 Project/Work 事实，
  不再从卡片数量推导成本或注意力比例。若阶段 3 建立真实成本遥测，应作为新的显式能力设计。

---

## Resident OC 对话 Token 成本优化

- **状态**:⏸ 归入阶段 3，当前不优化 · **归属**:`resident-hermes` / agent-interface ·
  **决定**:2026-09-05 创始人裁定先确保功能和真实使用稳定，成本优化只留基线与目标。
- **分析方法（以后沿用，不要只看最终回答长度）**:
  1. 从 Hermes Provider `state.db` 的 `sessions` / `messages` 取每个 Cockpit Session 的
     `input_tokens`、`cache_read_tokens`、`output_tokens`、`api_call_count`、`tool_call_count`；
  2. 用 `agent.log` 的每次 `API call #` 校验各轮 raw input 与 cache 命中；本次实测表明
     Session 级 **逻辑总输入 = `input_tokens + cache_read_tokens`**，其中 `input_tokens` 是未缓存输入；
  3. 按 message role 统计 Tool 返回字符数，再拆出 `result`、`structuredContent` 与安全包装的大小；
  4. 将新 Session 首调用、后续渐进调用、并行 Tool 轮次和缓存命中分开比较，
     同时记录问题类型与实际打开的 Role/ref，避免把路由过宽误判成模型单价问题。
- **2026-09-05 实测基线**（均为一句短问题的真实 Cockpit 对话）:
  - 产品设计相关 Role:3 次模型调用，逻辑输入 34,621，未缓存输入 25,981，
    输出 569，Tool 返回 19,057 字符；
  - 当前系统 Task:6 次调用，逻辑输入 97,806，未缓存输入 35,214，
    输出 1,297，Tool 返回 53,693 字符；
  - 软件开发相关 Role/Skill:3 次调用，逻辑输入 43,961，未缓存输入 34,873，
    输出 1,359，Tool 返回 59,160 字符。
- **已确认结论**:当前属于“功能验证版”的成本水平，对日常高频 Resident 问答明显偏高。
  新会话首次模型调用约 8,700 input tokens（其中持久化 system prompt 约 6,113 字符）；
  累积放大主要来自 Tool 返回体、后续轮次重读和不稳定的 cache 命中。
- **最大的已证实可避免成本**:Contexture 按 MCP/SDK 兼容行为在 wire 上同时提供
  text `content` 和 `structuredContent`；Hermes 的通用 MCP adapter 又显式将两者合并后注入模型，
  使相同业务数据重复。这是 **Hermes host 上已确认的消耗**，不能推导所有 Agent
  都会支付双份 token，也不应通过破坏 Contexture 的通用 MCP 返回来修复。
- **未来优化目标**:先在 Hermes 通用 MCP 结果适配层做语义去重——当 text 只是
  `structuredContent` 的序列化表示时，模型只收一份；文本包含额外解释、媒体或错误时才保留两者。
  随后再评估固定提示/Tool schema 底座、`discover/open` 投影粒度、Resident Role 路由准确性
  和 cache 稳定性，不得为省 token 删掉回答所需的业务证据。
- **验收原则**:用上述同类问题做 before/after；模型上下文不再含语义重复的两份载荷；
  Cockpit 可展开执行轨迹仍保留完整原始发送/返回内容；回答正确性、渐进披露顺序和其他 MCP
  客户端兼容性不回退。
- **下一步**:阶段 3 开始时，先固化一个可重放的 Token 基线脚本和去重语义测试，
  再改 Hermes MCP adapter；这之前只采样真实使用数据，不施工。
- **引用**:`hermes/tools/mcp_tool.py` 的 `content + structuredContent` 合并逻辑 ·
  `hermes/agent/tool_dispatch_helpers.py` 的 untrusted Tool 包装 ·
  `oc_app/platform/connectors/oc_app_client.py::_payload` 的优先 structured/fallback text 对照 ·
  [`docs/briefs/resident-oc-prompt-plane-and-execution-trace.md`](briefs/resident-oc-prompt-plane-and-execution-trace.md)

---

## runlog 写侧导出与备份接线

- **状态**:⏸ 暂不做 · **归属**:context/memory · **决定**:2026-08-08 本轮先不施工,只留 TODO
- **当前事实**:`oc run` 已在每次 Hermes ACP run 完成时把 JSONL 写入本机
  `~/.oc/runlogs/<project>/<date>/`；这解决的是**单机 Runner 运行记录**，还没有接入 Storage 中心
  `runlog://` authority。
- **剩余缺口**:① 本机 JSONL 如何汇入 Storage 中心 runlog；② 导入后 ref/owner/visibility 如何生成；
  ③ 保留与清理周期；④ `oc run logs --push`、集中备份和异机恢复。上述闭环完成前，
  current design 不得声称“自动归档 + 自动 Git”。
- **下一步**:以现有 JSONL 为唯一输入格式设计 central export/import → 接 `runlog://` 解析与权限 →
  实现 push/retention/backup → 空根恢复验收后再翻 carrier 状态。
- **引用**:`runner/oc_runner/runlog.py` · `runner/tests/selftest_acp_driver.py` ·
  `docs/design/20-modules/knowledge.md`

## Storage durable Git 异机备份接线

- **状态**:⏸ 暂不做,不阻塞首轮 Storage 切根 · **归属**:infra/storage ·
  **决定**:2026-08-12 创始人裁定先留 TODO
- **堵点/why**:`durable/git` 的 secret 扫描、单向 push、`ls-remote` 复验与 Doctor 回执机制已完成,
  但尚未指定独立远端与定时任务。首轮切根接受这项风险,严格
  `doctor.py --require-backups` 会继续保持红,不得伪造回执或把本地 commit 当异机备份。
- **本轮风险接受**:创始人选择 fresh cutover，旧 Memory/WorkItem/Kanban 业务数据不迁移、可删除，
  因而它们不再是备份门。**Hermes 启动必需的 config/credential/profile/cron 属 Provider 运行资产，
  不在“旧业务数据可丢”范围内**；切根必须保住它们，但首轮仍没有离机灾备。
- **下一步**:以后创建独立私有远端 → 配置单向 push/cron → 取得 verified receipt → 空目录 clone、
  schema/import hash 验收。新根在此之前的损坏/丢盘风险由本次决策显式接受。
- **引用**:`storage/storage-ops/backup_git.py` · `storage/storage-ops/doctor.py` ·
  `docs/briefs/storage-custody-convergence-spec-and-plan.md` §9

## Storage Desk / Provider 异机 snapshot 接线

- **状态**:⏸ 暂不做,不阻塞首轮 fresh cutover · **归属**:infra/storage ·
  **决定**:2026-08-12 创始人采纳建议,首切后再接
- **已有机制**:`backup_snapshot.py` 已提供 manifest、checksum、secret gate 与空根 restore；缺的是
  独立故障域的真实目标和周期任务，不得把 `$OC_STORAGE_ROOT` 内第二个目录冒充备份。
- **建议落点**:优先 S3-compatible object storage，启用服务端加密、版本化、生命周期与不可变/保留策略；
  若先用本机方案，只能是独立挂载卷，且仍不算异机恢复。
- **范围**:Central Desk 全量；Hermes Provider 只做白名单 snapshot，secret/登录凭据走独立加密恢复。
- **下一步**:配置 `OC_STORAGE_SNAPSHOT_ROOT` 或对象存储 adapter → 定时 snapshot → 空根 restore drill →
  给 Doctor 写 verified receipt 并恢复严格 `--require-backups` 门。
- **引用**:`storage/storage-ops/backup_snapshot.py` · `storage/storage-ops/doctor.py` ·
  `docs/design/60-data/storage.md`

## Claude Code 物化态与 CC05 盲测重新对齐

- **状态**:📌 旧故障已消失，剩余验证面收尾 · **归属**:core/e2e
- **当前事实**:本机 `~/.claude` 已有 OC commands、agents 与 hooks；`/work` 等命令存在，
  CC05 当前文件名探测也能命中。旧台账所写“四个目录全空 / Unknown command”不再成立。
- **剩余缺口**:最新 dry E2E 报告仍曾把 CC05 记成 skip，说明测试运行时的 HOME/profile
  与真实物化根可能不是同一个，或报告生成于物化之前；不能再把该 skip 解释成“声明在、现实没有”。
- **下一步**:在核心机以 E2E 实际 actor HOME 重跑 CC05 → 报告应 pass；若仍 skip，输出其解析到的
  `OC_CC_HOME`/HOME 与 hook 根（只报路径，不读凭证），修测试环境定位。
- **引用**:`e2e/cases/cc-collab.sh::tc_CC05` · `distribution/tests/selftest_native_install.py` ·
  `distribution/apply/package_applier.py` · `.gen/oc-app-capability-manifest.v2.json`

## 目标层 / 组合层治理（历史记录，已由 Project Tree 取代）

> 本节记录旧 Goal/Area 模型下的判断过程，不再是当前待办。Area/Goal 已成为普通 Project tag；旧 budget、
> S3/S4 阈值和传感器均已退役。未来如需注意力预算，必须基于真实遥测重新立项，不能复活旧模型或旧估算。

- **注意力配额与实际投入的错配待裁决(声明 amplifier 0% · 实际近 100%)**:`areas.yaml` 声明
  venture 50 / growth 30 / learning 20 / **amplifier 0**,而 `focus.yaml` 的 `main_thread`
  (「OC Cockpit Phase 1 落地」)与全部 3 条 `week_top` 都在 amplifier;venture 侧最重的目标
  `first-3-users`(horizon 2026-Q4,`why` 写明"外部用户是唯一能证伪这个命题的东西")没有任何
  已确认在产的自动线。唯一通向 venture 的 idea-top3→WorkItem，最后一次现场证据停在
  2026-06-15，当前远端是否恢复待复核(见本文件「idea-factory 数据通路」节)。仓内 workflow
  声明同向:7 条里 4 条指向 amplifier,0 条指向 `first-3-users`。
  ⚠️ **这次偏移在 `areas.yaml` 第 20-21 行被提前预言过**("amplifier 消耗最大而配额为 0,错配度
  会顶格 —— 这恰恰是 ADR 0073 建这一层要捞的那句话")。机器验收已经证明 S3 真板读数可用；
  但 S4 仍只有 cards-only 估算、没有 per-project token 源，阈值也未经过 4–6 周真实噪声校准。
  2026-08-02 的这次业务裁决仍由创始人手工完成，不能把机器通路绿等同于判断已经自动发生。
  **只有两条诚实解法**:(A) 承认当前就是要建工具 —— 手改 amplifier budget 到真实值,并同步处理
  `first-3-users` 的 horizon(改期 / 标 `dropped` / 承认不达成);(B) 维持 budget,把注意力真挪过去
  —— 先判 idea-factory 断线是修还是杀,再把自动化对准 venture 而非 OC 自身。
  **最糟是第三种:budget 写 0、注意力 100%、两边都不动** —— 那目标层退化成装饰,比 `areas.yaml`
  注释担心的"编一个数字"更糟(留一个永不被执行的数字,比编一个还糟)。
  状态:⏸ **创始人裁定 2026-08-02 本轮不做**(OC 本身尚需一段使用调试期,现在改配额等于按未成熟
  状态定基线)· 归属:创始人(`budget`/`status` 任何工具不可写,只能手改 —— Goodhart)·
  堵点:OC 未进入稳定使用期 ·
  下一步:待 OC 进入稳定使用期后在 A/B 间裁决。硬触发点 = `first-3-users` 的 horizon 2026-Q4
  到期强制复盘 —— ⚠️ **该纪律目前无执行者**,本条即是它的人工替身,别指望系统自己提醒 ·
  **一并挂起的下游**:2026-08-02 对照 `github.com/MaxMiksa/Auto-Company` 得出的一批提案
  (给 workflow 接回边使其读自己上一轮产出、把人在环从"闸"改成"舵"、接力棒事务性校验回滚、
  用产物合法性而非退出码判进展)。选 A 则整批有效;选 B 则须先重新对准 venture 再谈。
  ⚠️ 那批提案全部作用在 amplifier 域,**在本条裁决前推进等于给配额为 0 的域加料** ·
  🔺 **2026-08-03 更新 —— 本条被顶部「推进次序」逼到台前**:该次序的**阶段 2 就是要推进这批提案**
  (auto-company / graph engineer / loop engineer),即实质上走了 A 案的路,却没走 A 案的手续
  (手改 amplifier budget + 处理 `first-3-users` 的 horizon)。两份文字现在互相矛盾,必须有一份让步。
  **要么** 在阶段 2 开工前把 budget 改到真实值(= 正式选 A,本条随即关闭);
  **要么** 明确记一句"知情地在 0 配额域上推进,budget 暂不动",让它是一次**有署名的选择**
  而不是漂移。⚠️ 最坏仍是原来那个第三种:两份文字都留着、都不动 ·
  引用:`oc_app/modules/goal/adapters/declarations/areas.yaml` §20-21 ·
  `oc_app/modules/goal/adapters/declarations/goals.yaml`(first-3-users) ·
  `oc_app/modules/goal/adapters/declarations/focus.yaml` ·
  [ADR 0073](adr/0073-goal-layer-fifth-channel-attention-budget-truth-source.md) ·
  [ADR 0076](adr/0076-area-goal-two-horizons-content-domains-gap-cards.md)。

- **project-learner 的“判断质量”只剩人工 T2 验收**:B1(goal 声明层)· B2(project-ops 机械脊柱)·
  B3(角色 + SOUL + cron 哨兵)均已落地；核心机已运行完整机器验收，结果 **39 过 · 0 败 · 13 跳过**，
  T1-C 也已用 20 块真板验证，其中 11 块有 `last_move_at`。故“不曾跑过 profile/真数据”的说法已失效。
  仍未证明的是它**说得对**：该合并的是否合并、该沉默时是否沉默、六条判断质量特征是否成立。
  状态:待人工验收 · 归属:创始人 · 下一步:按 brief §9.9 只执行 T2 六条人工判断与浏览器观察，
  不重跑已绿的 T0/T1 当作进展 ·
  引用:[`docs/handoff/2026-07-27-goal-layer-acceptance/004-core-report.md`](handoff/2026-07-27-goal-layer-acceptance/004-core-report.md) ·
  [`docs/briefs/project-learner-spec-and-plan.md` §9.9](briefs/project-learner-spec-and-plan.md)
- **阻塞根源:全仓没有 per-project token 成本源**。B5 实施时核实:`oc_app/hosts/workers/team_usage.py` 装配的两个探头
  (`hermes_usage` = skill 激活计数 · `gateway_usage` = 网关 prometheus)与 `oc_app/modules/team/adapters/usage.py`
  (只折叠 skill 事件)**都不是 token、也都没有 project 维度**。
  所以 S4 的注意力份额现在只能跑 `cards-only` 基准(按卡动估算,已在输出里显式标明精度低),
  而不是设计的 `cost+cards`。
  **2026-11-22 更新**:Team 用量收集(`team_usage`/`team_otel` worker、`usage*.py`、`otel_usage.py`、
  `oc_usage_*` 表)已在数据+动作第一轮 D10 整体删除;下文「OTLP 接收端/`usage.py` 窄改动」的起点已不存在,
  到阶段 3 若要做成本源须从新设计接收端开始。
  状态:**⏸ 归入阶段 3(见顶部「推进次序」)** —— 技术上无堵点,但按次序不在阶段 1/2 做 ·
  归属:architect ·
  下一步(到阶段 3 再动;以下选层结论 2026-08-03 已取证,别重新调研):
  - **选手侧 OTLP**。网关排除(`substrate/tool_access/gateway/config.yaml` 全是 MCP backend,零 LLM 流量,
    最细标签是 role 不是 project);router `cli-proxy-api` 只能覆盖大脑 `think`,**看不见 CC 手**
    —— 手是 `claude -p` 带 OAuth 直连 Anthropic（当前 Hand 声明见 `oc_app/capabilities/team/hands.py`），
    而手才是大头。
  - **消费端已建好在空转**:`oc_app/modules/project/adapters/portfolio_sensors.py` 的 `cost+cards` 分支完整存在；
    但旧 `slug_from_path()` 已随 Brain MCP 退役，实施时必须在 OC Client/Project API 边界重新建立可测试的
    root fingerprint → Project ref 归属，不得从历史代码复制隐式 slug 规则。喂进 `cost.by_project` 后，
    `sensors.py` 无需改业务算法。
  - **动工前先 spike 两个未知量**:装着的 CC 版本 metrics 里有没有 token 字段;
    `OTEL_RESOURCE_ATTRIBUTES` 会不会挂到 metrics 上。当前 `oc_app/modules/team/adapters/otel_usage.py` 只收 `/v1/logs`,
    且全仓**没有任何地方设过 `OTEL_METRICS_EXPORTER`** —— metrics 管道两头都没接。
  - 之后约六处窄改动:`hands.yaml` 加 metrics 导出 + 注入 project 属性 → `otel_usage` 加 `/v1/metrics` 分支
    与 token fold → `oc_app/modules/team/adapters/usage.py::record()` 加 project/token 字段 →
    投影发 `cost.by_project`/`cost.unattributed` → 在 Cockpit snapshot contract 与 assembler 中显式放行
    (construct 式，不列会静默丢)。
  ⚠️ 设计时一并考虑阶段 3 的另一个消费者(per-step / per-workflow),别建完 per-project 再返工 ·
  引用:[`docs/briefs/project-instance-attribution-spec-and-plan.md` §1.3](briefs/project-instance-attribution-spec-and-plan.md)。
- **阈值未经真实数据校准**:`oc_app/modules/project/domain/portfolio_thresholds.yaml` 的 7 个阈值是**拍的**
  (idle 30/90 · mismatch 15/30 · blocked 14 · 归属 20%)。第一版必然要么太吵要么太哑。
  状态:待观察 · 归属:创始人 · 堵点:B5 已落地,现在缺的是**时间** —— 核心机连续跑 4-6 周 ·
  下一步:按实际噪声率调一次(**改 yaml 不改代码**)。
  ⚠️ 判据要先定,否则"感觉太吵"会变成随手改阈值:
  **高频误报**(标了 high 但你看完什么都不做)→ 调松;**漏报**(你自己发现的问题它没标)→ 调紧 ·
  引用:ADR 0074 §五代价 3。

---

## Memory 人侧正文读面与 Provider profile 记忆清理

- **人侧正文读面尚未建**:Memory 已不是“整体未建”。当前已经有 Storage 中心路径、
  `memory.global/project.memory/work.unit`、owner × project.members 可见性、Basic Memory 派生索引、
  `recall_memory/context_read` 读面和 `memory_doc_write/learn_deposit` 写面；Cockpit Snapshot 也会投影索引/ref。
  真正缺的是**给人看的正文面**：现有 UI 只能展示 ref，不能在授权后按需浏览/搜索正文。
  状态:待设计 · 归属:创始人 + architect · 下一步:在“独立 Memory 页”与“Project/WorkItem 横切抽屉”间
  选最小形态 → 正文仍经 OC App 权限读、按需取、不进快照 → 补跨 principal 同貌负例与浏览器 E2E ·
  引用:[`docs/design/20-modules/knowledge.md`](design/20-modules/knowledge.md) ·
  `oc_app/modules/memory/application/service.py` · `frontend/workspace/src/query/views/project.ts`

---

## records 工作面收尾(ADR 0061)

- **CI 引用完整性检查常驻化**:G4 两次抓到"CI 引用了 install 没拷的文件"(0057 两件 + ops-doc.schema),
  该把"workflow 引用的每个脚本/schema 必须存在"做成 selftest/CI 常驻检查而非一次性回归。
  状态:**部分已做**(ADR 0086)—— `api.validation_errors()` 规则 8 已常驻:注册表声明的每个
  `schema`/`template` 必须出现在 `install-context.sh` 的 cp 清单里(红绿例在
  `validate_carriers.py --selftest`);另加了**自装件不漂门**(`context-validate.yml`)。
  ⚠️ **剩余缺口**:CI workflow 自己引用的脚本(如 `adr-validate.yml` 里的 `gen-*-index.py`)
  仍无存在性检查 —— 规则 8 守的是注册表→install 那条边,不是 workflow→脚本那条。
  归属:architect · 下一步:给 `adr-validate.yml` 模板里引用的每个脚本加一条存在性断言 ·
  引用:`context/api.py::validation_errors` 规则 8 · 狗粮 G4 完成记录(git 历史 docs/work/0061-records-work-plane/)。
- **docs/product/ 根出生**:spec 的 prd_ref 现为 warn 引导;首条 PRD(write-prd)立起后 validator 转硬门。
  状态:待做 · 归属:pm(创始人)· 引用:ADR 0061 后果/idp-standards-layer §3.1。
- **真孤儿检测(卡已关 work 文档还活)**:需联看板状态,gen-work-index/sweep 均只做本地可判定部分。
  状态:待设计 · 归属:architect · 引用:ADR 0061 ⑨/records_sweep.py docstring。
- **substrate 推导的"真相侧"问题**:registry 的 local_workdir 是容器句柄(/workspace/*、/one-creator),
  host 与容器视角都推导不出真相(live 实测:容器把 t2 的 one-creator 看成 t0)。现状:server 只信声明、
  host drift 检查对不可达路径跳过、本轮四项目人工取证写死。终态:推导跑在路径真实的一侧(容器内 ensure
  钩子或双句柄声明 host_workdir/container_workdir)。状态:待设计 · 归属:architect · 引用:reachability.py docstring。
- **存量项目补装 records 承载**:本机 creator-mesh/oc-e2e-demo/agentic-infra 未接入;容器侧项目逐个 install-context(幂等)。
  状态:待创始人拍板批量补装 · 引用:狗粮 G4 完成记录。

## idea-factory 数据通路

### idea-top3-to-cto 每日 cron(注册与否)
- **状态**:⏸ 等创始人拍板(A 先不注册 / B 照常注册 / C 先修北京)
- **归属**:创始人决策
- **当前可证事实**:W4 已按 payload date 生成稳定 run-id，同一份 payload 重试只复用同一 WorkItem，
  不会重复建卡。仓库**不能证明**北京当前榜是否仍停在 2026-06-15；那只是最后一次现场证据。
- **下一步**:先在北京侧只读核对最新 payload 日期 → 若仍陈旧，在 A/C 间定；若已恢复，
  再决定 B 并注册 `idea-top3-workitem.sh`。不要在未核当前数据前继续按“必然陈旧”推理。
- **引用**:`oc_app/hosts/workers/idea_top3_workitem.py` ·
  `hermes/scheduling/system_jobs/scripts/idea-top3-workitem.sh`(候选 wrapper，当前不在 system schedule manifest)

### 北京侧 top-3 生成 cron 恢复
- **状态**:☐ 历史故障待现场复核
- **归属**:创始人 / 北京暴露机(CC 够不到)
- **堵点/why**:最后一次现场证据显示当天榜生成 cron 未运行；远端运行态不在 Git 中，当前是否仍坏未知。
- **下一步**:登北京暴露机核 job 定义、最近成功时间与最新 payload → 若仍坏再拉起并观察下一轮；
  若已恢复，本项删除并回到上条注册决策。
- **引用**:`docs/briefs/dify-integration-draft-design.md` §4a

---

## L3 / 安全分区

### L3 proxy 主机防火墙 egress-only(可选加固)
- **状态**:☐ 未做(非阻塞,纵深加固)
- **归属**:创始人(需 root/网络权限:动网络栈)
- **堵点/why**:主隔离声明由 tailnet ACL 提供(`L3→大脑` default-deny)；“L3 ufw inactive”是历史现场事实，
  当前需先复核。加主机层 egress-only(只准出向北京、deny 核心内部)是纵深加固，但错规则会锁死 SSH。
  真 IP/端口走 gitignored baseline.local。
- **下一步**:先只读核 `ufw status`/nftables 与回滚通道 → 若仍未加固，按 runbook §3c 配白名单 + 负向验证。
- **引用**:`docs/l3-dmz-proxy-deployment-runbook.md` §3c · `docs/core-zone-firewall-baseline.local.md`(gitignored)

### 私域 Dify 去留
- **状态**:⏸ 等创始人拍板
- **归属**:创始人决策
- **堵点/why**:它当初为"安全中转"引入,但该角色已归瘦 Python 消毒代理(小 TCB 更安全)。私域 Dify 只剩"叶子 LLM 工作流→MCP tool"这一甜区价值(可视化调 prompt / RAG / 分支)。有此类叶子流需求→留并正名为"核心区叶子工具工作室";无→下线(canary 已证接线,flows 在 git,重起成本低)。
- **下一步**:定"近期有没有一条要用可视化/RAG 的单工具流";据此留/下线。
- **引用**:memory「DMZ消毒proxy的安全边界」· `docs/briefs/dify-integration-draft-design.md` §4

### notebook / studio 暴露形态按穿透分级复核(ADR 0082)
- **状态**:☐ 未做(判据已立,现存暴露未逐条对齐)
- **归属**:创始人 + architect
- **堵点/why**:ADR 0082 按「写入内容可控性」判档。notebook 的笔记正文**无中介**地被大脑/手直接读取(= 向 agent 注入指令),且 Space Lua = 代码执行 → 当前落**私域不可控面**;studio 是大脑完全控制台,同档。`docs/remote-access.md` 现行程序给的是「应用密码 + IP 白名单/mTLS」的**补偿控制**。需核实 `notebook.enjoyapier.cloud` 当前是否仍启用,再决定:退回 tailnet-only、还是补齐前置(关 Lua / 只读暴露 + `approvals.mode: manual`)后降到可控面。
- **下一步**:①在核心机核 `nginx -T` 实际启用的 site 清单 ②按判据逐面记档 ③不满足即下线站点(保留 conf 可回滚)。
- **引用**:[ADR 0082](adr/0082-reach-tiering-open-controlled-uncontrolled-surfaces.md) · [`docs/design/70-operations/operations.md`](design/70-operations/operations.md) · [`docs/remote-access.md`](remote-access.md)

### Hermes cron 的 job payload 锁成模板闭集(ADR 0082 前置)
- **状态**:🟡 通用 Schedule 写面仍接受自由 prompt
- **归属**:architect
- **当前事实**:`ScheduleApplication.create_schedule()` 与 `update_schedule()` 仍把调用方提供的自由 `prompt`
  交给 Hermes provider；owner/founder 授权解决“谁能写”，没有解决无人值守内容是否属于受审白名单。
- **下一步**:把 Schedule 写面改成具名模板/脚本闭集，或只允许已安装 no-agent script，拒绝自由 prompt；
  在此之前不把通用 cron 写面开放到公网 Bot。
- **引用**:[ADR 0082](adr/0082-reach-tiering-open-controlled-uncontrolled-surfaces.md) §4 ·
  `oc_app/modules/schedule/application/service.py`

### 私域不可控面(chat / founder-ambient / 记忆写入)—— 本轮只标记不做
- **状态**:📌 已记·创始人裁定本轮不做
- **归属**:创始人
- **堵点/why**:这些面的写入是**自由文本、即时、无中介**地成为 agent 的指令与身份。一次成功的 prompt injection 会污染此后**所有**任务的行为,且事后极难发现与回滚。**不接受「先开着以后再收窄」**。
- **下一步**:不做。将来要做的前置 = 把写入从「自由文本直连上下文」改造成「经中介的可审写入」(提案 → 人确认 → 落盘的两段式,或对外来内容做出处标注与信任分层)。
- **引用**:[ADR 0082](adr/0082-reach-tiering-open-controlled-uncontrolled-surfaces.md) §8

---

## 议事面需按 OC App 现状重新立项

- **状态**:☐ 待产品裁决 · **归属**:创始人 → architect
- **当前事实**:旧 Brain MCP 的 `oc-discuss.py`、同步 `profile_ask` 与对应 Tool 已退役；当前只保留
  `team-discuss` / `team-consult` Profile 声明，没有可执行 council 状态机。旧 TODO 对 speaker selector、
  transcript 和 `skip_memory` 的实现级修补已无对象，不能继续当现状任务。
- **下一步**:先决定是否仍需要多 Profile 议事；若需要，先定义“待裁决分歧清单”的 typed schema、调用预算、
  ephemeral memory 边界和人工提交动作，再在 Team/Agent Run 的公开 API 上另立计划，不恢复旧脚本。
- **引用**:`oc_app/capabilities/team/profiles/team-discuss.md` ·
  `oc_app/capabilities/team/profiles/team-consult.md` ·
  [ADR 0111](adr/0111-deliberation-synchronous-and-folded-into-ask.md)

---

## team 注册表清理

### canary 接线验证件下线(throwaway,验完删)
- **状态**:☑ 已删除(2026-11 第一轮 D9，随外部工具转发一起删除)
- **归属**:CC(创始人确认后)
- **堵点/why**:`mcp-canary` Profile + `dify-canary` connector 是当初验证外部 MCP 接线的一次性件，已验通。
  留着是注册表噪音；但若“私域 Dify 去留”定为保留，它也可能转为正式探针，因此先等该决策。
- **下一步**:待“私域 Dify 去留”定案 → 删除或转正 Profile/connector → 重编 capability manifest 并验安装包。
- **引用**:`oc_app/capabilities/team/profiles/mcp_canary.py` ·
  `.gen/oc-app-capability-manifest.v2.json`（`team://resource/dify-canary`）

---

## 从 research 归档收割的待办(ADR 0057 P3.4)

### (条件性)迁 Mac 本地部署的一次性待办
- **状态**:⏸ 冻结(当前决策=暂不迁,见 `docs/research/deployment-mac-local-migration-assessment.md`)
- **堵点/why**:仅当"24×7 在线"约束改变、决定迁 Mac 时才激活;当前不适用。
- **下一步**:若将来决定迁移,按该评估档 §八 清单执行。

> 注(P3.4 triage):`docs/research/super-team-blueprint.md` 里的 seat-validator/gen-profiles.py 待办**已过时**；
> seat-validator 方案与旧 Team profile generator 均已退役，不收割。

---

## 基础设施外部运行态复核

### 生产运行态 single-facade 切换与旧容器退场
- **状态**:✅ 2026-08-27 已完成受控发布 · **归属**:infra/release
- **当前事实**:`oc-app` 已以生产 Storage 绑定 tailnet `:8932`；核心、北京 Panel/Gateway、
  公网登录、鉴权 MCP/REST 与 WorkItem 创建→读取→更新→取消真实链路均通过。五个旧容器
  `oc-private-edge`、`oc-cockpit-backend`、`oc-account-api`、`oc-runner-relay`、`oc-distribution`
  已按精确名称移除且未删除卷，旧端口无监听。测试后异机 Git 备份已远端验证，严格 Storage Doctor
  为零 error、零 warning；无临时环境注入的 compose 重入也已验证。
- **后续性能项**:原 Panel `/api/work` 当时约 553 KB / 31 秒，功能正确但冷浏览器会话可能超时；
  Panel 退出后该组合改由前端视图层（`frontend/workspace/src/query/views/work.ts`）直接读 `/v1/work/*`，
  分页/裁剪仍另立性能工作，不回退本项完成状态。北京 Panel/Gateway 及其 Tailscale sidecar
  override 已随 Panel 一并删除，原拓扑差异不再存在。
- **引用**:`ops/compose/stack.yml::oc-app` ·
  `tools/verification/check_final_architecture_readiness.py` ·
  `docs/evidence/cockpit/2026-08-27-refactor/DEPLOYMENT.md`

### Cockpit Hermes 真实模型终段恢复
- **状态**:✅ 2026-08-28 已归并到唯一 Resident Hermes 并真实验收 · **归属**:provider / infra
- **当前事实**:确认重构迁移把原腾讯 TokenHub/HY3 配置误换成了 LKEAP `tc-code-latest`。
  已从 Provider Git 备份提交 `5fcbf28c` 找回原凭据，将生产 Router 恢复为
  `https://tokenhub.tencentmaas.com/v1` / `hy3`，并让 `tc-code`、`brain-model` 两个内部别名都指向
  HY3。TokenHub 直连与 Router 双别名均为 HTTP 200。
- **验收**:公网 Agent Run `run_28b57bf68c9345dcb4ca489a36d6a005` 最终 `completed`，
  SSE 收到 `COCKPIT_HY3_E2E_OK`；强制重建 Router 后，第二个公网 Run
  `run_0a4c2884bd2843d294d937bdec73bce6` 仍为 `completed` 并收到
  `COCKPIT_HY3_RESTART_OK`。Browser 登录此前也已独立通过，故模型终段阻塞关闭。
- **引用**:`ops/compose/stack.yml::hermes-agent` ·
  `oc_app/modules/agent_run/adapters/hermes_gateway.py` ·
  `docs/evidence/cockpit/2026-08-27-refactor/DEPLOYMENT.md`
