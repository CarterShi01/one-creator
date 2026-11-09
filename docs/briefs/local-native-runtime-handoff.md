# OC 原生运行时与两种部署形态：交接清单（给部署测试机）

Date: 2026-11-09（第 4 版：已与 `master` 合并。覆盖本地与私有云两种形态；前端已编译并跑过测试，
系统 E2E 框架已去掉 Kanboard，访问地址设置页已实现）
Branch: `master`（由 `feat/local-native-runtime` 合并而来，合并时的取舍见 §3.1）
Design: [终态设计](oc-commercial-end-state-design.md) · ADR 0150 · [部署总览](../../deployment/README.md)

开发机已经完成重构代码，以及开发机上能做的全部验证。这份清单写明**已经验证过什么**、
**必须在真实环境验证什么**、**已知问题和后续工作**，每项都有做法和通过标准。

## 部署测试机最终回执（2026-11-10）

这份清单随后已在真实 Linux x86_64 云机接棒执行。当前正式测试实例是原生 systemd 版本
`0.4.1-private.18-a5a076c1e13f`，地址为 `carter-oc.enjoyapier.cloud`，独立 Workbench 地址为
`carter-studio.enjoyapier.cloud`。内置 Caddy、真实域名证书、5 个原生进程、更新、备份、恢复、
重启和 Windows VPS 外部访问均已通过；旧 Docker、Hermes 和 Notebook 运行面已清理。

测试中修复并落到 `master` 的关键问题包括：私有云 placement 向 Official Home 的合同映射、
Prefect 新旧数据目录权限、升级新增目录准备、Workbench 匿名 OIDC 从裸 401 改为进入
一个 OC Account 登录、本地更新包在切换前原子纳管到 `/opt`，嵌入式 Prefect SQLite
写事务的串行化，以及 Windows 本地存储/锁/激活/严格 NTFS durable journal 和受保护 Owner CLI。
最终版本 5/5 healthy、0 重启，新启动边界后 ERROR/Traceback 0，并持续完成自动化流。证据见
[Linux center acceptance](../evidence/contextoctopus-local-first-linux-center-acceptance-2026-11-08.md)。

最终备份是
`/var/lib/contextoctopus/instance/backups/acceptance-private18.zip`（SHA-256
`b0a2003db90abed5d48c8450d550419c4179c483db4053616cbc8f75e8d5c1f4`）。系统只保留 private18
和 private17 rollback；本地候选、Windows 传输包和旧运行时均已删除。

同一 private18 受保护运行时已在 Windows x64 真机以全新目录通过 4/4 服务启动、自动化流、零
Traceback 和停止验收；随后 mock 官网认领/激活证据驱动实际 Owner 写入，得到 `ownerReady=true`、
`authentication_authority=workos`、`local_password_created=false`。该结果不替代 Founder 本人的真实
WorkOS 登录，也不授权发布未签名包。Windows Defender 当前关闭，macOS 真机仍缺，二者继续是发布门。

**安全覆盖规则：下面 T11/T12 中所有公网发布命令现在只代表未来流程，不授权执行。**
依据 ADR 0152，安装包尚未完成安全扫描、加固、源码保护/包加密、平台签名和来源核验，官网必须
显示不可用；`/install.sh`、`/server/catalog.json`、`/releases/**`、`/v2/**` 和包直链必须保持
404。当前端到端测试只使用本地固定文件、fixture 或 mock origin。只有 owner 明确批准一个完成
全部安全门的不可变候选后，才能单独开放它。

尚未自动完成的唯一正式实例步骤是首次 Owner 认领：它必须由 owner 本人在官方登录页提供凭证，
不能用 mock 身份替代。Windows/macOS 的正式安装与连接验收也必须等待受保护且签名的包。

---

## 0. 结论

OC 现在只有一个交付物：内置 CPython 的原生运行时。它有两种部署形态，装的是同一个东西：

| | 本地 | 私有云 |
|---|---|---|
| 装在哪里 | 用户自己的电脑（桌面应用） | 用户自己的 Linux 服务器（一条安装命令，systemd） |
| 谁能访问 | 只有这台电脑上的应用和 Agent | 用户授权的任何设备和 Agent（HTTPS） |
| 访问地址 | `127.0.0.1` | 服务器公网 IP，或用户自己的域名，可随时切换 |

Docker、WSL、Nginx、PostgreSQL、Kanboard 已全部移除；Docker Compose 发布链（约 2.5 万行）已删除。
官方只负责账户、会员和安装包更新，不保存也不转发用户数据和流量。

开发机（Linux aarch64，无 root、无 Docker、无公网 IP；Node 22 是为这次验证临时装进用户目录的）上，
两种形态都已**从构建出的安装包目录**跑通到全部服务就绪；前端各部分（Workspace、桌面客户端界面与
Electron 宿主、Web、官网、官方身份服务）已通过类型检查、lint、单元测试和生产构建（V14）。
**交接前在开发机上没有**验证的是：Windows、systemd 真实安装、真实 HTTPS 证书、Electron 打包、
浏览器界面测试（Playwright）、完整系统 E2E 的实际运行、官方 Home 认领、真实 Agent 接入、发布到
官方主机。其中 Linux/systemd/HTTPS/Playwright 与 Windows 受保护运行时现已由本节顶部的测试机回执
覆盖；真实 Owner、签名安装器、macOS 和正式公开发布仍未完成。

