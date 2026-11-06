# Hermes 独立 mock：部署、迁移、验收与回滚

更新：2026-11-06。本文由 Hermes 外部 Agent 包拥有。操作 owner：独立 Hermes 部署机的维护者；OC 的身份/Provider 注册由有权的
OC owner 在公开管理合同中完成。本文命令是交接步骤，不表示本次已执行部署、迁移或真实模型调用。

## 1. 目标与发布顺序

Hermes mock 继续承接日常对话、定时工作、Information、Notebook、Team，不限于测试、不因隔离下线。
OC 提供共享工作事实与公开 MCP；Hermes 拥有原生会话、私人记忆、日程和凭据。将来可替换或多 Agent
并存，但同一工作/日程必须明确唯一执行者，不能让旧新 Cron 同时写同一 Home 或重复执行。

1. **阶段一：** 产品部署隔离、离线门禁完成后，由发布 owner 推送 master；产品镜像、installer、
Marketplace 与 core 启停均不包含 Hermes，也不把它留作隐藏选项。
2. **阶段二：** 专用源码、客户端、UI、构建和兼容归档统一在根目录 hermes/。UI 不再从 Cockpit
构建，mock source 不再由 core Ops 获取。源码布局见 [隔离说明](../SOURCE-ISOLATION.md)。
3. **部署验收：** 在获准的部署机完成镜像、浏览器、原生运行、普通身份和恢复验证后，才能记录实际上线。
离线绿、代码推送、容器 healthy 和生产真实闭环是不同证据，不能相互代替。

当前合同依据：[最新实现交接](../../hermes/mock/INTEGRATION.md)、[生命周期入口](../../hermes/mock/operate.py)、
[私有预检](../../hermes/mock/preflight.py)、[迁移工具](../../hermes/mock/migrate.py)、
[独立装配](../../hermes/mock_runtime.py)。交接文件包含历史条目，优先顶部最新修正和当前源码。

## 2. 准备独立 source、制品和运行身份

命令均从经审核的仓库 checkout 根运行，部署目标为支持本机 Docker Unix socket 的 Linux 主机。
需要可用 Python 及 PyYAML、python-dotenv 等运行依赖、Docker/Compose、对本机 socket 的授权；
不要在运行命令时临时复用 OC 产品进程的环境。独立源码的 owner 入口仅使用 Hermes 自有代码。

- 必须保留根 hermes/（运行时只读挂载）；可从审核后的 checkout 单独复制此目录，但不能只有产品
镜像或一个脱离源码的 Compose。构建 checkout 和物化输出分别在 hermes/vendor/ 与 hermes/.gen/，
不使用 OC 的 vendor/ 或 .gen/。源码/补丁内容键保持一致，物理路径变更不是数据迁移。
- 上游 source 必须由 [mock 锁清单](../../hermes/mock/locks.yaml) 选择的两个 source lock 获取、校验和
应用补丁；`plan` 输出 commit、materialization key、build path。不要直接用未打补丁的 upstream image。
- 当前锁定 Agent commit 为 `29112bef099274229cadff79cdff7bf7b99c4b77`，materialization key 为
`c3dccc550a9f24ea46091ba2165939ffc75a9063651a5c011e131f692f438606`；WebUI commit 为
`3e8e425337a2a0d6d61fe8ee99fc949460604d4e`。以实际 `plan` 与锁文件一致为准；改变补丁需重新验证。
- Source commit/patch 固定不等于 OCI digest 或 apt/npm/pip 传递依赖全锁定；部署记录应另存实际 image ID、
架构和 source-volume 内容版本，不能宣称完全可复现。
- 外部模型路由、公开 OC HTTPS/MCP、现有 agentgateway/Omnigent 分别运营；mock 不启动、重置或替换它们。

### 五个普通身份及 Provider 配置

按 Conversation、Cron、Information、Notebook、Team 各准备一个普通 OC principal/token 和独立
agent-reported Provider 注册；不是 owner/admin token，不使用产品 reserved identity 或旧自动 provision。
每个 Provider 绑定对应 principal，ID 满足 `[a-z0-9][a-z0-9-]{0,63}` 且五个不同，五个 OC token 也必须不同。
注册的 offer ceiling 仅对应 `native.conversation`、`native.cron`、`native.information`、
`native.notebook`、`native.team`；报告中的能力声明不能授予额外权限。

