# OC 原生运行时与两种部署形态：交接清单（给部署测试机）

Date: 2026-11-09（第 2 版，覆盖本地与私有云两种形态）
Branch: `feat/local-native-runtime`
Design: [终态设计](oc-commercial-end-state-design.md) · ADR 0150 · [部署总览](../../deployment/README.md)

开发机已经完成重构代码，以及开发机上能做的全部验证。这份清单写明**已经验证过什么**、
**必须在真实环境验证什么**、**已知问题和后续工作**，每项都有做法和通过标准。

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

开发机（Linux aarch64，无 root、无 Docker、无 Node、无公网 IP）上，两种形态都已**从构建出的安装包目录**
跑通到全部服务就绪。**没有**验证的是：Windows、systemd 真实安装、真实 HTTPS 证书、前端编译与打包、
官方 Home 认领、真实 Agent 接入、发布到官方主机。这些必须由测试机完成。

---

## 1. 开发机上已经完成的验证

| # | 内容 | 结果 |
|---|---|---|
| V1 | Omnigent 0.14.0 与 Prefect 3.8.3 脱离容器、用 SQLite 原生运行 | ✅ |
| V2 | Work 契约在 Object DB 存储上全部通过（`check_work` + 专项测试） | ✅ |
| V3 | 原生运行时与私有云形态单测：状态、端口、公网地址校验、服务环境、入口配置（IP/域名）、地址切换、登录限速、supervisor、Web 边界、备份恢复、升级前备份、服务器安装/更新/回滚（模拟系统调用） | ✅ 20 项 |
| V4 | 签名发布单测：确定性打包、签名与验签、接收端幂等与拒绝篡改、`install.sh` 生成与 `bash -n`、更新器先验签再下载 | ✅ 6 项 |
| V5 | 本地形态：从安装包目录启动，4 个进程就绪；内置边界行为逐项对照原 Nginx 配置 | ✅ |
| V6 | **私有云形态**：从安装包目录启动，5 个进程就绪（HTTPS 入口用占位进程代替 Caddy）；以公网 Host 访问时登录签发地址、MCP 资源地址、Workbench 单点登录跳转、CSP 全部使用公网地址；伪造 Host 被拒绝；同一来源第 31 次令牌请求返回 429 | ✅ |
| V7 | 访问地址切换：运行中拒绝；停止后 IP → 域名 → 本地，实例标记同步变化 | ✅ |
| V8 | MCP OAuth：`/mcp` 401 → 资源文档 → 授权服务器文档 → 动态注册 → 未登录跳到账户登录 | ✅ |
| V9 | 崩溃自动恢复；停止后无残留进程；supervisor 被强杀后子进程退出（Linux） | ✅ |
| V10 | 备份 → 修改 → 恢复；篡改的备份被拒绝且不改动现有数据 | ✅ |
| V11 | 依赖锁在 Windows x64、Linux x64/arm64、macOS arm64 上全部能用二进制包解析（dry-run） | ✅ |
| V12 | 安装包构建器完整跑通（含字节码预编译、产品源码门禁）；CPython 与 Caddy 用占位物代替 | ✅ 部分，见 T1 |
| V13 | 回归：35 项检查全部通过，见 §5 | ✅ |

实测资源（本地形态，无 Caddy）：常驻内存约 710 MB。冷启动在 2 核 aarch64 上约 3.5 分钟，
不代表真实机器（见 T4）。

---

## 2. 必须在测试机上完成的验证

> 顺序建议：T1 → T2/T3（私有云，最关键的未知点）→ T5–T9（Windows 与桌面）→ T10–T12。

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

### T2 私有云：IP 证书原型（最大的未验证点）

在一台有公网 IPv4、放行 80/443/8443 的 Linux 服务器上：

```bash
sudo OC_NATIVE_RUNTIME=/tmp/oc-runtime PYTHONPATH=/tmp/oc-runtime/product:/tmp/oc-runtime/envs/core \
  /tmp/oc-runtime/python/bin/python3 -s -m deployment.native.server install --runtime /tmp/oc-runtime
```

