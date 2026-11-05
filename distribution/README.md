# `distribution/` — 把宿主接到 oc_app 的引导安装器

`oc_app` 是 Contexture 业务应用,通过 MCP **live 提供**整套 agent 接口——tools、prompts
(命令入口)、resources、业务(team);连接器经 oc_app 的网关代理。因此 distribution **不再编译
或安装 agent 接口**,只做一件事:**把宿主接到 oc_app 的 live 端点,并以可回滚的 owned-file 事务
管理那几份「无法 live 获得的静态引导物」的安装生命周期。**

```text
oc_app capability manifest (.gen/oc-app-capability-manifest.v2.json)
  → resolve(取 oc-app MCP endpoint)→ plan → render(引导文件集)→ package
  → install/apply → reconcile/sync → doctor/rollback → leave
```

它不读取业务领域源码，也不部署 OC App、Storage、Prefect 或 Omnigent Server。
可选的 Omnigent **Host 客户端**通过上游公开 CLI 接入机器，不归 Distribution 复制运行态。

## 产品首发与外部 Agent

产品三面为 **Productsite / Console / Workspace**。个人产品首发使用外部 Agent 经共同 MCP
接入：`oc bootstrap --agent mcp`，已有安装使用 `oc mcp register`。未连接 Provider 是正常空态，
不是安装失败；产品不会自动安装 Hermes、创建原生聊天会话或启动 Provider。
常驻运行由所选外部 Provider 独立承担，普通 MCP Agent 使用相同授权、scope 与 approval 规则。

默认 target 枚举和 bundle catalog 不包含 Hermes。历史 Hermes descriptor、applier 和 credentials
兼容代码保留；仅显式 `--target hermes` 构建 mock 引导配置，不包含 Hermes engine。
独立 mock 可用 `distribution/cli/oc-hermes-mock` 调用源码树内的独立 operate 入口；不进入产品 compose，
不修改或删除旧 Home/credentials。专用服务需显式创建 `ReleaseCatalog(..., include_mock=True)`
才能提供旧 Hermes 引导 artifact，默认产品 catalog 不提供它。

## 无任务的开发机器接入

Cockpit Next 的「系统 → 连接」提供两条命令：安装 OC Client，随后
`oc connect --server <运行地址>`。不要求 Project、Task、Runner 或 OC Machine 声明。
Linux/macOS 需要 Node.js 22+，首次安装 Omnigent 需要 uv。Windows 上的 Claude、Codex 和其他
stdio MCP Agent 由公开 setup 指南自动使用已有 WSL 安装同一个 Client；Windows facade 只负责把
`wsl.exe → oc mcp proxy` 写成宿主所需的配置。这个 MCP 使用场景不以 Session 为首次完成条件，
也不要求用户手动进入 WSL。各平台共用设备授权、Client、作用域凭据、MCP bridge 及
`sync`、`doctor`、`leave` 生命周期。
macOS Codex 桌面应用走相同 bootstrap 和 Codex target adapter。adapter 优先调用官方
`codex mcp add`；未单独安装 CLI 时，按同样的冲突检查和回滚规则合并用户级
`~/.codex/config.toml`。桌面应用、CLI 和 IDE 从这份配置读取同一个 `oc-app` stdio bridge。
未知宿主使用 `mcp` Hand；核心生成 `oc.host-mcp-registration/1` 描述，由当前 Agent 只转换配置位置
与格式，无需增加新的认证、凭据或代理实现。

### 已接入机器追加 Copilot / 通用 MCP 宿主

已完成设备授权的机器使用 `oc mcp register`，不要再次执行 `bootstrap`。
该命令使用既有 Client 管理凭据签发独立 `mcp` Hand，只增补 targets 和凭据索引，保留
Claude/Codex 凭据、运行连接以及原有 adapter mode。重复执行不会重新签发有效凭据；
进程中断后可从私有 journal 恢复。若签发结果不明确，命令停止而非静默轮换凭据。

命令输出不含密钥的 `oc.host-mcp-registration/1` 声明。VS Code/Copilot 将其 transport
映射为用户级 MCP 配置的 `servers.oc-app`（VS Code 格式）；不要把 token 放进配置。
Windows 的 stdio 命令使用 `wsl.exe -d Ubuntu --exec`，再启动 WSL 中的 OC Client，
参数为 `mcp proxy --hand mcp`；发行版名称以本机实际安装为准。
注册后必须验证 initialize、tools/list 和一个只读调用，不能只验证声明文件存在。
这仅接通 MCP 工具，不会把当前 Copilot 对话注册为受管 Omnigent Session。

