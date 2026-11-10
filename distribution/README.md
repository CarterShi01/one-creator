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

它不读取业务领域源码，也不部署 OC App 或 Storage。
OC 不安装、不启动、不托管任何 Agent 运行时；Agent 自己经 MCP 向 OC 领取工作。

## 产品首发与外部 Agent

产品三面为 **Productsite / Console / Workspace**。个人产品首发使用外部 Agent 经共同 MCP
接入：`oc enroll --agent mcp`，已有安装也重复同一命令。产品不会自动安装 Hermes、
创建原生聊天会话或启动任何 Agent。普通 MCP Agent 使用相同授权、scope 与 approval 规则。

产品 target、renderer、bundle catalog 均不包含外部 mock 的专用分支或 opt-in registry。
历史 descriptor、applier、原始 archive 和独立 CLI 已物理迁入
[独立客户端](../hermes/client/README.md)，不再从产品构建/发布。
旧 credentials、engine 标识和安装元数据仍兼容读取；产品卸载器拒绝外部历史 target，
不猜测、修改或删除其 Home。独立 mock 不进入产品 compose。

## 无任务的开发机器接入

正常入口为下载 OC → 在这里启动或连接已有 OC → 把所选 OC `/setup` 的指令交给本机 Agent。
桌面不发现、不安装 Agent，也不请求 Agent 的设备凭据。Agent 执行一次入口：

```sh
oc enroll --agent claude
# 浏览器批准后，Agent 在同一个流程中继续；重试也使用同一命令：
oc enroll --agent claude --code <browser-code>
```

支持 `claude`、`codex`、`pi`、`copilot`、`mcp`。第一次尚无 Client 时，公开 POSIX 下载入口可转交
`bash -s -- enroll --agent claude`。Windows 已安装 facade 使用
`oc.cmd enroll ...` 或 `oc.ps1 enroll ...`，参数、浏览器继续和 partial 语义相同。
`bootstrap`、`join` 是保留的底层兼容入口。旧指令里的 `--mcp-only` 仍被接受且不起作用；
已退役的 `--managed`/`--confirmed` 返回 `managed-enrollment-retired`，不产生任何安装副作用。

入口复用设备 PKCE 授权、Client 安装、按 Hand 的凭据与 owned-file adapter 事务，保留既有
targets、credential index 与非 OC MCP 配置。追加 Agent 不重新创建 Machine。
签发结果不明确时保留私有 journal 并停止，不盲目轮换凭据。
一次性验证码兑换之后若本地安装中断，重复同一命令会从私有 journal 继续，不需要第二次浏览器授权。

接入完成后，Agent 按 `/api/setup` 的 `dispatch` 段自己设置唤醒方式，调用
`work/claim/register-agent`，再让一个新会话调用一次 `work/claim/next-task`。
Agent 自己的定时任务属于 Agent；OC 只记录，不运行、不触发。

#### 安装器与所选 OC 的集成合同

匿名 `/api/setup` 使用 Distribution 的 `distribution/bundle/setup.py` 公共 generator，
返回 `schema_version=oc.agent-setup/2`。generator 只引用 Distribution/adapter 数据，
不导入桌面或业务模块。默认软件 unavailable；只有支持 enroll 的 Client 发布已批准并真实可取时
才标为 available。

同一合同投影 `capability_tiers`、`entry_targets` 与 `dispatch`。前两者来自
`hands/adapters/entrypoints.json`：只做 MCP 的 `connected`，以及另有 OC → Provider 提醒的
`notified`。两档都不受 OC 控制。WorkBuddy、千问办公、Grok/Grok Bot、百度搭子按这两档接入。
供应商通知实现位于可删除的 `integrations/agent_adapters/`，默认 Distribution 与产品镜像不
携带其 secret 或代码依赖。

stdout 输出 `oc.agent-enrollment/1` 的 stage 事件及最终 DTO：
`status` 为 `ready|partial|waiting-approval|error`，`stage` 为 `bootstrap|mcp|complete`，
另有 `mcp`、`next`、`retry_command` 与 `retryable`。`next` 指向 `work/claim` 与 `/api/setup#dispatch`。
非交互浏览器批准输出 `continue_command`；不把私有 PKCE verifier/凭据写进结果或回执。
退出码 ready 为 0，waiting-approval 为 75，partial/error 为非零。回执在
`~/.oc/client/receipts/enrollment/`，不是新的业务 authority。

