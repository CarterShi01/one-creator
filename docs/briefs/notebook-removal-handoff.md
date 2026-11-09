# Notebook 退出 OC Core：交接清单（给部署测试机）

Date: 2026-11-09（第 3 版：Hermes 的 Notebook 实例下线，见 §2.1；旧主机上的 Notebook 全部清除，见 §2.2；两条 Project 声明已改写）
Branch: `refactor/remove-notebook`（基于 `master` `04dfb50b`），合入 `master` 后由测试机接棒
Decision: [ADR 0151](../adr/0151-notebook-exits-oc-core.md)（取代 ADR 0135）

开发机已完成全部代码修改，以及开发机上能做的验证。本文写明**改了什么**、**已经验证过什么**、
**必须在测试机上验证什么**，以及开发过程中发现的、`master` 上原本就存在的问题。

---

## 0. 结论

Notebook 已从核心系统中**直接删除**（按 founder 决定：不保留独立目录、不迁出；Git 历史可找回）。
安装包、原生运行时、部署声明、灾备、前端和 MCP 面都不再包含 Notebook。
Vault 里的笔记内容本来就不在 OC 数据里，删代码不会删任何用户笔记。

| 范围 | 处置 |
| --- | --- |
| `oc_app/modules/notebook`、`oc_app/capabilities/notebook` | 删除 |
| MCP `notebook` Role 与 8 个 Tool | 删除；Runtime 面 78 Role / 65 Skill / 328 Tool，图节点 471 |
| `/v1/notebook/{list,read,captures}` | 删除；人类 REST 路由 165 条 |
| 消息 `notebook.inbox.backlog` 与它的定时生产者 | 类型删除；`oc_app/hosts/workers/message_conditions.py`（只做这一件事）删除 |
| 已有的 open Notebook 消息 | 追加迁移 `message.v2` 撤回（`withdraw_reason=producer-retired`），已解决/已撤回的历史不变 |
| Cockpit “笔记”页、`notebook.capture`/`notebook.deposit` 动作 | 删除；`idea.appraise` 不再写笔记，“明确不做”改为写在提案里 |
| 旧链接 `?v=notebook…`、`?v=memory&knowledge=notebook` | 落到首页（`/cockpit`） |
| SilverBullet、Vault 备份 cron、`notebook-dr` 灾备、`OC_NOTEBOOK_DIR` | 删除；cron 协调器会从旧主机清掉 `notebook-backup.sh` 和 `message_conditions` 两行 |
| 架构图 knowledge-context | 只描述 Project Resource；SilverBullet 结构事实删除 |
| 用户手册第 11 章 | 改为“信息与 Project Resource” |
| Hermes 的 Notebook 实例（founder 已确认下线） | 删除 `hermes/instances/notebook`、`notebook-editor` Profile、`notebook_provider_contract`；mock 由五角色改为四角色（Conversation/Cron/Information/Team），独立装配由 13 个服务变为 12 个；Information 的 Contexture 选择去掉 `notebook`；conversation/cron 不再挂载 Vault。部署机下线步骤见 §2.1 |

**保留不动（有意为之）**

- 负向门禁里的 notebook 条目（`deployment/product-source-manifest.json` 的 `dedicated_identifiers`、
  `bundle_signatures`，`tools/verification/check_external_agent_core_exit.py`，
  `deployment/tests/product_runtime_probe.py`）：它们断言 Notebook **不会回来**。
- `.dockerignore` 里的 `oc-notebook-vault`：防止旧主机上的 Vault 目录被打进镜像。
- SQL 迁移 `message.v1` 和迁移报告里的 `notebook://` scheme：历史数据迁移，不能改。
- `hermes/compat/`、`hermes/docs/legacy/`、`hermes/ui/legacy/` 里的 Notebook 档案：不可执行的历史档案。
- 历史文档：ADR 0090/0135、`docs/briefs|research|handoff|evidence`、`docs/handbook/90-product-review.md`、
  `docs/archive/notebook-vault/`。
- `official/site/operations/contextoctopus.unified.nginx.conf` 的旧参数列表：只用于把旧链接转交给产品，
  且官网当前不能从 master 重建（见 local-native-runtime handoff §3.1）。

---

## 1. 开发机上已验证（V）

开发机：Linux aarch64，无 Docker、无浏览器（Playwright 无法运行）。