每个普通身份还需其真实日常工作所需的最小业务 scope。不要因为“模型能聊天”便把 OC MCP admission
当成通过；必须用各自身份验证公开 discover/open、业务工具权限和四类 Resident report：

| 元数据 | 公开能力位置 | 验收要求 |
| --- | --- | --- |
| Provider | providers/report-observation | 绑定匹配、generation 与 ceiling 受约束 |
| Definition | automations/definitions/report | 原生日程/定义清单，不上传正文 |
| Run | automations/runs/report | 同一次稳定 Run 的 queued/running/terminal 与独立 sequence |
| Connection | connections/report-observation | MCP/渠道观测，不把被动可达当授权成功 |

上述是能力名称，不是可自行拼接的 opaque ref。发送器通过实际 MCP initialize、discover/open 获取披露的
ref，再调用既有合同；不配置 `HERMES_REPORT_REF`，不新建接收器，不导入 OC server 私有代码。
只发送有界状态、引用、digest、时间、token 统计，不发送 prompt、output、transcript、Cookie 或密钥。

## 3. 私有 env 与 Home/state 布局

由 owner 在独立 Linux 私有目录准备 mode-0600、非 symlink 的 launch env；不要提交、粘贴内容、
打印展开后的 Compose 或在日志中记录值。下面只列键名，不提供任何真实凭据。

| 必需键 | 含义 |
| --- | --- |
| `HERMES_MOCK_STATE_ROOT` | 独立绝对路径；不能与旧 OC storage 重叠，不用 symlink |
| `HERMES_OC_BASE_URL`、`HERMES_OC_MCP_URL` | 公开 OC base/MCP URL，不能携带 userinfo、query、fragment |
| `HERMES_MODEL`、`HERMES_MODEL_BASE_URL`、`HERMES_MODEL_API_KEY` | 显式选择同一个模型及外部路由，key 只存私有配置 |
| `HERMES_MOCK_UI_DIST` | 包含 index.html 的独立 UI 绝对制品目录 |
| `HERMES_MOCK_ORIGIN`、`HERMES_MOCK_PASSWORD` | 专属完整 origin（不带路径）与至少 24 字符独立密码 |
| `HERMES_WEBUI_PASSWORD` | 上游 WebUI 的独立密码，至少 24 字符 |
| `HERMES_<ROLE>_OC_TOKEN` | 五个普通身份；ROLE 为 CONVERSATION/CRON/INFORMATION/NOTEBOOK/TEAM |
| `HERMES_<ROLE>_PROVIDER_ID` | 五个独立注册并绑定该身份的 Provider ID |
| `HERMES_<ROLE>_API_KEY` | 五角色各自的私有原生 API key，不与 OC 产品 API_SERVER_KEY 共用 |
| `LARK_APP_ID`、`LARK_APP_SECRET`、`LARK_NOTIFY_CHAT_ID` | Hermes-owned LangBot 传输身份与允许的通知群 |

可选 `UID`/`GID`（未配置默认 1000）、`HERMES_MOCK_PROJECT`（默认 hermes-mock，与显式
`--project` 一致）、`HERMES_MOCK_FACADE_PORT`（默认 8788）、两个 `HERMES_MOCK_AGENT_IMAGE` /
`HERMES_MOCK_WEBUI_IMAGE` 镜像引用。`build` 固定生成 hermes-mock/agent:locked 与
hermes-mock/webui:locked；自选升级标签需 owner 另行保存/核验实际镜像引用，build 不会代为构建自选标签。
`HERMES_IDEA_TOP3_REF` 只能填写 owner 审核并由公开工具披露的 operation ref；缺少时该旧 job 阻塞，
不会回退内部 worker。可在私有文件提供非敏感 `OC_STORAGE_ROOT` 供重叠检查；未提供时 owner 仍须人工核对。

