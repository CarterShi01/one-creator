# Omnigent Runtime Authority 运维手册

适用固定版本：`8ad8c7bd7a81beff577d4a42c6d7d197155a9a7e`。Omnigent Server 与 OC App
是并列 authority：这里的操作只处理 Omnigent PostgreSQL、artifact 和 Server，不处理 OC Object DB、
Prefect、Kanboard 或 Resident Hermes。

## 启动与停止

1. 在仓库 `.env` 写入三个独立 secret；cookie secret 必须是 `openssl rand -hex 32` 产生的 64+ 位十六进制。
2. 执行 `hands/providers/omnigent/operations/omnigent-up.sh`。脚本先验证 vendored source 的精确 commit，再 build/start。
3. `curl -fsS http://127.0.0.1:${OC_OMNIGENT_PORT:-6767}/health` 必须返回 `{"status":"ok"}`。
4. 停止仅执行 `docker compose --profile omnigent stop omnigent-server omnigent-postgres`；不要删除 volume 或
   `${OC_STORAGE_ROOT}/providers/omnigent`。

端口默认只绑定 `127.0.0.1:6767`。公网由 Omnigent 专用受信 TLS ingress 暴露，浏览器 Workbench 直连该 origin；不要把
terminal、files、transcript 或 WebSocket 经 OC App 转发。

## 备份

执行 `hands/providers/omnigent/operations/omnigent-backup.sh`。输出目录包含：

- `postgres.dump`：custom-format、无 owner/ACL 的逻辑备份；
- `artifacts.tar.gz`：Session Agent bundle/artifact；
- `SHA256SUMS` 与不含 secret 的 `manifest.json`。

默认位置是 `${OC_STORAGE_ROOT}/backups/omnigent/<UTC timestamp>`，应再复制到与核心机不同故障域的加密
备份。备份不包含 Host 本地 workspace、模型登录态或 terminal 内容。

## 恢复演练

先用一次性 tmpfs PostgreSQL 做无损演练；它不停止或写入当前 Server/DB/artifact：

```text
hands/providers/omnigent/operations/omnigent-restore-rehearsal.sh --from /absolute/path/to/backup
```

脚本验证 manifest/source lock/hash，拒绝 artifact tar 的绝对路径、`..`、symlink/hardlink 和
特殊文件，将 dump 恢复到临时容器，确认存在应用表。2026-08-29 最新开发备份实测：
18 个应用表、84 个 artifact 条目，容器退出后自动删除；live Server/DB 未停机。

真正恢复会替换 Omnigent DB，必须显式执行：

```text
hands/providers/omnigent/operations/omnigent-restore.sh \
  --from /absolute/path/to/backup \
  --confirm EMPTY-OMNIGENT-AND-RESTORE
```

脚本先在任何破坏性动作前验证 closed manifest、source lock、hash 和安全 tar，再做
pre-restore backup、停止 Server 并重建数据库；当前 artifact 不删除，而移动到
`artifacts.pre-restore-<timestamp>`。恢复后依次验证 health、Host reconnect、Workbench session inventory，
最后再启动 OC binding reconciler。恢复演练不得在未确认目标环境时执行。

## 升级与回滚

1. 先备份并记录 Server `/api/version`、image digest、DB migration revision。
2. 在独立分支更新 `hands/providers/omnigent/source.lock.yaml`、component metadata、compose image tag 和
   capability fixtures；verify script 必须继续验证精确 source commit。
3. 在 canary Server 跑 Host reconnect、Session resume、ACL、390px mobile 和 Provider contract。
4. 停写窗口内备份，部署新 image，观察 migration 与 health，再放 Workbench 流量。
5. 回滚优先部署前一 image；若新 migration 不向后兼容，先停 Server，再用本手册恢复升级前备份。

不允许 OC App 直读 Omnigent DB，也不允许只回滚 DB 而保留不兼容 artifact/schema。

## 故障判定

- Server down：Workbench 独立显示不可用；OC Runtime read 返回 `availability=unavailable`，不能回落为
  `offline` 或使用陈旧 Activity 冒充当前事实。
- Host disconnected：Server 仍健康，Host/Session 的 live 字段按 Provider snapshot 判断；不改 OC Machine
  的 owner/trust/platform 声明。