| # | 内容 | 结果 |
| --- | --- | --- |
| V1 | 离线总门禁 `tools/verification/agent_interface_gate.py offline` 的全部步骤（逐项运行，不在首个失败处停止） | 见 §1.1 |
| V2 | Runtime/Architecture 指令复审：`test_runtime_instruction_reviews`、`test_architecture_instruction_reviews`、`test_runtime_instruction_reviews_native`、`test_graph_managed`（含原生存储） | 20/20 通过 |
| V3 | 新增 `oc_app/tests/check_message_notebook_retirement.py`：open Notebook 消息被撤回、已解决的不变、其他生产者不变 | 通过 |
| V4 | Storage：`run-selftests.sh` 里的全部 selftest、`validate_layout.py`、`check_path_boundary.py` | 全部通过 |
| V5 | Recovery/ops：`selftest_host_cron`、`selftest_deploy_plan`、`selftest_startup_catalog`、`generate_runtime.py --check` | 通过 |
| V6 | CI 其余 Python 检查：infra 系列、public surface、human single facade、sessions、OIDC、Team 系列、`tools/infra/validate.py`、`gen_system_view.py --check`、gateway config、`hermes/selftest_layout.py`、`deployment.tests.test_native_runtime`/`test_native_release` 等 | 全部通过 |
| V7 | 前端：workspace/client/web 类型检查；workspace 与 web lint；workspace 单元测试 39/39；web 脚本测试 16/16；`check:migration`（23 Surface、62 动作、60 路由 fixture） | 通过 |
| V8 | 用 Node 直接跑 `core.spec.ts` 中不需要浏览器的两项：60 个路由 fixture 全部规范化正确（含 Notebook 旧链接落首页）；Surface 清单与 `surfaces.yaml` 一致（23 个） | 通过 |
| V9 | 生产构建：`frontend/web`（含 18 页手册）、`frontend/client`（含 bundle 检查） | 通过 |
| V10 | 生成物已重新生成且 `--check` 通过：`graph-seed.runtime.json`、`mcp-role-map.v2.json`、`.gen/oc-app-capability-manifest.v2.json`、`.gen/ops/core/*`、`ops/compose/stack.yml`、`docs/generated/infra-system-view.md`、`distribution/.gen/releases/*`（runtime/architecture） | 通过 |
| V11 | ADR 校验：新 ADR 0151 与 0135 的状态变更无新增问题；ADR 索引已刷新 | 通过 |

### 1.1 离线总门禁结果

在本分支上逐项运行全部 76 步：**72 通过，4 失败**，4 项都不是本次引入：

| 步骤 | 原因 | 归属 |
| --- | --- | --- |
| `golden-contracts` | 需要 Playwright 浏览器（开发机没有） | 测试机 T1/T2 |
| `contexture-application` | 需要 `uv sync`，并从 GitHub 克隆 SkillOpt | 测试机 T3 |
| `agent-adapter-admission` | 需要 CI 提供的 OC App URL 与凭据环境变量 | 测试机跑 CI 即可 |
| `oc-app-architecture` | master 原有问题：`graph_admin.py` 在 bootstrap 层用 argparse | §3 |

对比：未改动的 master `04dfb50b` 在同一开发机上有 8 项失败；本分支修掉了其中的
`oc-app-contracts`、`external-agent-core-exit`、`oc-routing-surface`（见 §3）。

---

## 2. 必须在测试机上验证（T）

| # | 内容 | 做法 | 通过标准 |
| --- | --- | --- | --- |
| T1 | 浏览器 UI 契约 | `npm --prefix frontend/web run test:ui-contract`（以及 client 的 `test:ui`） | 全部通过；特别是 `smoke.spec.ts` 新增的“retired Notebook links land on the home page”，`layout.spec.ts` 空间导航为“项目 / 团队 / 架构” |
| T2 | 系统 E2E J06 | `bash e2e/run.sh contract`，再跑 J06 | J06 只含 C050/C051/C053/C055 并通过；C052/C054 已从覆盖清单删除 |
| T3 | Contexture application 检查 | CI 的 `uv sync --frozen` + `uv run contexture check` | 开发机做不了：`uv sync` 要从 GitHub 克隆 SkillOpt，开发机网络/磁盘不允许；直接用已有环境跑 `python -m contexture.cli check` 是通过的 |
| T4 | 旧数据库升级 | 拿一份含 open `notebook.inbox.backlog` 消息的真实 Object DB 副本启动新版本 | 升级登记 `message.v2`；这些消息变为 withdrawn；收件箱不再显示；其他消息不变 |
| T5 | 旧主机 cron 清理 | 在仍有旧 cron 的主机上跑 `ops/deploy/reconcile_host_cron.py` | `notebook-backup.sh` 和 `message_conditions` 两行被移除，其余用户 cron 保留 |
| T6 | 原生安装包 | 按 local-native-runtime handoff 构建本地与私有云安装包并启动 | 服务就绪；`/v1/notebook/*` 返回 404；Agent 的 discover 里没有 `notebook` |
| T7 | 真实 Agent 接入 | Claude Code / Codex 接入后打开 OC MCP 根 | 根列表不含 Notebook；`/project` 命令正文不再提 Notebook |
| T8 | 旧书签 | 浏览器打开 `/cockpit?v=notebook&notebook=source&note=x.md`、`/?v=memory&knowledge=notebook` | 都落到首页“待我处理”，不报错 |
| T9 | 下线 Notebook Hermes | 按 §2.1 执行 | 见 §2.1 末尾的通过标准 |
| T10 | 清除旧主机上的 Notebook | 按 §2.2 执行 | 见 §2.2 末尾的通过标准 |