---

## 1. 开发机上已经完成的验证

| # | 内容 | 结果 |
|---|---|---|
| V1 | Omnigent 0.14.0 与 Prefect 3.8.3 脱离容器、用 SQLite 原生运行 | ✅ |
| V2 | Work 契约在 Object DB 存储上全部通过（`check_work` + 专项测试） | ✅ |
| V3 | 原生运行时与私有云形态单测：状态、端口、公网地址校验、服务环境、入口配置（IP/域名）、地址切换、**运行中由产品发起的地址切换（请求、校验、supervisor 中断后在同一进程内换地址重启）、证书状态读取**、登录限速、supervisor、Web 边界、备份恢复、升级前备份、服务器安装/更新/回滚（模拟系统调用） | ✅ 25 项 |
| V4 | 签名发布单测：确定性打包、签名与验签、接收端幂等与拒绝篡改、`install.sh` 生成与 `bash -n`、更新器先验签再下载 | ✅ 6 项 |
| V5 | 本地形态：从安装包目录启动，4 个进程就绪；内置边界行为逐项对照原 Nginx 配置 | ✅ |
| V6 | **私有云形态**：从安装包目录启动，5 个进程就绪（HTTPS 入口用占位进程代替 Caddy）；以公网 Host 访问时登录签发地址、MCP 资源地址、Workbench 单点登录跳转、CSP 全部使用公网地址；伪造 Host 被拒绝；同一来源第 31 次令牌请求返回 429 | ✅ |
| V7 | 访问地址切换：运行中拒绝；停止后 IP → 域名 → 本地，实例标记同步变化 | ✅ |
| V8 | MCP OAuth：`/mcp` 401 → 资源文档 → 授权服务器文档 → 动态注册 → 未登录跳到账户登录 | ✅ |
| V9 | 崩溃自动恢复；停止后无残留进程；supervisor 被强杀后子进程退出（Linux） | ✅ |
| V10 | 备份 → 修改 → 恢复；篡改的备份被拒绝且不改动现有数据 | ✅ |
| V11 | 依赖锁在 Windows x64、Linux x64/arm64、macOS arm64 上全部能用二进制包解析（dry-run） | ✅ |
| V12 | 安装包构建器完整跑通（含字节码预编译、产品源码门禁）；CPython 与 Caddy 用占位物代替 | ✅ 部分，见 T1 |
| V13 | 回归：见 §5 | ✅ |
| V14 | **前端编译与测试**（Node 22.11，依赖取自 `frontend/workspace` 的 `npm ci`，另补装本机架构的 rolldown/oxlint 原生绑定）：Workspace、桌面客户端、Web 的 `tsc -b` 全部 0 错误；oxlint 0 错误；架构边界、CSS token、视觉契约检查通过；Workspace 单测 42 项、Electron 宿主单测 43 项、Web 脚本测试 16 项、迁移控制面检查通过；桌面客户端与 Web 的 `vite build`、手册构建、桌面产物检查（`check-bundle`）通过；官方身份服务 `tsc -b` 与 36 项测试通过；官网 `check:account` 与整套 `verify`（构建 + 37 项测试中 36 通过 1 跳过 + 下载路由 + 统一入口 + 视觉契约）通过 | ✅ 详见 T7 |
| V15 | **系统 E2E 框架去掉 Kanboard**：`e2e/system/stack.mjs` 不再模拟 Kanboard JSON-RPC；预置任务 9001 由 `seed.py` 写入 OC 的 Work 数据集；测试改为读 OC 自己的 `/v1/work` 接口；自动任务的准入信号由只读监视 Work 数据集的 `work_watch.py` 给出。已验证：脚本语法、E2E 架构检查（`check-system-e2e.mjs`）、种子任务写入后编号从 9002 继续、监视器在自动任务提交后恰好报告一次。**整套系统 E2E 没有实际运行**（见 T13） | ✅ 部分 |
| V16 | **访问地址设置页**：`GET/POST /v1/system/address`（读取对所有登录用户开放，修改需要 `account.manage`）；Workspace「系统 → 接入与权限 → 访问地址」面板；后端 5 项测试；前端通过类型检查、lint 和构建；**真实进程集成测试**（私有云形态、5 个进程、占位入口）：运行中提交换地址请求后，supervisor 在同一进程内（进程号不变）停止服务、切换地址并重新就绪；登录签发地址随之变为新地址，旧 Host 被拒绝（421），入口配置已重写，结果记录可在接口中读到，停止后无残留进程 | ✅ 部分，见 T14 |
| V17 | **自动化读取 Team 的工作负载令牌**（合并 master 时补进原生运行时）：每个实例生成 `OC_AUTOMATION_TEAM_TOKEN`，只交给 OC App 和自动化 worker；旧实例缺少这个密钥时自动补齐，已有密钥不变。真实进程验证（本地形态 4 个进程）：worker 用它读到 39 个 Team 角色；无令牌或错误令牌返回 401；用它访问项目、任务、成员一律被拒，访问地址接口返回 403。**在这之前原生运行时没有配置它，worker 无法读取 Team，自动任务不可能被调度** | ✅ |