Pi/Copilot/通用宿主没有可靠的宿主原生 MCP 配置 writer，输出 transport-verified 与明确的
external-registration-required；Agent 按 `mcp.registration_path` 的标准 stdio 声明完成宿主注册。
Pi/Copilot 复用服务器既有 `mcp` credential kind，但拥有独立 Hand label/credential/proxy subject；
Copilot 首次设备批准也使用既有 generic-MCP grant，不新增授权种类。

不要求 Project、Task、Runner；Machine 使用设备授权已经获准的 identity。
需要登记某个项目目录时，在该目录运行 `oc workspace observe`；它只登记 Workspace，不启动 Agent。

聚焦验证命令（POSIX Python 3.12；测试自有 scratch 在 `distribution/.gen/`）：
`TMPDIR="$PWD/distribution/.gen" python3.12 -B -m unittest distribution.tests.selftest_agent_enrollment
distribution.tests.selftest_agent_adapters`。
Windows facade：`powershell.exe -NoProfile -File distribution\tests\selftest_enrollment_windows.ps1`。
前者含实际 Client bundle 构建/owned-ledger 安装/重复 noop，并确保普通 Client 不含
`desktop/*` 或 native-only `product_rpc.py`。这不是发布二进制或生产验收。
Windows 上的 Claude、Codex 和其他 stdio MCP Agent 由公开 setup 指南自动使用已有 WSL 安装同一个
Client；Windows facade 只负责把 `wsl.exe → oc mcp proxy` 写成宿主所需的配置，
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
Claude/Codex 凭据以及原有 adapter mode。重复执行不会重新签发有效凭据；
进程中断后可从私有 journal 恢复。若签发结果不明确，命令停止而非静默轮换凭据。

命令输出不含密钥的 `oc.host-mcp-registration/1` 声明。VS Code/Copilot 将其 transport
映射为用户级 MCP 配置的 `servers.oc-app`（VS Code 格式）；不要把 token 放进配置。
Windows 的 stdio 命令使用 `wsl.exe -d Ubuntu --exec`，再启动 WSL 中的 OC Client，
参数为 `mcp proxy --hand mcp`；发行版名称以本机实际安装为准。
注册后必须验证 initialize、tools/list 和一个只读调用，不能只验证声明文件存在。

### Agent 种类目录

Agent 种类统一声明于 `hands/adapters/agents.json`（`oc.agent-adapters/2`），Client 与 Team 消费
同一目录。每行只有身份与能力：id、名称、别名、可执行文件名、Team 兼容 id、支持的装备类型和说明。
目录没有启动、续接或托管合同。

发布桥接修改时须重建并发布 Client bundle；客户端 `oc sync` 才能取得修复。
未发布前的本机验证可将标准 bundle 安装到独立 lib 根及独立安装账本，在 MCP 启动进程
设置 `OC_CLIENT_LIB_ROOT` 指向该根；不要修改共享安装文件，也不要对该验证根运行远端 sync。

新建 Project 只能在 Agent 中完成，并且必须同时确认一个目录；默认是 Agent 当前目录，也可改选同机路径。
Agent 取得 binding ticket 后调用 `oc project apply`，Client 会连续完成锚写入、receipt 回传和 Workspace
登记，首次有效绑定自动成为该 Project 的默认 Workspace。Project 可以继续绑定多个 Workspace，供手动 Session 选择；`/project bind <slug>` 保留给既有 Project 的迁移、恢复与新增运行位置；
`oc workspace observe` 只用于显式刷新新鲜度，不是新建主流程中的人工步骤。无匹配 receipt 的目录仍只会登记为 `observed`。
仅有 Pi、或暂时没有 Claude Code/Codex 的机器也能完成 Client bootstrap；不会伪造 Pi 的 MCP adapter。
直接运行 `pi` / `codex` / `claude` 是正常用法：Agent 经 MCP 领取并提交 Task，OC 不扫描、不接管它的会话。

## 只安装「无法 live 获得的引导物」

| 引导物 | 为什么必须静态 |
| --- | --- |
| MCP server 注册(`.mcp.json` / Codex registry / 通用注册描述) | Hand 经 Client bridge 无环境变量地连 oc_app |
| Claude plugin 清单 | Claude Code 从 skills-dir 发现 MCP 声明所需 |

agent 接口内容(profiles、commands、skills、operation filter、披露)**全部 live**,不再进包。

## 目录

```text
cli/         curl bootstrap 与 Agent/hook 调用的 Client primitives
client/      Connection/credential/managed-unit state、enrollment、Project Binding/Adoption
targets/     CC/Codex 引导描述符:mcp_registration · lifecycle · project_context · install/uninstall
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