- OC App down：Workbench 与人工 Session 仍可用；OC 自动 create/bind/reconcile 暂停。
- Prefect down：人工 Workbench 和已存在 Session 不受影响；durable 自动流程暂停，Omnigent 不接管 retry
  authority。

日志与故障工单不得附带 cookie、bearer token、prompt、terminal bytes、文件内容或绝对用户路径。
公网 Runtime ingress 从
[`../../hands/providers/omnigent/operations/omnigent-ingress.nginx.example.conf`](../../hands/providers/omnigent/operations/omnigent-ingress.nginx.example.conf)
生成，并在发布前核对 Cockpit `frame-src` 与 Runtime `frame-ancestors` 双向精确白名单。

## OC CLI Host 配对

`oc omnigent install` 需要 Node.js 22+，并在下载/构建前预检。`pair/start` 会再次验证当前 PATH，因为上游会把
该 PATH 固化进 systemd/launchd service；不能用 Node 22 安装后切回 Node 20 再启动。失败不写安装 receipt，
也不更新 Server target。
安装成功也保持 `activation=disabled`，不会因为机器上已有 Claude/Codex/Hermes 就自动启动。

```text
oc omnigent install
oc omnigent login --server https://runtime.example.com
oc omnigent pair --server https://runtime.example.com --machine machine://core-host
oc omnigent status --json
```

`status` 默认只看 Host daemon；需要 Session id/status 时显式加 `--sessions`。文本和 JSON 输出都经过 OC 字段白名单，
不会包含 Session title、workspace、Host log path 或上游错误正文；完整 terminal/files/session 操作回到
Workbench，不把 CLI status 当作第二个控制台。

`--machine` 必须是 `substrate/machines/adapters/declaration_data/core/machines.yaml` 已声明的稳定 ref。
pair 不接受 hostname/IP/cwd 推断。官方 Host enable 成功后，CLI 用 `host status --json` 提取该 Server 的唯一
Host id；随后才用私有的 OC client-device credential 调 OC App 的窄 Host-link API。Omnigent bearer 不发送
给 OC App，OC bearer 不发送给 Omnigent。

若第二步登记失败，Host 不会被自动停止：install receipt 保持 `activation=enabled`，同时写
`link_state=failed` 和不含响应正文的错误类型。检查两端状态后重跑同一 pair 命令即可幂等修复。没有
`--machine` 时 Host/Workbench 仍可直接使用，但 OC 不会把它当作任何 Machine 的运行真相。

`oc omnigent leave` 只停止服务并卸载有 OC receipt 的工具。固定上游没有人工 Host registration 的公开
删除接口，因此登录状态、Server 侧 offline Host row 和 OC RuntimeHostLink 均保留；不得为“清干净”而直读
Omnigent DB 或 import 私有 HostStore。需要换 Machine 时用带 expected revision 的显式 repair。

以下命令可重复 2026-08-29 的隔离 local-live canary：

```text
PYTHONPATH=. .venv/bin/python ops/deploy/selftest_omnigent_host_server.py
```

Host 经真实 WebSocket 注册为 online，Provider 读取 50 条
readiness 状态并只认 10 条 literal-true Harness；容器退出后 Server 正确转为 offline。独立 Host-link HTTP
合同还验证 founder client → OC HTTP → RuntimeApplication → RuntimeHostLink 的完整链路。canary 没有
挂载本机 Hand 登录态，也未创建 Agent Session。

## 自动 Session：session-scoped Agent（默认）

自动 Runner 不需要预注册共享 Agent。`runtime.agent_mode` 保持 `session-bundle`：OC Runtime 在每次 create 时
读取 active authoritative WorkItem、Card/Role policy、显式 RuntimeHostLink 与 linked Machine platform，编译
确定性 Agent bundle；Provider 通过公开 multipart `POST /v1/sessions` 创建空 Session，并让 Omnigent 在同一个
DB transaction 中创建、绑定 session-scoped Agent。Provider 随即读取 `/agent` 与 `/agent/contents`，只有
id/version、原始 bytes、digest 全部匹配才落 OC binding。