实测资源（本地形态，无 Caddy）：常驻内存约 710 MB。冷启动在 2 核 aarch64 上约 3.5 分钟，
不代表真实机器（见 T4）。

---

## 2. 必须在测试机上完成的验证

> 顺序建议：T1 → T2/T3（私有云，最关键的未知点）→ T14 → T5–T9（Windows 与桌面）→ T13 → T10–T12。

### T1 构建真实安装包（Linux x86_64）

```bash
git checkout feat/local-native-runtime
python ops/source_manager.py prepare --id contexture && uv sync
npm ci --prefix frontend/workspace && npm ci --prefix frontend/web && npm --prefix frontend/web run build
python deployment/native/build_bundle.py --output /tmp/oc-runtime --platform linux-x86_64 \
  --release-id 0.4.1-$(git rev-parse --short=12 HEAD) --web-dist frontend/web/dist
```

- 开发机的代理拦截了 GitHub release 下载，所以**真实的 CPython 归档（python-build-standalone）和 Caddy
  二进制从未下载和校验过**。固定版本与摘要在 `deployment/native/locks/python.json`、`edge.json`。
- 通过标准：`/tmp/oc-runtime/runtime.json` 中 `edge` 为 `caddy 2.11.9`、`web` 为 true；
  `/tmp/oc-runtime/python/bin/python3 -c "import ssl, sqlite3"` 成功；把目录移动到另一路径后仍能运行。
- 自 ADR 0153 起这条命令默认产出**不含 Python 源码**的受保护安装包（`runtime.json` 的 `protection`
  非空，`product/` 下没有 `.py`）；首次构建多约 5 分钟，之后走编译缓存。验证项见
  [受保护发行交接清单](protected-release-handoff.md)。

### T2 私有云：IP 证书原型（最大的未验证点）

在一台有公网 IPv4、放行 80/443/8443 的 Linux 服务器上；如果 8443 已被
同机服务占用，也可以把一个独立 Workbench 域名解析到同一地址，让两者都走 443：

```bash
sudo OC_NATIVE_RUNTIME=/tmp/oc-runtime PYTHONPATH=/tmp/oc-runtime/product:/tmp/oc-runtime/envs/core \
  /tmp/oc-runtime/python/bin/python3 -s -m deployment.native.server install --runtime /tmp/oc-runtime
```

（正式路径是 `install.sh`，见 T11；这里直接调用服务器命令，先验证运行时。）

- 关键问题：**内置 Caddy 能否为裸 IP 申请到 Let's Encrypt 证书**。生成的配置在
  `/var/lib/contextoctopus/instance/config/Caddyfile`，对 IP 使用 `tls { issuer acme { profile shortlived } }`。
  Let's Encrypt 已正式支持 IP 证书，但 Caddy 侧我只找到测试环境的成功案例和一个状态不明的问题报告。
- 通过标准：浏览器打开 `https://<IP>` 无证书警告；`https://<IP>:8443` 的 Workbench 同样可信；
- 独立 Workbench 域名模式的通过标准：主域名与 Workbench 域名均在 443 上获得可信证书，
  Omnigent OIDC callback 使用 Workbench 域名；
  证书到期前自动续期（有效期约 6 天，观察至少一次续期）。
- **如果不通过**：先看 `/var/lib/contextoctopus/instance/state/logs/edge.log`。可调整的只有
  `deployment/native/services.py` 的 `render_edge_config`（例如显式指定 ACME 目录或换用 ZeroSSL）。
  若 Caddy 确实不支持，退路是把自有域名改为必填，或换用其他 ACME 客户端。请把结论反馈回来。

### T3 私有云：完整安装与生命周期