### 2.1 部署机：下线 Notebook Hermes

新版 Hermes mock 只有四个角色。`hermes/mock/operate.py up` 不带 `--remove-orphans`，
所以**旧的 `notebook-hermes` 容器不会自己停**，需要手工处理。按顺序执行，每一步先看清对象再动：

1. 盘点：`docker ps -a --format '{{.Names}} {{.Label "com.docker.compose.project"}}' | grep -i notebook`，
   记下它属于 `hermes-mock`（或自选 `hermes-mock*`）项目，还是旧 Core Compose 项目。
2. 停止并删除容器（只删这一个服务）：
   `docker compose -p <项目名> rm -s -f notebook-hermes`；若是旧 Core 项目里的独立容器，用 `docker rm -f notebook-hermes`。
3. 撤销它在 OC 上的普通身份：在 OC 系统 → 接入与权限里吊销 `HERMES_NOTEBOOK_OC_TOKEN`（旧部署叫
   `OC_NOTEBOOK_TOKEN`）对应的程序凭据，并删除 Provider 注册 `hermes-notebook`。
4. 从 Hermes 私有 env 删除 `HERMES_NOTEBOOK_PROVIDER_ID`、`HERMES_NOTEBOOK_OC_TOKEN`、`HERMES_NOTEBOOK_API_KEY`
   （新 preflight 不再读取它们；删除是为了不留无用秘密）。旧 Core `.env` 里的 `OC_NOTEBOOK_*` 同理。
5. 归档状态目录 `<HERMES_MOCK_STATE_ROOT>/notebook/`（旧部署为 `OC_NOTEBOOK_HERMES_STATE_ROOT`）：
   先打包备份，确认一周无需回看后再删。**不要动** `OC_NOTEBOOK_DIR` 指向的 Vault 本身（§4 第 3 条由 founder 决定）。
6. 拉取最新 master 后照常 `python hermes/mock/operate.py up --env-file <private env> --confirm-runtime`，
   再 `verify`。

通过标准：`verify` 显示 11 个服务（启用 n8n 为 12 个）、没有 `notebook-hermes`；其余四个角色
Home/config、日程开关和报告回执与下线前一致；OC 上该凭据状态为已吊销。

### 2.2 部署机：清除旧主机上的 Notebook（founder 已决定全部删除）

Notebook 的运行物都在旧核心主机（新加坡机）上，代码已不再管理它们。founder 的决定是**全部删除**。
笔记库（Vault）是 founder 的个人笔记，删除不可恢复，所以**第 1 步的离机备份必须先完成并核验**，否则不要往下做。

1. **离机备份 Vault（必须先做）**：读出旧 `.env` 的 `OC_NOTEBOOK_DIR`（通常是 `oc-notebook-vault`）。
   `tar --zstd -cf notebook-vault-<日期>.tar.zst -C <父目录> <vault 目录名>`（包含 `.git`），
   计算 `sha256sum`，把归档拷到离开这台主机的位置（founder 自己的电脑或私有对象存储），
   在目标位置重新计算哈希并比对一致；再列出归档里的文件数，和源目录 `find <vault> -type f | wc -l` 比对。
   如果 Vault 有 Git 远端，同时记录远端地址和最新提交号（`git -C <vault> remote -v; git -C <vault> log -1`）。
2. **停止并删除 SilverBullet**：`docker ps -a | grep -i silverbullet` 确认容器名（应为 `oc-silverbullet`），
   `docker rm -f oc-silverbullet`，再删除镜像 `ghcr.io/silverbulletmd/silverbullet`（`docker images | grep silverbullet` 后 `docker rmi <id>`）。
3. **确认 cron 已清理**：`crontab -l | grep -i -E 'notebook|message_conditions'` 应无输出；如有残留，
   用 master 的 `python3 ops/deploy/reconcile_host_cron.py --env-file .env` 重跑一次（它会移除旧行并保留其他用户行）。
4. **删除对外入口**：
   - nginx 站点 `notebook.enjoyapier.cloud`：删除 `/etc/nginx/sites-enabled/` 与 `sites-available/` 中对应配置，`sudo nginx -t && sudo systemctl reload nginx`；
   - 证书：重签当前证书去掉该 SAN（`sudo certbot certonly --nginx --cert-name <现有证书名> -d enjoyapier.cloud -d studio.enjoyapier.cloud -d derp.enjoyapier.cloud`，按实际仍在用的域名列全）；
   - DNS：删除 `notebook.enjoyapier.cloud` 记录；如果 `tailscale serve` 曾暴露 3000 端口，`tailscale serve status` 后关闭对应条目。