Runner 收到 binding 后使用自己的 Omnigent grant 直连：再次验证 bound bundle →
`POST /v1/hosts/{host}/runners` 绑定 runtime workspace → 写 Prefect pre-send checkpoint →
`POST /v1/sessions/{id}/events` 发送首条任务消息。create、Host launch 或 event 的响应丢失都不盲重试：create
按 `oc.intent` 收养，Host launch 从 Session row 收养，event 只认 transcript 中唯一 exact user message；没有
证据就保持 unknown/blocked。

在 `~/.oc/runner.yaml` 只需配置 Server credential、`provider_host_ref`、`provider_harness`、Project 闭集和每个
Project 的绝对 `runtime_workspace`。不要填写一个共享 `provider_agent_ref` 来冒充自动 policy authority。
`OC_HANDS_MANAGED_CREATE=production` 还要求 OC App 已接线 WorkItem query、Machine platform query 与
AgentSpec compiler；默认仍是 `disabled`，正式切流必须另走本 runbook 的 live Gate。

在不触碰 live stack 的情况下，可以先复验固定镜像合同：

```text
PYTHONPATH=. .venv/bin/python ops/deploy/selftest_omnigent_session_bundle_server.py
PYTHONPATH=. .venv/bin/python hands/runner/tests/selftest_omnigent_session_bundle.py
```

第一条启动一次性隔离 Server，走真实 multipart HTTP，验证空 Session 与专属 Agent 的原子创建、绑定回读和
原始 tar 字节一致性，随后删除测试容器；它不连接 live DB、Host 或模型。第二条验证 Runner 对 launch 与首
消息响应丢失的收养规则、resume 防重、pre-send crash fail-closed，以及首轮已提交后允许人工 Workbench
继续 steer。两条通过只说明代码级合同成立，不能据此把 `OC_HANDS_MANAGED_CREATE` 改成 `production`。

## 可选共享 Agent 注册（人工 template / 兼容 lane）

固定 Docker entrypoint 不暴露 custom Agent registration，但同一固定镜像包含官方
`omnigent server --agent`。OC 不 fork Server：只有显式提供 AgentSpec 时，`omnigent-up.sh` 才叠加
`ops/compose/omnigent-agent.override.yml`，让原镜像走官方 CLI；默认 stack/entrypoint 保持不变。

这条路径用于人工 Workbench template，或显式 `agent_mode=registered-agent` 的短期兼容 lane；它不用于默认
自动生产 Session。后续的“六元 attestation”说明也只适用于该兼容模式。

先从审阅过的请求生成一个新 revision 目录。输出必须放在 Omnigent storage 的 `agents` 子树，旧 revision
不覆盖：

```text
cp hands/providers/omnigent/operations/omnigent-agent-spec.example.yaml /absolute/reviewed-agent.yaml
PYTHONPATH=. .venv/bin/python hands/providers/omnigent/operations/omnigent-agent-spec.py \
  --request /absolute/reviewed-agent.yaml \
  --out "$OC_STORAGE_ROOT/providers/omnigent/agents/oc_codex_builder/<revision>"
```

输出根目录包含 mode-600 `receipt.json`、OC compiler 原始 tar 和仅含 `config.yaml`/`AGENTS.md` 的 `agent/`
目录。`source_bundle_sha256` 是 OC compiler tar 的 digest；官方 `server --agent` 会重新物化并打包同一语义
文件，因此 live `agent_bundle_sha256` 可能不同。Runner 同时验证 live tar digest 和从内容重算的
`agent_spec_revision`，不能拿 source digest 冒充 live digest。

设置 `OC_OMNIGENT_AGENT_DIR` 为上述输出根目录并重跑 `hands/providers/omnigent/operations/omnigent-up.sh`。脚本只接受位于
`$OC_STORAGE_ROOT/providers/omnigent/agents/` 下、无 symlink、带 receipt 的绝对路径；启用后只读挂载
`agent/`。启动前它会从待挂载的 `config.yaml` 反向重编译完整 AgentSpec，要求 instructions、source bundle、
policy 和 mode-600 receipt 与 OC 确定性产物逐字节一致；不要编辑 receipt 中的 Runner 填写模板，而应将值
复制到 Runner 私有配置。数据库 password 仍只从容器 env 传给官方 CLI，不写进 command/config。若
`/data/config.yaml` 存在，override 继续传给官方 `-c`。