| 步骤 | 通过标准 |
|---|---|
| 安装时不带 `--host` | 自动检测到公网 IP 并询问；直接回车使用 IP |
| 安装时带 `--host oc.example.com`（域名已解析） | 使用域名，证书为域名证书 |
| systemd | `systemctl status contextoctopus` 为 active；服务以 `contextoctopus` 用户运行，**没有任何进程是 root**；重启服务器后自动启动 |
| 端口 | 对外只有 80/443/8443；或独立 Workbench 域名模式下只有 80/443。`ss -ltnp` 中 8787、6767 和 Prefect 端口只在 127.0.0.1 |
| 认领 | 安装结束打印认领链接；浏览器确认后自动继续并打印登录地址（会写入正式官方 Home，见 T10） |
| `contextoctopus address <域名>` / `<IP>` | 切换后能用新地址登录；旧地址接入的 Agent 需重新连接（预期行为） |
| `contextoctopus backup` / `restore` | 恢复后数据与备份时一致 |
| 本地备份恢复到服务器 | 在桌面版导出备份，服务器上 `restore` 后执行 `contextoctopus address <IP>`，登录后数据完整 |
| `contextoctopus update --runtime <新目录>` | 切换成功；用一个故意损坏的运行时验证会自动回到旧版本 |
| `contextoctopus uninstall --confirm` | 服务与程序移除，数据目录保留；加 `--delete-data` 才删除 |
| 登录限速 | 同一来源连续请求 `/oauth/token` 超过 30 次后返回 429，其他来源不受影响（确认 Caddy 传来的客户端地址正确） |
| 大陆云厂商 | 在至少一家大陆云（阿里云或腾讯云）上验证：直接用 IP 访问 443 是否被拦截；域名方式需要备案 |

### T4 冷启动时间

真实机器上首次启动与之后每次启动到就绪的时间。若超过 60 秒，优化方向：OC App 与 Prefect 已并行，
可再让 Workbench 与 worker 按需启动。

### T5 构建 Windows 安装包

```powershell
python ops\source_manager.py prepare --id contexture
python -m pip install uv==0.13.7
npm ci --prefix frontend/client/host; npm ci --prefix frontend/client
npm ci --prefix frontend/workspace; npm ci --prefix frontend/web
npm --prefix frontend/client run build; npm --prefix frontend/web run build
npm --prefix frontend/client/host run dist
npm --prefix frontend/client/host run dist:check
```

通过标准：生成 `OC-*-win-x64.exe`；`dist:check` 的两次探针返回 `unconfigured`；记录安装包体积。

### T6 Windows 上的本地形态

- 「开始使用」→ 4 个进程就绪 → 关闭窗口选后台运行 → 托盘仍在。
- 任务管理器结束 supervisor 进程后，4 个子进程全部消失（Job Object，`deployment/native/winjob.py`）。
- 「停止 OC」30 秒内全部退出；重启 Windows 后打开应用自动恢复，数据完整。
- Omnigent 与 Prefect 在 Windows 上原生运行是否正常（开发机只验证过 Linux）。
- 公司电脑上常见的杀毒软件是否拦截。

### T7 前端：浏览器与 Electron 层面的测试

开发机上已经完成的部分见 V14：所有前端代码都编译过，不依赖浏览器的测试都跑过。实际运行中查出并修正了
两处问题：官网的 `tests/entry.test.mjs` 仍在断言已删除的 Docker 安装文案；`oc_app/tests/check_single_facade_host.py`
里写死的人类接口数量。

开发机**做不了**的是需要浏览器或 Electron 的部分（没有磁盘空间装 Chromium，也没有显示环境）：

```bash
npm ci --prefix frontend/workspace && npm ci --prefix frontend/web && npm ci --prefix frontend/client
npm --prefix frontend/web run verify                 # 含 Playwright ui-contract、a11y、Storybook 构建
npm --prefix frontend/client run test:ui-contract    # 桌面界面契约
npm --prefix frontend/client/host run test:ui        # Electron 界面测试
npm --prefix official/site run test:browser
```

需要特别看的界面（都是这次新写或改写、只经过编译而没有在浏览器里看过的）：

- 桌面连接页（一键开始、Owner 确认、登录、Agent 接入向导、本地边界说明）。
- Workspace「系统 → 接入与权限 → 访问地址」面板。它**没有浏览器级测试**；ui-contract 的夹具
  （`frontend/web/ui-contract/fixtures.ts`）只提供了「非安装包运行」的应答，所以现有用例里这个页签不出现。
  建议测试机补一条 ui-contract 用例覆盖私有云与本地两种应答。

备注：开发机的 Node 是 22.11.0，Vite 8 要求 20.19+ 或 22.12+，构建时有版本警告但成功；测试机请用满足要求的版本。
`frontend/web/scripts/check-release.mjs`（只属于 `verify:release`）有 3 项失败，涉及的文件本分支没有改动，
在 `master` 上同样失败，见 §5。

### T8 首次体验（本地）

全新 Windows：下载 → 安装 → 开始使用 → 在浏览器中确认 → 我已确认 → 登录 → 进入工作区。
通过标准：全程不出现命令行、端口、容器、密钥；重复点击安全；中途关闭应用后能继续。

### T9 真实 Agent 接入

| Agent | 界面给出的指令 | 需要确认 |
|---|---|---|
| Claude Code | `claude mcp add --transport http oc <地址>/mcp`，然后 `/mcp` 授权 | 授权后能列出 OC 工具；界面出现「已有 Agent 连接」 |
| Codex | `codex mcp add oc --url <地址>/mcp` 与 `codex mcp login oc` | **这两条命令的写法我无法验证**，请按当前 Codex 版本核对并修正 `agentInstructions` |
| 云端运行的个人 Agent | 私有云形态的 `https://<地址>/mcp` | 能否完成 OAuth 并调用工具（这是私有云形态存在的主要理由） |