（正式路径是 `install.sh`，见 T11；这里直接调用服务器命令，先验证运行时。）

- 关键问题：**内置 Caddy 能否为裸 IP 申请到 Let's Encrypt 证书**。生成的配置在
  `/var/lib/contextoctopus/instance/config/Caddyfile`，对 IP 使用 `tls { issuer acme { profile shortlived } }`。
  Let's Encrypt 已正式支持 IP 证书，但 Caddy 侧我只找到测试环境的成功案例和一个状态不明的问题报告。
- 通过标准：浏览器打开 `https://<IP>` 无证书警告；`https://<IP>:8443` 的 Workbench 同样可信；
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
| 端口 | 对外只有 80/443/8443；`ss -ltnp` 中 8787、6767 和 Prefect 端口只在 127.0.0.1 |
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

### T7 前端编译与界面测试

开发机没有 Node，**以下文件改动后从未编译或运行过**，必须先修正再继续：

- `frontend/client/src/connection/ConnectionApplication.tsx`、`connection.css`、`native.ts`
- `frontend/client/host/lib/runtime.cjs`、`main.cjs`、`preload.cjs`、`scripts/*.cjs`、`tests/*.cjs`、`ui-tests/*.cjs`、`lifecycle-tests/common.cjs`
- `frontend/web/ui-contract/core.spec.ts`、`frontend/contract/*.ts`（仅注释）
- `official/site/src/server-install.js`、`scripts/server-downloads.mjs`、`scripts/test-browser.mjs`、
  `scripts/import-owned-native-handoffs.mjs`、`tests/*.mjs`、`account/HomeApplication.tsx`、`index.html`
- `official/identity/src/home/install-options.ts`、`tests/home-install-options.test.mjs`

```bash
npm --prefix frontend/client run typecheck && npm --prefix frontend/client run lint
npm --prefix frontend/client/host test && npm --prefix frontend/client/host run test:ui
npm --prefix official/identity test
npm --prefix official/site run verify && npm --prefix official/site run test:browser
```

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

---

## 3. 已知问题与后续工作

| # | 问题 | 影响 | 建议 |
|---|---|---|---|
| K1 | **端到端测试框架仍在模拟 Kanboard**：`e2e/system/stack.mjs` 用假的 Kanboard JSON-RPC 预置任务并提供 `/__e2e/state` | 系统级 E2E 中依赖预置任务 9001 和看板状态断言的用例会失败 | 改为用 `e2e/system/seed.py` 把任务写入 Object DB，`/__e2e/state` 改读 `/v1` 的任务接口 |
| K2 | Omnigent wheel 不含 Workbench 前端 | Workbench 页面只有 API | 从上游构建或提取 `web/dist`，通过 `OC_OMNIGENT_WEB_DIST` 传入构建 |
| K3 | 官方 Home 的生产更新自动化已移除：旧的 `publish-personal-offer.sh` 会修改生产环境变量、切换镜像并带回滚，现在只做公开验证并打印要设置的四个变量 | 发布新版本时需要运维手动更新官方 Home | 官方 Home 切到 identity 镜像后重建这段自动化 |
| K4 | 私有云实例切换访问地址后，官方 Home 中登记的实例地址不会自动更新 | 账户页的「打开 Workspace」可能指向旧地址 | 给官方 Home 增加实例地址更新接口，或在 `set-address` 后重新登记 |
| K5 | 访问地址只能用服务器命令查看和切换，网页里没有设置页 | 不影响功能 | `/v1/server-info` 已返回 `public_origin`，可在系统页只读展示 |
| K6 | 只支持公网 IPv4 和域名，不支持 IPv6 地址和内网地址 | 纯内网服务器无法使用私有云形态 | 按需求再评估（内网需要自签或内部 CA） |
| K7 | Workbench 使用 8443 端口 | 个别网络会拦截非标准端口 | 若成为问题，改为同一端口下按路径或子域名转发（需要 Omnigent 支持） |
| K8 | 运维用的 Compose 栈（`ops/`，创始人自己的多机环境）仍然用 Docker 运行 oc-app、Prefect、Omnigent | 不属于用户产品；其中的 Kanboard 服务已移除 | 该环境是否也改为原生运行时，另行决定 |
| K9 | Windows 上「连接已有 OC」后的旧式 `connect-agent` 和 `oc` 客户端仍依赖 WSL | 只影响旧接入方式；新界面不使用 | 确认无人使用后删除 WSL 桥 |
| K10 | 「已有 Agent 连接」只能说明有过授权，无法区分是哪个 Agent | 提示较粗 | 让 `/v1/account/hands` 带上 OAuth 客户端名 |
| K11 | macOS 未适配；`package-validated-mac.cjs` 仍引用旧产物 | macOS 不可用 | macOS 工作开始时处理 |
| K12 | 签名：Windows/macOS 安装包未签名 | 测试期需要手动放行 | 资质到位后接入构建并补测 macOS 自动更新 |
| K13 | 设计文档 `instance-deployment.md`、`linux-center-acquisition.md` 只加了失效说明，正文未按新合同重写 | 文档与实现不一致的部分已标注 | 验收通过后重写 |
| K14 | 历史 runbook、evidence 仍描述容器流程 | 仅历史记录 | 保留 |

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
  oc_app.tests.test_work_objectdb_store tools.verification.test_product_artifact_gate \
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