Server 健康后，用自动化专用 Omnigent principal 核对 `/v1/agents` 的 id/version/harness，并创建一个无
initial items、无 Host 的 probe Session；从 `/v1/sessions/{probe}/agent/contents` 取得 live tar SHA-256，
再 archive probe。把 live id/version/digest 与 receipt 的 AgentSpec/policy revision/policy 一起填入 Runner
六元 attestation。OC App Provider 的 create token 与 Runner 的直连 grant 必须映射到同一个 Omnigent
automation principal，或已有明确 Session READ/EDIT grant；可以是不同 token，不能假设不同用户天然可见。

2026-08-29 已用固定镜像的一次性 SQLite Server 实测官方路径：OC materialize → `server --agent` register →
`/v1/agents` → 空 probe Session → bound Agent metadata/contents → 六元语义校验，全程未连接 live DB/Host/模型。

回滚先设 `OC_RUNNER_SESSION_PROVIDER=acp-gateway`，再清空 `OC_OMNIGENT_AGENT_DIR` 并重跑 up。已注册 Agent
row/artifact 留作审计，不直读 DB 删除；它不再被 Runner 使用，也不影响人工 Workbench。

## Runner 直连凭据

Runner 的 Session snapshot、SSE、items 和 elicitation resolve 直接请求 Omnigent Server。它不经 OC App，也
不能使用 OC bearer。默认配置读取 `~/.omnigent/auth_tokens.json`；先以专用、非管理员账号执行：

```text
oc omnigent login --server https://runtime.example.com
chmod 600 ~/.omnigent/auth_tokens.json
```

配置 `runtime.auth_file` 后必须清空 `runtime.token_file`。Runner 只选取与 `runtime.server_url` 完全一致（尾部
斜线规范化后）的 entry；不会猜测相近域名。它会在 access token 临近过期时复用上游
`auth_tokens.lock`，调用公开 `/oauth/token` 并原子保存新值。文件必须是 Runner 用户拥有的 mode-600 普通
文件；错误信息和 runlog 不包含 token。

上述 `omnigent login` 是 first-party grant，权限等同该用户的 Session 权限。生产应改用每 Runner 独立的
OAuth device grant：带 `sessions` scope、独立 `client_id`、可撤销且有绝对期限。当前固定上游的 delegated
scope 允许 `/health`、`/v1/agents`、`/v1/hosts`、`/v1/sessions`，不允许 `/api/version` 或管理 API；Runner
因此用 `/health` 做 readiness。device grant 到期、撤销或 refresh 失败且 access token 已过期时，Runner
fail closed；重新授权，不能回退为共享管理员静态 token。

仅当显式使用 `agent_mode=registered-agent` 兼容 lane 时，才在 `~/.oc/runner.yaml` 的 `runtime` 中同时记录已部署 Agent 的精确
`provider_agent_ref`、整数 `provider_agent_version`、OC 编译输出的
`agent_spec_revision`、同一输出的 bare `agent_bundle_sha256`、`agent_policy_revision` 和实际 effective
`agent_policy`
（version/filesystem/shell/network）。先用专用 Runner
身份查询 `/v1/agents`，确认 id/version/harness 完全一致，再加入 `hands.projects`。任何版本升级都先移出
allow-list，更新并复核六元收据，再重新加入；不能只改 Agent bundle 而沿用旧 revision/digest。Runner 会在 claim
前检查 live version，并在 create 前比较 Card policy，较宽或缺失的部署声明直接拒绝且不产生 Session。
创建或恢复后的实际 Session Agent 还会下载 session-bound bundle，再核对 id/version/harness 和原始 tar.gz
SHA-256，并从 `config.yaml` 核对 `oc_policy_revision`、强 sandbox、write/network/native-shell effective
policy；若中间发生漂移，Runner 会通过 OC Runtime interrupt 该 managed Session 并以
`runtime.session.agent_attestation_failed` 失败，不把其输出写成 Card 成功。

固定版本的 native coding Harness 自带 shell，不能真实落实 `shell=false`。OC AgentSpec compiler 对这种 policy
直接失败；不要把配置中的 `agent_policy.shell` 手工改成 false，也不要为了过 preflight 伪造 policy revision。
这类 Card 保持 ACP lane，或等待能提供可证明 no-shell ceiling 的 Harness。