### T10 官方 Home 认领（会写入正式环境）

开发机刻意没有执行配对。测试机在本地与私有云各做一次，确认认领、登录、Workbench 单点登录全部成功。
另外确认：私有云实例切换访问地址后，官方 Home 账户页里指向该实例的链接是否仍然正确（见 K4）。

### T11 发布链路（在受控发布机上）

```bash
CONTEXTOCTOPUS_BUILD_OFFICIAL_RELEASE=YES deployment/official/build-official-release.sh <版本>
deployment/official/publish-package.sh          # 需要 RELEASE_PUBLISH_* 环境
deployment/official/publish-personal-offer.sh <receipt> <publication.tar>
```

- 三个脚本和发布主机接收端都重写过，**没有在真实主机上运行过**。先在测试主机演练。
- 发布主机需要重新安装接收端（`install-fallback-edge.sh`），Nginx 片段已去掉镜像仓库 `/v2/`。
- 通过标准：`https://oc.enjoyapier.cloud/releases/native/<版本>/` 四个文件可匿名下载且带 immutable 缓存头；
  官网构建后 `curl -fsSL https://oc.enjoyapier.cloud/install.sh | sudo bash` 在干净服务器上完成安装；
  `sudo contextoctopus update` 能升级到下一个版本。

### T12 普通用户实测

3–5 位会用 Agent、不会编程的人，干净 Windows 电脑，不提供帮助，录屏。
通过标准：5 分钟内完成「下载 → 安装 → 开始使用 → 确认身份 → 登录 → 连上 Agent → 看到第一个任务」。
另找 1–2 位有云服务器的用户做私有云安装，通过标准：10 分钟内从一条命令到浏览器登录成功。

### T13 完整系统 E2E

```bash
bash e2e/run.sh        # 或 npm --prefix frontend/web run test:system
```

框架已经去掉 Kanboard（V15），但整套流程需要 Playwright、Prefect 和一次完整的 Web 构建，开发机没有跑。
通过标准：J03（任务生命周期）中任务创建、推进、跨会话恢复、依赖、归档的 authority 断言全部通过；
J04（自动任务）在自动任务提交后约 20 秒启动 Automation Worker 并完成一次调度；
知识沉淀审核用例能读到预置任务 9001。如果自动任务一直不被调度，先看进程 `Work Admission Watch` 的输出。
另外请核对一点：隔离栈启动 Automation Worker 时没有设置 `OC_AUTOMATION_TEAM_URL` / `OC_AUTOMATION_TEAM_TOKEN`（`master` 上也是如此），而 worker 读取 Team 需要它们（见 V17）。如果 J04 因为读不到 Team 而失败，在 `e2e/system/stack.mjs` 里给 OC App 的 `OC_APP_TOKENS_JSON` 加一个 `automation://prefect` 的内部令牌并传给 worker。

### T14 访问地址设置页（真实服务器）

在 T3 装好的私有云实例上，用管理员账号打开「系统 → 接入与权限 → 访问地址」：

| 步骤 | 通过标准 |
|---|---|
| 查看 | 显示当前地址、Workbench 地址、证书到期时间和签发机构（来自 Caddy 的证书目录） |
| 填一个没有解析的域名 | 被拒绝，提示先做域名解析 |
| 填一个解析到别处的域名 | 提示域名指向的地址与当前不符，可以选择「仍然更换」 |
| 换成已解析到本机的域名 | 页面提示正在切换；一到两分钟后新地址可以登录，证书为域名证书；`systemctl status contextoctopus` 的主进程号**没有变化**，服务没有被 systemd 重启 |
| 普通成员账号 | 能看到地址，看不到更换表单；直接调用接口返回 403 |
| 换错地址后的恢复 | 在服务器上 `sudo contextoctopus address <原地址>` 能换回 |
| 本地版 | 页签显示「这是本地版」和服务器安装指引，没有更换表单 |

---

## 3. 已知问题与后续工作