运行入口只对私有文件做一次不插值解析；shell 中模型/token、UID/GID、image/state 和 Compose 覆盖不继承。
私有文件禁止 `DOCKER_*`/`COMPOSE_*` 控制项，ambient 非空 `DOCKER_*` 会拒绝执行；入口固定本机
unix:///var/run/docker.sock 和临时空 Docker config，不使用保存的远端 context。不要用 `source` 私有文件
或另加 shell env 作为补丁，也不要把镜像仓库凭据写成这些控制项绕过拒绝策略。

布局（尖括号均为说明占位，不是实际目录）：

```text
<state>/conversation/               # 原生 Home，直接含 config.yaml、sessions/jobs
<state>/conversation-reporting/     # owner 预建，独立原生 report outbox
<state>/cron/home/                  # 原生 Home，含 config.yaml
<state>/cron/receipts/              # 运行/投递回执与持久证据
<state>/cron/workspaces/
<state>/information/home/           # 同级还有 receipts/、workspaces/
<state>/notebook/home/              # 同级还有 receipts/、workspaces/
<state>/team/home/                  # 同级还有 receipts/、workspaces/
<state>/langbot/                    # 从旧连接器数据只复制迁移；不再放在仓库或 Core 项目
<state>/rsshub-poller/              # feeds、去重与轮询状态；不再位于 OC_STORAGE_ROOT
<state>/n8n/                        # 可选 n8n 私有 store；仅 --enable-n8n 时挂载
```

五个 Home 的实际 config 必须已存在；private preflight 不自动 seed 新 Home。新安装也须先通过原生
owner 流程准备合法 Home，再使用此入口。owner 预建独立 state 根、迁移目标的父目录和
conversation-reporting/，核对实际 UID/GID 可写权限；不能为修权限而递归修改旧 OC storage。
原生 sessions/jobs、ledger/outbox、receipts、workspaces 必须保留。
LangBot 与 RSSHub 是 Hermes Information 的直接单消费者依赖，必须在旧 writer 停止后使用
`--direct-component langbot|rsshub-poller` 迁移到上述目录；源数据仍保留。n8n 当前未运行时只预建独立目录，
不得为了“迁移”伪造旧数据；以后启用需使用 `--enable-n8n` 和独立 `N8N_ENCRYPTION_KEY`。

启动 bootstrap 只在校验后更新**副本** config 的显式 custom model、base URL、环境引用 key、公开 MCP
URL/Authorization，保留已有 MCP headers（包括 Contexture-Select），不会覆盖私人记忆或日程。
复制 Home 中的 .env/.op.env 保留；若其键与私有 launch 冲突，启动在 config 改写前秘密无值报错。
这通常意味着旧 OC token/模型/API 绑定尚未由 owner 协调，不是允许删凭据、忽略报错或自动覆盖的理由。
owner 应保留原件，仅在新副本按审核后的凭据方案解决冲突，再重新预检；锁定 mock patch 保证 reload/
dotenv/profile secret scope 不重新夺回旧值优先级。

## 4. 安全复制迁移：先停 writer，再生成清单

先盘点旧容器实际挂载、五角色路径、原生日程开关、已知在途执行、报告回执和旧镜像。只停止旧 Hermes
writer/ticker（含会写同一 Conversation Home 的 WebUI），不要停 core、gateway、router 或 Omnigent。
暂停日程/等待在途结束是 owner 的运行操作；`--writers-stopped` 只是声明，不会检查或停止进程。

以下示例仅展示参数；用真实绝对路径替换占位目录，**对五个角色逐个执行**，不能把示例当自动迁移脚本：

```bash
python hermes/mock/migrate.py preflight --role conversation --source-type home --source /old/conversation-home --destination /new/mock/conversation --manifest /private/conversation-copy.json
python hermes/mock/migrate.py preflight --role cron --source-type state --source /old/cron-state --destination /new/mock/cron --manifest /private/cron-copy.json
python hermes/mock/migrate.py copy --manifest /private/cron-copy.json --confirm-manifest-sha256 <preflight返回的digest> --writers-stopped
```

Conversation 仅接受 `home`，直接复制到 conversation/。Cron/Information/Notebook/Team 优先选择
`state`，整体保留 home/、receipts/、workspaces/；只有确实没有旧 resource state、仅有原生 Home 时才用
`home`，工具复制到 role/home/ 并新建空 receipts/workspaces。不能把 state 当 Home，或只复制 Home
却丢弃已有回执。destination 最后一级必须正好是该小写 role 名。