固定版本的 delegated inventory 不返回 pre-create bundle digest，readiness、create/first turn 和 bound-bundle
校验也不是原子操作。所以 registered-agent 路径仍只允许 closed canary；不作为 production 放行依据。真实兼容 receipt
必须保存部署时 bundle SHA-256、创建后实际 digest 和负向漂移测试。默认 session-bundle 路径没有该共享版本竞态。

正式加入 closed allow-list 前生成只读、脱敏 preflight receipt：

```text
oc run canary-preflight \
  --out ~/.oc/verification/omnigent-canary-preflight.json
```

只有 `ready: true` 才能进入下一步。该命令不发 Activity heartbeat、不 claim Card、不创建 Session；输出文件
为 mode 600，且不会记录 server URL、credential/auth 文件、workspace 路径或 policy 正文。若被阻断，先保持
`OC_RUNNER_SESSION_PROVIDER=acp-gateway`；修复 Host/Harness readiness、Project 闭集或
runtime workspace 声明后重跑，不能手改 receipt 的 `ready`。

## ACL 合同回归

固定源码升级或 ingress/auth 配置变化后，必须用隔离 DB/artifact 跑双用户 HTTP 合同。2026-08-29 已在
`one-creator/omnigent-server:8ad8c7bd7` 的一次性容器中，以只读挂载的同 commit 源码、真实 FastAPI
middleware、SQLAlchemy Conversation/Permission stores 执行以下六类上游测试，结果 `6 passed`：

- 无 grant 的第二用户 list 为空，不能枚举 owner Session；
- READ 可 get，但 post event 为 403；
- EDIT 可 interrupt，但 owner-only stop 为 403；
- archive 只允许 owner；
- revoke 不存在 grant 保持幂等 204；
- 多 Session 混合 grant 的 list 只返回可见集合。

测试容器不连接当前 Omnigent PostgreSQL、不挂生产 artifact、不调用模型；退出即销毁。它验证 Server ACL
实现，但不能替代公网 ingress 的 trusted-header 伪造负测和 Cockpit 两个真实浏览器账户 E2E。生产若使用
header auth，外缘必须删除客户端自带的身份 header，只允许受信代理注入；当前 accounts 模式不应配置该
header 信任链。

## WorkItem placement 一次性迁移

先复制并填写 `ops/migrations/workitem-runtime-placement.example.yaml`。键必须是旧 `hand://` ref，值必须是
Omnigent inventory 中的精确 Host id 与新的 executor kind；禁止按 hostname/IP/显示名猜测。先 dry-run：

```text
PYTHONPATH=. uv run python ops/migrations/workitem-runtime-placement.py \
  --mapping /absolute/placement-map.yaml \
  --report /absolute/runtime-placement-report.json
```

报告中的 `unmapped/conflict` 必须为零才允许 apply。report 与 rollback export 都通过同目录 mode-600 临时文件
fsync 后原子替换，覆盖旧文件也会重新收紧权限。apply 强制先输出 mode-600 的完整 WorkItem rollback export，
并在一个 `BEGIN IMMEDIATE` 事务内对每条记录做 revision CAS；任一并发冲突会回滚整批，不会留下半迁移：

```text
PYTHONPATH=. uv run python ops/migrations/workitem-runtime-placement.py \
  --mapping /absolute/placement-map.yaml \
  --report /absolute/runtime-placement-applied.json \
  --rollback-output /absolute/runtime-placement-rollback.json \
  --apply --confirm MIGRATE-WORKITEM-RUNTIME-PLACEMENT
```

## M9 一次性 Provider 组件证明

```text
PYTHONPATH=. .venv/bin/python ops/deploy/selftest_omnigent_orchestration_server.py
```

该命令启动固定镜像的一次性 Server，经真实公开 HTTP 创建四个独立 Session+Agent，验证 reviewer 只读
AgentSpec、OC ordering ledger、usage live join、archive-release 和 Provider delete。它不连接当前 Server/DB、
不启动模型 Harness，因此不能替代生产身份和真实模型的 LIVE-09 收据。