| # | 问题 | 影响 | 建议 |
|---|---|---|---|
| K1 | ~~端到端测试框架仍在模拟 Kanboard~~ **已解决**（V15）：框架改为使用 OC 自己的 Work 数据 | 整套系统 E2E 尚未实际运行 | 见 T13 |
| K2 | Omnigent wheel 不含 Workbench 前端 | Workbench 页面只有 API | 从上游构建或提取 `web/dist`，通过 `OC_OMNIGENT_WEB_DIST` 传入构建 |
| K3 | 官方 Home 的生产更新自动化没有随原生发布重建：`publish-personal-offer.sh` 只做公开验证并打印要设置的四个变量。合并前的 `master`（`188eb2f6`）为**容器发布**实现过完整的一套：单独构建并发布官方 identity 镜像（`build-official-release.sh` 的 `build_official_identity`）、带备份和自动回滚的 Home 切换（`publish-personal-offer.sh` 的第三个参数），但它依赖 7 个 OCI 镜像的匿名拉取校验（`public_oci.py`）、官方镜像仓库和 `/releases/personal/` 路径，这些已随容器发布链删除，合并时没有保留 | 发布新版本时需要运维手动更新官方 Home；官方 identity 镜像的构建与发布目前没有脚本 | 以 `188eb2f6` 的两个脚本为参考，把「identity 镜像发布 + 带回滚的 Home 切换」改写到原生发布（`/releases/native/<版本>/`、`install.sh`）上；官方 Home 自己仍可以用容器运行，这与用户产品无关 |
| K4 | 私有云实例切换访问地址后（无论用命令还是设置页），官方 Home 中登记的实例地址不会自动更新 | 账户页的「打开 Workspace」可能指向旧地址 | 给官方 Home 增加实例地址更新接口，或在切换后重新登记 |
| K5 | ~~网页里没有访问地址设置页~~ **已解决**（V16）：可在产品里查看地址与证书、更换 IP 或域名 | 真实证书与真实重启未验证；面板没有浏览器级测试 | 见 T14、T7 |
| K6 | 只支持公网 IPv4 和域名，不支持 IPv6 地址和内网地址 | 纯内网服务器无法使用私有云形态 | 按需求再评估（内网需要自签或内部 CA） |
| K7 | 已解决：默认保持同域名 8443；8443 被占用或受网络限制时，可给 `create` / server `install` 传独立 Workbench 域名，由同一个 Caddy 在 443 上按 SNI 服务两个域名 | 普通用户仍只需一个地址；高级部署需要第二条 DNS 记录 | 保留两种模式的运行时与真实证书回归 |
| K7b | 已解决：server install 自动把 Caddy 绑定到云机的具体 IPv4 网卡，而不是 `0.0.0.0` | 同机 Tailscale Serve 等接口专属 443 不再阻断 OC；公网 NAT 仍落到该网卡 | 保留与 Tailscale Serve 并存的真实主机回归 |
| K8 | 运维用的 Compose 栈（`ops/`，创始人自己的多机环境）仍然用 Docker 运行 oc-app、Prefect、Omnigent | 不属于用户产品；其中的 Kanboard 服务已移除 | 该环境是否也改为原生运行时，另行决定 |
| K9 | Windows 上「连接已有 OC」后的旧式 `connect-agent` 和 `oc` 客户端仍依赖 WSL | 只影响旧接入方式；新界面不使用 | 确认无人使用后删除 WSL 桥 |
| K10 | 「已有 Agent 连接」只能说明有过授权，无法区分是哪个 Agent | 提示较粗 | 让 `/v1/account/hands` 带上 OAuth 客户端名 |
| K11 | macOS 未适配；`package-validated-mac.cjs` 仍引用旧产物 | macOS 不可用 | macOS 工作开始时处理 |
| K12 | 签名：Windows/macOS 安装包未签名 | 测试期需要手动放行 | 资质到位后接入构建并补测 macOS 自动更新 |
| K13 | 设计文档 `instance-deployment.md`、`linux-center-acquisition.md` 只加了失效说明，正文未按新合同重写 | 文档与实现不一致的部分已标注 | 验收通过后重写 |
| K14 | 历史 runbook、evidence 仍描述容器流程 | 仅历史记录 | 保留 |

---

## 3.1 与 master 合并时的取舍（2026-11-09）

本分支从 `0775f4cf` 分出后，`master` 又有 10 个提交（到 `188eb2f6`），其中 7 个继续在改容器发布链
（去掉 Panel 后的 Personal 发布、旧 Panel 实例的升级与回滚、更新时迁移密钥等）。合并原则：
**用户产品以本分支为准，其余以 master 为准。**

| master 侧的改动 | 合并结果 |
|---|---|
| 容器发布链的 22 个文件（`update.py`、`rollback.py`、`release.py`、`public_oci.py`、`server/compose.yaml`、`personal_*.py` 及其测试等） | 保持删除。原生运行时没有这些概念；从旧容器实例升级的路径因此不存在（前提：没有带真实数据的旧实例） |
| 官方发布脚本与说明（`build-official-release.sh`、`publish-personal-offer.sh`、两个 README） | 保留本分支的原生发布版本；master 的 identity 镜像发布与 Home 切换没有保留，见 K3 |
| OC App：`authentication.py`、`graph_team.py`、`services.py`、`principal.py` 及相关测试 | 全部并入 |
| Omnigent 容器入口等待 OIDC（`oc_server_entrypoint.py`、`server.Dockerfile`） | 并入。它只用于运维 Compose 栈（K8）；原生运行时用启动顺序解决同一问题 |
| 官方 identity 的 `Dockerfile`、官网 `install-unified-entry.sh`、`official-home.compose.yaml` | 并入（Compose 文件里的说明已按原生发布改写） |
| 自动化读取 Team 的工作负载令牌（`AutomationTeamTokenVerifier`，master 接在容器编排里） | OC App 侧并入；容器编排已删除，所以**改接到原生运行时**（`deployment/native/state.py`、`services.py`），见 V17 |
| `check_single_facade_host.py` 的 `OC_TEST_REQUEST_TIMEOUT`、文档与界面契约测试的改动 | 并入 |