- preflight 只独占创建 mode-0600 私有 manifest，不创建目标数据；清单包括路径、权限与文件 hash，
仍可能泄露凭据文件名/元数据，不能发布。copy 所需 digest 是工具打印的 canonical manifest digest，
不是对排版后的 JSON 文件简单求 hash。
- 目标必须全新、不存在、与 source 相互不嵌套，父目录预先存在。清单过期、源变化、目标已存在、
逃逸 symlink、未知特殊文件、角色布局不匹配均 fail closed；不覆盖、不移动、不删除旧数据。
- copy 独占创建目标并核对源/副本 hash、权限、安全链接和内部 hardlink 拓扑。Hermes 容器 Home 下的
`/home/hermes/.hermes/` 绝对链接及系统 Python 链接按原目标保留；停写后残留的 Unix socket 记录在
manifest 并明确省略，不伪造为持久状态。失败可能留下不完整新目录：保留排查，不自动清理、
不在原目标上重试。重新规划时选**新的 state 根**，在其中仍用规范 role 名，重新 preflight/审核 digest。
- 不假定 UID/GID 已自动转换为运行身份；部署机实际校验访问权限。不得让新旧 writer 同时打开同一 Home。
- 旧版尚无 wire mapping 的 lost-ack 不能自动重建，升级前检查 OC receiver receipt。不能重置 receiver
ledger、删除 outbox 或变更序号来“排空队列”；本地文件锁只支持单 owner 本地 FS，不是分布式锁。

## 5. 独立 UI、构建与启动的精确入口

UI 源、package、锁和 Vite 配置都在 [独立前端目录](../../hermes/ui/README.md)，输出该目录内的
dist/。将 HERMES_MOCK_UI_DIST 指向实际绝对 hermes/ui/dist 目录，不从 Cockpit 导入源码或发布 OC 产品 UI。使用满足 package engines 的 Node
（至少 22.12.0）和锁文件，在获准构建机执行：

```bash
cd hermes/ui
npm ci
npm run build
cd ../..
python hermes/mock/operate.py plan
python hermes/mock/operate.py render
python hermes/mock/operate.py migration-plan
python hermes/mock/operate.py build --confirm-runtime
python hermes/mock/operate.py up --env-file /private/mock-v1.env --confirm-runtime
python hermes/mock/operate.py verify --env-file /private/mock-v1.env --confirm-runtime
# 仅在 owner 明确启用 n8n 时，up/verify/stop 三者都追加 --enable-n8n
```

`render` 输出的是未展开占位符，不要另外运行会展开秘密的 Compose config。`build` 会获取两个锁定 source、
物化补丁并构建 base/overlay 镜像，有网络和 Docker 副作用，不是离线检查。`up` 在 Docker 调用前执行
私有 preflight，随后只对独立项目 `up -d --wait`；`verify` **只是 Compose ps JSON**，不是 MCP、
模型、浏览器或逐角色业务验收。默认项目 hermes-mock，自选 `--project` 必须以 hermes-mock 开头，
并在每次 up/verify/stop 保持一致。十三个声明服务包括原八服务与 LangBot/RSSHub 各两服务、可选 n8n；
默认启动十二个，只有显式 `--enable-n8n` 才启动第十三个。所有直接依赖与 Hermes 共享独立 mock 网络，
不再使用 `one-creator_hermes-net`、Core Compose project 或 `OC_STORAGE_ROOT`。

独立 UI 由 facade 在 loopback 8788（可配置）提供，只代理该 Conversation 的 native API/SSE。
外部访问由 owner 设置专属 HTTPS origin，反代保留正确 Host/Origin；严禁借用 OC origin/Cookie。
浏览器输入独立 mock 密码后获得 HttpOnly、SameSite=Strict cookie；写请求要求精确 Origin 和 JSON。
HTTP 仅用于 localhost/loopback 验收，不把公网 HTTP 当部署方案。上游 WebUI 默认另在 loopback 8787，
使用独立 HERMES_WEBUI_PASSWORD；两者均不把 transcript 写入 OC 报告账本。