### 配置驱动的受管 Agent 与常驻会话

执行适配统一声明于 `hands/adapters/agents.json`，Client、Team 和 Cockpit 消费同一目录。
`oc agent list` 显示已配置适配；`oc agent check <name>` 检查依赖和 Provider 报告，
不把凭据存在当作真实推理成功。`oc agent prepare <name>` 在锁定运行环境中增补可选依赖。
Copilot 使用已有 Omnigent SDK Harness，不安装第二个 Host，也不复制 VS Code 登录态。

`oc agent <name> --background --request-id <id> [-p <prompt>]` 将新会话明确放到已有 Host，
发起命令退出后仍由 Host 管理。通过 `oc agent session status|send|stop <ref>` 回读或操作；
不确定创建结果保留本机请求回执并停止，不能换一个请求 ID 盲目重试。
这是新受管会话，不是把任意既有 IDE 对话伪装为同一个 Session。Copilot adapter 使用稳定的
provider session id 和官方 SDK resume；只有在目标机通过共享 store、工作区路径约定与单写者
交接检查后，VS Code 才能通过官方 External-session discovery 打开同一个 Copilot-harness 会话。
Windows + WSL 不把两侧 ``~/.copilot`` 当成共享 store，也不允许 WSL 进程跨 9p 写 Windows
SQLite/WAL；若使用 Windows 原生 Copilot runtime，必须由显式 installer/doctor 配置并通过真机验收。
详见 [适配与常驻会话设计](../docs/design/40-runtime/agent-adapters.md)。

发布桥接修改时须重建并发布 Client bundle；客户端 `oc sync` 才能取得修复。
锁定 Omnigent source patch 还必须通过 `build_omnigent_runtime.py` 生成独立、可复现的
`omnigent-runtime` wheel release；repo-less Client 只安装该校验产物，不会绕回未打补丁的上游 Git URL。
未发布前的本机验证可将标准 bundle 安装到独立 lib 根及独立安装账本，在 MCP 启动进程
设置 `OC_CLIENT_LIB_ROOT` 指向该根；不要修改共享安装文件，也不要对该验证根运行远端 sync。

连接后，普通用户只使用 OC 入口显式启动受管现场：`oc agent pi`、`oc agent codex` 或
`oc agent claude`；三者默认都新建现场。只有显式传入 `--resume [SESSION]` 才恢复已有现场；
Codex 也兼容 `oc agent codex resume [SESSION]`。OC 只把这些入口转换成 Omnigent 公开的
`--resume [SESSION]` 参数，不扫描或改写 Provider 的会话目录。裸 `codex resume` 只查询当前
`CODEX_HOME`，因此不会列出 Omnigent 隔离管理的历史。

新建 Project 只能在 Agent 中完成，并且必须同时确认一个目录；默认是 Agent 当前目录，也可改选同机路径。
Agent 取得 binding ticket 后调用 `oc project apply`，Client 会连续完成锚写入、receipt 回传和 Workspace
登记，首次有效绑定自动成为默认自动化路由。Project 可以继续绑定多个 Workspace，供手动 Session 选择；`/project bind <slug>` 保留给既有 Project 的迁移、恢复与新增运行位置；
`oc workspace observe` 只用于显式刷新新鲜度，不是新建主流程中的人工步骤。无匹配 receipt 的目录仍只会登记为 `observed`。
Client 从自己的私有配置读取已连接地址并固定传给底层 Omnigent，拒绝 Agent 参数中的 `--server` 覆盖，
避免误开一个没有进入 Cockpit 的本地 Session。映射使用显式 allow-list，Provider 返回的任意
harness 名不能变成可执行命令。`oc omnigent ...` 仅保留为兼容的底层运维接口，不出现在普通用户
接入流程。

仅有 Pi、或暂时没有 Claude Code/Codex 的机器也能完成 Client bootstrap；不会伪造 Pi 的 MCP adapter。
Omnigent 登录与 OC Client 凭据保持分离，应选与 Cockpit 同一个 Provider 账号。
安装收据仅存在本机，页面实时读取 Omnigent Host/harness 检查；钥匙的 `last_seen` 不是机器心跳。
**当前限制**：OC 后端用部署配置的 Provider 凭据读取 inventory，并不随浏览器用户切换；
当前页明确标注这一范围，并提供直接打开 Omnigent 核对的入口。Machine 关联记录按 OC 用户隔离，
但不能据此声称 Provider inventory 也按该用户隔离。手动用户与自动化服务身份对齐尚未实机验收。