被取代的容器发布链代码都在 Git 历史里（`e5d0b6a6` 及之前），需要参考时可以直接查看。

**线上现状与 `master` 不一致，这是有意的过渡状态：**

- `master` 的最后一个容器版提交（`e5d0b6a6`）记录了容器版 rc14 已经部署：生产官方 Home 运行独立的 identity 镜像并提供
  rc14 的安装入口；Founder 自己的个人中心也是容器版 rc14（8 个容器）。
- 合并之后 `master` 不再包含管理容器实例的代码。要对现有容器实例执行更新、回滚、备份，使用 `e5d0b6a6` 的检出。
- 容器实例的数据（Kanboard 任务、两个 PostgreSQL）没有迁移到原生运行时的工具；这是按「没有带真实数据的旧实例」
  的前提决定的。如果个人中心里已经有需要保留的数据，请在重装为原生版之前告知，需要另写一次性迁移。
- **在原生发布发布到官方主机并验证（T11）之前，不要用 `master` 重新构建、部署官网**：新官网的 Linux 安装入口指向原生发布，
  发布不存在时会显示不可用。官方 Home 的安装入口同理，见 K3。

---

## 4. 开发机上的运行方法

```bash
# 依赖
python ops/source_manager.py prepare --id contexture && uv sync
mkdir -p /tmp/omnigent-release && tar -xzf distribution/.gen/releases/omnigent-runtime.tar.gz -C /tmp/omnigent-release
uv venv /tmp/omni --python 3.12
uv pip install --python /tmp/omni/bin/python /tmp/omnigent-release/payload/omnigent-0.14.0-py3-none-any.whl
export PYTHONPATH=vendor/contexture:. OC_NATIVE_OMNIGENT_PYTHON=/tmp/omni/bin/python

# 本地形态
python -m deployment.native create --root /tmp/oc/instance
python -m deployment.native start  --root /tmp/oc/instance

# 私有云形态（无真实证书时，用一个占位入口进程）
printf '#!/bin/sh\nexec sleep 100000\n' > /tmp/fake-caddy && chmod +x /tmp/fake-caddy
export OC_NATIVE_EDGE_BINARY=/tmp/fake-caddy
python -m deployment.native create --root /tmp/oc2/instance --public-host <公网 IP 或域名>
python -m deployment.native start  --root /tmp/oc2/instance
curl -H "Host: <公网 IP 或域名>" http://127.0.0.1:8787/v1/oidc/.well-known/openid-configuration
```

实例目录的父目录必须只有本人可写（`chmod 700`）。`create` 会只读访问官方 Home 获取身份公钥；
离线时用 `--official-home https://… --handoff-public-key-file key.pem`。

---

## 5. 回归结果

```bash
export PYTHONPATH=vendor/contexture:.
python -m unittest deployment.tests.test_native_runtime deployment.tests.test_native_release \
  oc_app.tests.test_work_objectdb_store oc_app.tests.test_instance_address \
  tools.verification.test_product_artifact_gate \
  oc_app.tests.test_runtime_instruction_reviews oc_app.tests.test_product_provider_separation \
  oc_app.tests.test_work_graph_versions_native
for f in desktop/runtime_tests/test_*.py; do python -m unittest "$(echo ${f%.py} | tr / .)"; done
python tools/verification/check_oc_app_module_contracts.py
bash storage/storage-ops/run-selftests.sh
python deployment/tests/check_product_staging.py --contexture-source "$PWD/vendor/contexture"
python ops/tests/selftest_startup_catalog.py && python ops/tests/selftest_deploy_plan.py
python ops/generate_runtime.py --check
python tools/verification/check_domain_layout.py && python tools/verification/check_repository_hygiene.py
python tools/verification/check_final_architecture_readiness.py
python tools/architecture/generate_mcp_role_map.py --check
python tools/architecture/generate_graph_seed.py --check
```

第 2 版提交前完整运行过一次，全部通过。与 `master` 合并之后（2026-11-09，开发机）在合并结果上重跑了 39 项（原生运行时、签名发布、访问地址接口、Work 存储、产品源码门禁、指令审查、产品/供应商分离、图版本、桌面 facade 10 个文件、HTTP API、HTTP 会话、两项单一接口检查、公开接口面、Work 契约、模块契约、产品暂存、领域布局、仓库卫生、最终架构就绪、角色图与图种子、存储自检、运维三项，以及 master 带来的 `test_omnigent_server_entrypoint`、`check_mcp_oauth_http`、`check_runtime`、`check_runtime_http`），**全部通过**。汇总：

