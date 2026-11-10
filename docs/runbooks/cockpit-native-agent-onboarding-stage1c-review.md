# 阶段 1C：原生 Agent 一句话接入与单账号授权

日期：2026-09-05。分支：`codex/cockpit-two-workflow-integration`。

## 用户合同

开发机已经安装并登录 Pi、Codex 或 Claude 后，用户只需在原生 Agent 中发送：

```text
请按照 https://oc.enjoyapier.cloud/setup 把当前 Agent 和这台机器接入 OC。
```

Agent 从稳定公开页读取对应命令。实际安装仍使用原有 `curl | bash` 分发入口；新增参数只负责声明
Agent 类型并连接 OC 运行面。终端显示一个短码和浏览器地址，用户在浏览器复用已有 OC 登录并点击一次
“允许接入”。OC 密码、账号 session 和本机长期凭据都不进入 Agent 对话。

Windows 上的 Claude、Codex 与其他 stdio MCP Agent 使用同一句提示。公开页会让当前 Agent 自动执行
PowerShell facade；facade 在已有 WSL 中安装 OC Client，并在 Windows 宿主侧注册或输出
`wsl.exe → oc mcp proxy`。Windows、macOS 与 Linux 共用 Client、设备身份、Hand 凭据和 MCP bridge；
PowerShell 只承担宿主 adapter。
首次接入不以 Session 为完成门，后续运行能力仍由同一 Client 提供，用户不需要手动进入 WSL。

安装后用户继续直接运行原生 Agent；OC 不扫描、追认或接管已经存在的进程。本步因此没有伪造“发现了当前对话”。

> 2026-11-10 更新：`oc agent`、`oc connect` 与 `oc enroll --managed` 已删除（ADR 0154）。当前接入命令是
> `oc enroll --agent claude|codex|pi|copilot|mcp`，只配置 MCP；Agent 之后经 `work/claim` 领取 Task，
> 唤醒方式见 `/api/setup` 的 `dispatch` 段。

## 身份和三个业务维度

- **账号**：Founder 仍通过既有 Account 模块创建成员、发一次性邀请；成员自行设置密码。Cockpit 登录、
  设备批准与后续 OC 使用均是同一个账号。
- **Machine**：CLI 首次生成稳定的本机引用，以后重复接入复用；浏览器明确显示机器名。
- **Agent**：接入接受 `pi`、`codex`、`claude` 和中立的 `mcp`；前三者可进入受管 Session，`mcp`
  只表示任意标准 MCP 宿主。类型由当前 Agent 显式选择，不做后台进程扫描。
- **Project**：仅从当前 Git 根目录给出项目建议，接入不依赖 Project，也不会自动创建或绑定。
- **Task**：不是本步前提；手动开发现场仍可完全没有 Task。

设备授权请求十分钟失效。服务端只落盘高熵 device code 的 SHA-256，不落明文；批准后只能交换一次。
浏览器只能读取机器、Agent、项目建议和短码，永远拿不到本机 credential。匿名公网只开放“发起”和
“轮询”两个精确端点；查看和批准必须持有现有 Account session。

## 传统安装兼容

- `curl -fsSL https://mcp.enjoyapier.cloud/oc | bash` 继续安装同一个 `oc`，随后进入浏览器授权。
- `oc bootstrap --agent <name> --runtime <url>` 可用于已经安装的机器。
- `OC_ACCOUNT_TOKEN` 仅作为受控 operator/test 覆盖；普通用户始终走浏览器设备授权，不在 Agent
  对话或环境变量中输入人类登录凭据。
- `oc sync`、`oc doctor` 和旧的内部兼容入口不变。

## 架构归属

安装命令的事实源在 `DistributionApplication.setup_guide()`，Cockpit 只负责登录后的人工确认页面。
这避免把安装协议放进 `cockpit/contract/`。本步没有修改 Contexture 仓库、vendor Contexture、
Contexture Role/Skill/Tool 声明，也没有修改 `cockpit/contract/`。

代码影响范围：

| 目录 | 影响 |
| --- | --- |
| `distribution/cli/oc` | 管道安装参数透传、设备授权、机器身份、Agent 与可选项目建议 |
| `oc_app/modules/account/` | 短码授权账本、批准和一次性交换；签发本机 client credential |
| `oc_app/modules/distribution/` | `/setup` 的 Agent 可读说明与浏览器跳转脚本 |
| `oc_app/http_api/`、`oc_app/bootstrap/` | Account/Distribution HTTP 路由和依赖装配 |
| `storage/core/layout.yaml` | Account 权威的短时设备授权账本 |
| `cockpit/gateway/` | 只匿名转发精确的 setup/start/poll 路径 |
| `cockpit/panel/` | 用现有 Account cookie 代理查看/批准，不返回 credential |
| `cockpit/web-next/src/app/setup/` | 无码说明页、有码单次确认页、登录复用及响应式样式 |
| `cockpit/operations/` | `oc.enjoyapier.cloud/setup` 到 Distribution 的稳定反代 |
| `ops/compose/`、`oc_app/runtime/compose.yaml` | 公开安装、批准页和运行面 URL 配置 |
| `oc_app/tests/`、`distribution/tests/`、Gateway smoke | 状态机、HTTP、分发和端到端 CLI 回归 |

没有修改 Project、Task、Team、Memory、Prefect、Omnigent 会话协议、连接历史页或导航结构。

## 本地验证

- Distribution facade：公开 setup、动态跳转、launcher、release 和权限合同通过。
- Account 设备授权：明文不落盘、批准、跨账号保护和一次性交换通过。
- Account HTTP：匿名 start/poll、登录后 inspect/approve、签发后 client capability 通过。
- Distribution 真实 bootstrap：隔离 HOME 中完成管道安装、并发浏览器批准、本机凭据安装和 Agent MCP
  流程；Agent 侧没有账号 session 文件。
- Gateway build/smoke：48 过、0 败；Panel build/test：8 过、0 败。
- Cockpit Next lint、架构边界、CSS token 和 production build 通过。
- Playwright CLI 用真实本地 Account/Panel/Next 完成登录、核对新加坡二号机 + Pi +
  `algorithm_practice`、点击允许和成功页；桌面及 390×844 手机布局无控制台错误。
- `git diff --check` 与 `bash -n distribution/cli/oc` 通过。

全量 Agent interface gate 的 Golden Journeys、domain layout 和 OC App architecture 均通过；末尾既有
`oc-app-contracts` 基线仍因 Account permission-catalog 及 Team acquisition/learning 声明清单缺项失败。
这些不是本步新增的 REST 设备授权工具，本步没有改 Contexture 声明来掩盖该基线问题。

## 部署与用户 Review

部署状态和双机实测结果将在同一小步发布后补录。顺序固定为：核心 OC App → 北京 Gateway/Panel/Next
及 Nginx → 公网 setup/匿名边界 smoke → 新加坡二号机 `algorithm_practice` → 北京机。用户 review
通过前不推送远端 `master`，也不进入 Task 自动消费下一步。