### 升级：versioned env、镜像与 source volume

先保存上一版私有 env、实际镜像 ID/source commit、manifest、原生数据快照和运行回执，权限保持私有。
为新版本另存经审核的 launch env（例如 mock-v2.env），不要原地覆盖 v1；记录项目、端口、state root、
UI dist、Provider 绑定和 image 引用。env 版本化是 owner 的操作约定，入口不自动创建版本或回滚。

当前 render 使用项目内名为 mock-agent-source 的 named volume。镜像升级不保证旧卷内容自动更新；
私有 env 换版本也不改变该卷。需检查旧 source volume 是否仍遮蔽新补丁。render 没有自定义 volume-name
变量，不要臆造开关。可以在审核后用**新 hermes-mock 前缀项目**取得新项目卷，但须先停旧 writer，
核端口与挂载，保持同一时刻唯一 writer；若改用新 state 副本，按第 4 节重新迁移并处理报告连续性。
绝不能 `down --volumes`、删除旧 Home/卷或让第九个 root/preparer 服务临时修复来冒充升级完成。

新 env 缺配置、重复身份/ID、旧 Home 凭据冲突、缺真实 UI/config、错误布局时 up 拒绝，不自动 seed、
不尝试旧 core env。若失败发生在 Docker up 或容器 bootstrap 阶段，可能已有部分容器/新副本改动；
不要把所有失败都称为零写入。检查并停止这次独立项目，保留其数据/回执，再决定修正或回滚。

## 6. 日程与四类报告的运行纪律

**mock/core 启动均不自动 reconcile Hermes system jobs，不暂停、覆盖或重建同名旧 schedule。**
旧 job 的 paused/enabled、编辑内容和历史均保留。owner 若确需更新 source-controlled schedule，先审查
[现有 reconcile 实现](../../hermes/instances/cron/system_jobs/reconcile.py) 及其 help/差异，再在独立 Cron
Home 中另行操作；不把 reconcile 放进 up、产品 release 或恢复的默认步骤。未知公开 operation 会阻塞
相关 job，不能回退内部模块完成它。

Run 来自实际 native committed execution ledger，手动与定时执行使用同一稳定 ID/transition 合同。
queued/running/terminal 事件通过持久 outbox 投递；tick 次数、health、旧 last_status 和“容器在线”都不是
逐次执行成功。silent/no_agent 的脚本执行也需真实终态，不能凭空补 succeeded。中断 orphan 先留持久证据，
向 OC 规范为 unknown，不是擅自重跑。

发送前保存完整 immutable wire mapping，按 `(kind, target_ref)` 独立 generation/sequence；丢 ack
重试必须保留同一参数/observed_at/idempotency key。仅精确 kind/target/sequence/payload_digest 回执
才能确认交付；授权失败、错误/丢失回执保留 pending。native ledger/outbox 和 OC report ledger 均不可
清空以规避冲突。上游终态 retention 有 1000 行边界，不承诺无限历史 backfill，也不上传旧 transcript。

## 7. 证据与部署机验收清单

2026-11-05 已有**离线**证据（本次文档修改未重跑这些测试）：

- Hermes 最新回归：58 项 unittest PASS（本轮 35.644s），含六项安全修复、直接依赖状态复制和链接拓扑保真；fresh locked tarball 的四个 patch
实际 apply，以及 native dotenv/reload、cron execution ledger 等函数夹具。八个手动/定时 × 模型边界/
no_agent × 成功/失败 Run 的三阶段报告进入真实 OC SQL 接收器，但模型/系统副作用边界替换，不是生产运行。
- 阶段一最终串行入口：[run_stage1_final_verification.py](../../oc_app/tests/run_stage1_final_verification.py)
21/21 exit 0，483.122s；94 项 unittest = 产品隔离 10 + public MCP 4 + OpenViking 23 + Kanboard 2 +
recovery 37 + final recovery 10 + ops separation 8，另有 layout 43 项检查、三个 Resident 检查脚本和
ops 计划/启动/provision/source/cron 等合同。六份生成物在首尾 `--check`，不改写生成物。
- 最终阶段一原始证据位于验证机 /tmp/oc-stage1-final-qw0984_c/results.json 及逐项日志；它不是仓库内
长期归档或部署机验收收据。58 与 94 是不同批次，不能合并冒充一次生产测试。
- [部署制品检查记录](../../deployment/tests/PRODUCT-STAGING-20261105.md) 另有 staging/boundary/
repo-less/installer 等本地证据；不等于 Cython、OCI、云机器和实际发布通过。