| 范围 | 结果 |
|---|---|
| 原生运行时与私有云形态（25 项单测）、签名发布（6 项单测）、访问地址接口（5 项单测） | 通过 |
| Work 存储、产品源码门禁（34 项）、Agent 指令审查（11 项）、产品/供应商分离、图版本、托管图 | 通过 |
| 桌面 facade：10 个测试文件 | 通过（PowerShell 编码 2 项在 Linux 上跳过） |
| OC App 模块契约 | 36 项全部通过 |
| 存储自检（`run-selftests.sh`，含布局、关系型、事务、预检） | 全部通过 |
| 产品暂存检查（裁剪后的产品可独立导入并启动应用图） | 通过 |
| 运维：启动目录、部署计划、生成运行时一致性 | 通过 |
| 架构：领域布局、仓库卫生、最终架构就绪、角色图与图种子一致性、架构披露 | 通过 |
| HTTP 会话、单一人类接口、Agent 接入自检、Owner 数据集初始化 | 通过 |

**前端**（V14）实际执行的命令（`$N` 为 `frontend/workspace/node_modules`，其余目录用符号链接借用它）：

```bash
# frontend/workspace
tsc -b && oxlint src scripts && node scripts/check-architecture.mjs && npm test          # 42 项
# frontend/client
tsc -b && oxlint src scripts vite.config.ts && node ../workspace/scripts/check-architecture.mjs --desktop
vite build && node scripts/check-bundle.mjs
# frontend/client/host
node --check lib/*.cjs main.cjs preload.cjs scripts/*.cjs && node --test tests/*.test.cjs  # 43 项
# frontend/web
tsc -b && node scripts/lint-source.mjs && node scripts/check-architecture.mjs && node scripts/check-css-tokens.mjs
node --test scripts/*.test.mjs && node scripts/validate-migration.mjs                      # 16 项
vite build && node scripts/build-handbook.mjs && node scripts/check-system-e2e.mjs
# official/identity
tsc -b && node --test tests/*.test.mjs                                                     # 36 项
# official/site
tsc -p account/tsconfig.json && node scripts/verify.mjs                                    # 37 项：36 通过，1 跳过
```

全部通过。没有执行的只有需要浏览器、Electron 或 Docker 的部分：Playwright（ui-contract、a11y、system）、
Storybook 构建、`host` 的 `test:ui`、官网的 `test:browser`，以及官网自身入口的 `test:edge`
（它用一个 Nginx 容器镜像测试官方网站的边缘配置，属于官方站点的运维检查，与用户产品无关）。

关于 `python -m oc_app.tests.check_single_facade_host`：合并前它在开发机上超时过，原因是另一个会话遗留的进程长期占用一个核，首个带登录的请求耗时 13–15 秒，超过测试里 5 秒的上限（改动前后实测分别为 13.4 秒和 14.6 秒，与本次改动无关）。该进程停掉后，这项检查按默认上限通过。机器较慢时可以用 master 带来的 `OC_TEST_STARTUP_TIMEOUT`、`OC_TEST_REQUEST_TIMEOUT` 放宽。

新增 Work 数据集带来一个新的数据库迁移（`work.tasks.v1`），存储自检中写死的迁移数量、表数量和账本末尾顺序
已同步更新（`selftest_relational.py`、`selftest_transactions.py`、`selftest_oc_owned_preflight.py`）。

在本次改动之前就失败、与本次无关的检查（已在 `master` 上确认）：

- `ops/tests/selftest_recovery.py`：`untrusted-owner-recipe`（环境声明里的 OpenViking 恢复配方不在信任表中）。
- `tools/architecture/check_oc_app_architecture.py`：`graph_admin.py` 使用 argparse。
- `tools/architecture/check_vertical_ownership.py` 与 `tools/verification/product_artifact_gate.py --source`
  的源码边界扫描：工作区里的 `.claude/worktrees/` 副本导致重复和误报，在干净检出中应消失。
- `docs/adr/scripts/validate-adr.py`：27 处既有问题（本次新增的 ADR 0150 通过）。
- `frontend/web/scripts/check-release.mjs`（仅 `verify:release` 使用）：3 项失败（`agent.execution` 的 provider 边界、`project.workspace-select` 的处置状态、`oc-cockpit-next-app.conf` 中 HSTS 头的数量为 9 而检查期望 7）。涉及的 `surfaces.yaml`、`migration/` 和该 Nginx 配置在本分支没有任何改动，与 `master` 完全相同。

`tools/architecture/check_oc_app_contracts.py` 报告能力台账缺少三个 `team/ops/govern/*` 工具；
这些工具不在本次改动范围内，但我没能在 `master` 上复现确认（旧代码依赖已卸载的包），请测试机核对。

Agent 指令文本中的「Kanboard」已改为「OC Work」，8 个指令体的审查指纹
（`oc_app/bootstrap/runtime_instruction_reviews.py` 的 `_PINS` 与测试夹具）已同步更新。
这属于对 Agent 可见内容的修改，请负责指令审查的人过目这 8 处改动
（`work`、`work/planning`、`work/planning/plan-work`、`work/root-task-execution`、
`team/automation-operator`、`team/copilot-operator`、`oc/result`、`oc/work`）。