最后一次完整运行（2026-11-09，开发机，提交前）的结果：**以上命令全部通过**，共 35 项：

| 范围 | 结果 |
|---|---|
| 原生运行时与私有云形态（20 项单测）、签名发布（6 项单测） | 通过 |
| Work 存储、产品源码门禁（34 项）、Agent 指令审查（11 项）、产品/供应商分离、图版本、托管图 | 通过 |
| 桌面 facade：10 个测试文件 | 通过（PowerShell 编码 2 项在 Linux 上跳过） |
| OC App 模块契约 | 36 项全部通过 |
| 存储自检（`run-selftests.sh`，含布局、关系型、事务、预检） | 全部通过 |
| 产品暂存检查（裁剪后的产品可独立导入并启动应用图） | 通过 |
| 运维：启动目录、部署计划、生成运行时一致性 | 通过 |
| 架构：领域布局、仓库卫生、最终架构就绪、角色图与图种子一致性、架构披露 | 通过 |
| HTTP 会话、单一人类接口、Agent 接入自检、Owner 数据集初始化 | 通过 |

新增 Work 数据集带来一个新的数据库迁移（`work.tasks.v1`），存储自检中写死的迁移数量、表数量和账本末尾顺序
已同步更新（`selftest_relational.py`、`selftest_transactions.py`、`selftest_oc_owned_preflight.py`）。

在本次改动之前就失败、与本次无关的检查（已在 `master` 上确认）：

- `ops/tests/selftest_recovery.py`：`untrusted-owner-recipe`（环境声明里的 OpenViking 恢复配方不在信任表中）。
- `tools/architecture/check_oc_app_architecture.py`：`graph_admin.py` 使用 argparse。
- `tools/architecture/check_vertical_ownership.py` 与 `tools/verification/product_artifact_gate.py --source`
  的源码边界扫描：工作区里的 `.claude/worktrees/` 副本导致重复和误报，在干净检出中应消失。
- `docs/adr/scripts/validate-adr.py`：27 处既有问题（本次新增的 ADR 0150 通过）。

`tools/architecture/check_oc_app_contracts.py` 报告能力台账缺少三个 `team/ops/govern/*` 工具；
这些工具不在本次改动范围内，但我没能在 `master` 上复现确认（旧代码依赖已卸载的包），请测试机核对。

Agent 指令文本中的「Kanboard」已改为「OC Work」，8 个指令体的审查指纹
（`oc_app/bootstrap/runtime_instruction_reviews.py` 的 `_PINS` 与测试夹具）已同步更新。
这属于对 Agent 可见内容的修改，请负责指令审查的人过目这 8 处改动
（`work`、`work/planning`、`work/planning/plan-work`、`work/root-task-execution`、
`team/automation-operator`、`team/copilot-operator`、`oc/result`、`oc/work`）。