5. **删除秘密与变量**：从旧 Core `.env` 删除 `OC_NOTEBOOK_DIR`、`SB_USER`、`OC_NOTEBOOK_TOKEN`、`OC_NOTEBOOK_HERMES_*`、`OC_NOTEBOOK_MODEL*`；
   在 OC 上吊销仍存在的 Notebook 相关程序凭据（与 §2.1 第 3 步合并做）。
6. **删除 Vault 和衍生数据**：确认第 1 步的离机归档核验通过后，删除 Vault 目录本身；
   再删除 `/tmp/oc-notebook-backup.log`、`/tmp/oc-message-conditions.log`，以及 SilverBullet 的索引/数据卷（如有，`docker volume ls | grep -i silverbullet`）。
7. **Vault 的 Git 远端（如有）**：仓库托管处的 Vault 仓库是否删除，由 founder 本人在托管平台操作；本清单不代为删除远端。
8. **Mac 上的 Obsidian 同步**：founder 的 Mac 是旧 Vault 的 Obsidian 同步端；本地那份笔记不在 OC 管理范围，由 founder 自行处理。

通过标准：离机归档存在且哈希一致；主机上 `docker ps -a`、`docker images`、`docker volume ls` 无 silverbullet；
`crontab -l` 无 notebook 行；`curl -I https://notebook.enjoyapier.cloud` 解析失败或不再返回 SilverBullet；
`.env` 中没有 `OC_NOTEBOOK_*`/`SB_USER`；Vault 目录已不存在。

---

## 3. 开发中发现的 master 原有问题

下面这些在**未改动的 master `04dfb50b`** 上就已失败，与本次无关。能顺手修的已在本分支修掉：

| 问题 | 处理 |
| --- | --- |
| `oc-app-contracts`：Team 的 3 个 draft-graph Tool 不在能力账本里，`expected_tool_count` 过期 | 已修：补录 3 个 Tool，数量改为 328 |
| `external-agent-core-exit`：`sw.js` 仍有已退役的 `assistant_session` 参数 | 已修：`sw.js` 去掉 `assistant_session`/`notebook_session`/`notebook`/`note` |
| `oc-routing-surface`：期望数量过期（62 Skill / 333 Tool，实际 65 / 336） | 已修为本分支实际值 78 / 65 / 328 |
| Architecture 指令 pin：`one-creator-business/work`、`work-lifecycle/task-authority` 在 Kanboard 移除时改了文本但没重新 pin | 已复审文本并重新 pin |
| `oc-app-architecture`：`oc_app/bootstrap/graph_admin.py` 在 bootstrap 层用了 argparse | **未修**，与本次无关 |
| `ops/tests/selftest_recovery.py`、`selftest_openviking_recovery_dispatch.py`、`selftest_final_recovery_review.py`：OpenViking recipe 不在受信列表里，报 `untrusted-owner-recipe` | **未修**；本分支的错误数比 master 少（删掉了 Notebook 用例），没有新增失败 |
| `docs/adr/scripts/gen-design-index.py` 会把 `docs/README.md`、`docs/design/README.md` 里手写的“已退役”摘要覆盖回旧文本 | **未修**；本分支没有提交这两个文件的再生成结果 |

---

## 4. 留给 founder 决定的事

1. ~~Hermes 的 Notebook 实例~~：founder 已确认下线，代码已删除，部署机步骤见 §2.1。
2. ~~两条 Project 声明的文字~~：已改为“每周至少一条新信息写入 Project Resource”。
3. ~~旧主机上的 Vault 和 SilverBullet~~：founder 决定全部删除，步骤见 §2.2（先离机备份 Vault）。

founder-ambient 记录、DERP 说明和 Machine 声明里的 Notebook 字样也已一并删除。

---

## 5. 同期做的第三方依赖评估（未改代码）

founder 在本次要求盘点安装包的第三方组件，结论：

- **SkillOpt-Sleep**：它是 Team“已有能力优化”功能的唯一后端（12 个 Tool、operate 角色、11 条接口、两个前端区块），
  且 `pyproject.toml` 依赖它的 git 源。founder 决定**本次不动**，后续单独处理。
- **OpenViking**：保留。它将作为以后的付费高级插件，已不进入安装包。
- **Prefect**（候选，单独任务）：core 环境 128 个包里有 81 个只为它存在（开发机 venv 中约 143MB），
  还多一个常驻进程；OC 只用到定时派发、重试、并发上限和人工等待对账。
- **pywebpush**（待定）：10 个包、约 10MB，只用于浏览器推送。
- **omnigent 环境**：其依赖清单由我们维护，可裁剪；需要在测试机实际打包量体积后再定。