部署 owner 须逐项留时间、版本、架构和秘密脱敏回执；以下仍是待验门，不得写成 already deployed 或
all production green：

- [ ] amd64、arm64 分别构建/验证镜像、锁 source/patch、真实 source-volume 内容与 UID 读取权限；
每个拟支持架构都要实际容器验收，不能仅凭跨架构 build 声明。无 root/preparer 第九服务。
- [ ] 独立项目默认十二服务启动（启用 n8n 时十三服务）、五角色实际 Home/config 与
state/receipt/workspace 挂载正确；LangBot/RSSHub 的项目标签、网络和状态根均属于 Hermes；旧源/卷保持，
缺 config/冲突 env 的失败不会隐式初始化空 Home；无 OC private source/db/Home 挂载。
- [ ] 五个普通身份真实 public MCP initialize/discover/open、各自最小业务 scope、Provider principal
绑定与 native.role ceiling 通过；跨 principal 和越权 report 被拒绝，不增加权限“修绿”。
- [ ] 每角色 Provider/Connection 观测和实际适用 Definition/Run 上报、精确接收回执、丢 ack/重启重放
及 unknown 恢复通过；被动 availability 不替代 MCP 就绪或业务结果。
- [ ] 浏览器访问实际专属 HTTPS UI：独立登录、旧 Session 可见、native turn/SSE、审批/停止等适用
控制真实闭环；上游 WebUI 也实测启动和同一 Home。拒绝跨 Origin/非 JSON；不依赖 OC Cookie。
- [ ] 经 owner 允许后测试真实模型/原生脚本边界，核 token usage、metadata-only 报告和日常业务写入
各 owner 的结果；测试执行可能消耗费用/产生工作事实，不包含在本文自动操作中。
- [ ] Cron paused/编辑日程在启动后不变，旧新不双跑，待执行/在途策略明确；实际一次手动和定时
执行有稳定 Run ID 与真实终态，不用 tick/旧 last_status 代替。
- [ ] OC core 独立重启/更新不启停 mock；mock 不可用时 OC 仍服务并诚实显示 stale/unavailable。
这项故障隔离不是“完成后下线 mock”的要求。恢复后原生状态和报告续接正常。
- [ ] 完成第 8 节回滚演练；记录部署机实际结果和未完成项，不把本机离线报告复制为生产绿灯。

## 8. 停止与回滚

只停止指定的独立项目，不删除容器卷或数据：

```bash
python hermes/mock/operate.py stop --env-file /private/mock-v2.env --confirm-runtime
```

如使用自定义项目，追加与 up 一致的 `--project`。保留 v2 env、原生日志、ledger/outbox、receipts、
state 副本和镜像/source-volume 供审计。stop 不撤销已提交的 OC 业务操作，不回滚模型费用/外部消息。

首次切换失败时，确认新 writer 全停，再用原 owner 的原配置/原始未动 Home 恢复旧 Hermes 容器；
不要启动旧 core 全栈、重置共享网络或回滚 OC 数据库。若新副本已经承接真实日常工作，直接切回旧 Home
会遗漏新增 Session/job/回执，可能重做外部操作：先核原生/receiver receipt 与外部结果，安排状态衔接，
不能直接覆盖旧源。既有未知结果先人工收口，不能自动重跑。

独立版本回退应使用已保存的旧 image/source-volume 和匹配 env/UI/状态方案。单纯降镜像但保留新卷
可能仍在运行新源码；单纯回退 state 会倒退报告序号。恢复后核五身份、日程开关、实际 Session 与
报告连续性，确认唯一 writer，再恢复日常流量。现有有效连接、原生记忆和日程不因阶段二归档代码而撤销。