`connect` 对已有在线 Host 只检查和复用，不调用会中断进程的上游 `host enable`。
存在其他在线连接或无法确认服务端状态时会停下；明确的重启仍由 `restart` 动词负责。
已有 Omnigent 可执行程序不会被覆盖或补写 OC 安装所有权。
可选 `--machine machine://...` 用于关联**已声明**的 OC Machine，供后续自动化放置使用。

直接运行裸 `pi` / `codex` / `claude` 不会被 OC 扫描或事后接管；历史导入也不能冒充实时现场。
只有 `oc agent` 从创建起形成同一个受管 Session。CLI 双端会话的独立验收见
[分步集成方案](../docs/briefs/cockpit-next-two-workflow-integration-review-plan.md)。

## 只安装「无法 live 获得的引导物」

| 引导物 | 为什么必须静态 |
| --- | --- |
| MCP server 注册(`.mcp.json` / Codex registry / Hermes overrides / 通用注册描述) | Hand 经 Client bridge 无环境变量地连 oc_app；Hermes 用受管直连 |
| Claude plugin 清单 | Claude Code 从 skills-dir 发现 MCP 声明所需 |

agent 接口内容(profiles、commands、skills、operation filter、披露)**全部 live**,不再进包。

## 目录

```text
cli/         curl bootstrap 与 Agent/hook 调用的 Client primitives
client/      Connection/credential/managed-unit state、SessionInventory、Project Binding/Adoption
targets/     CC/Codex/Hermes 引导描述符:mcp_registration · lifecycle · project_context · install/uninstall
resolve/     读 capability manifest → 唯一的 oc-app MCP server
plan/        target policy → 无文件 bytes 的 InstallationPlan(仅 MCP 注册 + lifecycle + conformance)
render/      InstallationPlan → target-native 引导 RenderedTree(bytes)
package/     deterministic、repo-less bundle
apply/       owned-file transaction、InstalledState、rollback、对称 uninstall
bundle/      只读 HTTP release route
tests/       install/upgrade/tamper/rollback/uninstall 契约
```

`InstallationPlan` 记录 MCP registration、lifecycle bindings 与 native/emulated conformance;它不含
文件内容。只有 `RenderedTree` 出现目标路径和 bytes。每个 package 同时携带 plan digest 与
rendered-tree digest,避免 renderer 变化被误记成上游业务变化。

## 宿主适配形态(都只装引导)

- **Claude Code**:`.claude-plugin/plugin.json` + `.mcp.json`(Client stdio bridge)；命令与能力 live 走 MCP;
- **Codex**:`oc sync` 通过官方 `codex mcp add` 注册 Client stdio bridge；本地 plugin/marketplace
  不再是 MCP 可用性的前置条件；
- **Hermes**:home 级 `config.overrides.yaml` 注册 oc-app(合并进 `config.yaml`,保留用户 key、
  权威设 `mcp_servers`),用户 config/session/memory 分离。
- **其他 stdio MCP Agent**:领取中立注册描述；宿主只把 `command` 与 `args` 转成自己的配置格式。

Client 统一拥有 `~/.oc/client/` 下的 credential、checkpoint、outbox、transaction 与 migration receipt；
Hand target 的历史安装账本在 Client upgrade 时迁入该布局。未知文件默认不动；
Agent 启动 MCP 时统一执行 Client 的 `oc mcp proxy --hand ...`，不在 Hand 内复制 bridge；
Connection Registry 读取 endpoint/该 Hand credential，不要求用户 export token；
prepare 后先做目标原生注册/校验,成功才 commit,失败按 pending receipt 精确 rollback。

`oc sync` 首次切到 v2 时,仅在检测到旧 Team projector 的 `~/.claude/oc/harness-version` ownership
stamp 后归档旧 commands/agents/hooks 和对应 settings;原生校验失败会恢复文件和原始 settings,
用户自有 hook/配置不参与迁移。Task 自动执行属于服务端
`automation/`，不会安装进 Hand 的本地引导包。

终态设计与迁移记录见
[`../docs/briefs/distribution-final-shape-spec-and-plan.md`](../docs/briefs/distribution-final-shape-spec-and-plan.md)。

```bash
python3 distribution/package/build_release.py
python3 distribution/tests/selftest_v2.py
```
