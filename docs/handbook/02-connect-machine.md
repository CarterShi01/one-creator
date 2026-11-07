# 接入 Agent 和机器

所有 Agent 都先通过 MCP 连接 OC。是否还能接收 OC 主动提醒、是否允许 OC 管理 Session，是两次独立升级；连接 MCP 本身不等于接管机器或会话。

## 用一句引导语开始

前提是目标产品已经安装并完成它自己的厂商登录。OC 不安装 Agent，也不接触模型账号。

1. 打开“系统 → 接入与权限”，选择“＋ 接入 Agent”。
2. 复制页面中的完整引导语，发给准备接入的 Agent。
3. Agent 读取这一个 OC 的 `/api/setup` 合同，核对 OC 地址，识别自己的产品和可用档位。
4. Agent 先配置 OC MCP，并引导你在浏览器完成 OC OAuth 或设备授权。
5. 只有目标支持通知且你同意额外的 OC → Provider 权限时，才继续通知授权。
6. 只有本机代码 Agent 支持 Session Adapter 且你明确同意后台执行时，才安装或启用 Provider Host。
7. 完成后，Agent 分别报告 MCP、通知、Session 管控三项真实状态。部分成功必须显示为部分成功，可以从同一流程安全重试。

不要从旧文档复制固定命令、token 或 OC 地址。安装合同暂不可用时停止，不根据聊天记忆猜测配置。

## 三档能力

| 档位 | 你能做什么 | OC 能否主动联系 Agent | OC 能否管理 Session |
| --- | --- | ---: | ---: |
| `connected` | Agent 主动读取和回写 OC | 否 | 否 |
| `notified` | 在 `connected` 基础上接收 OC Message 提醒或 trigger | 是 | 否 |
| `managed` | 在前两档基础上创建、恢复或中断声明的 Agent Session | 是 | 是，仅限声明的 Session |

档位只能逐级增加。MCP 已连接、桌面应用在线、webhook 返回成功或存在聊天历史，都不能证明 Session 已受管。

表中的 `notified` 是产品可用上限。当前 OC 实例还必须安装相应的可选通知 Adapter，并完成用户或管理员授权；任一条件缺失时，实际状态保持 `connected`。

## 当前产品分流

| 产品 | 默认接入 | 可用上限 | 用户应预期什么 |
| --- | --- | --- | --- |
| WorkBuddy | `notified` | `notified` | MCP 之外可向 PC 本地助理发送 OC Message 提醒；不接管本地会话 |
| 千问办公 | `connected` | 条件式 `notified` | 企业 Hook 只会在下一次 Session 开始或用户发送提示时注入提醒，不会立即唤醒 |
| Grok | `connected` | `connected` | 由 Grok 主动使用 OC MCP；没有反向会话控制 |
| Grok Bot | `notified` | `notified` | OC 可触发已授权 Automation；启动成功不等于工作完成 |
| 百度搭子 | `notified` | `notified` | OC 可向预先声明的专用 Session 发送 Message 提醒；当前不拥有该 Session 生命周期 |
| Claude Code、Codex、Pi、Copilot | `connected`，可选受管执行 | `managed` | MCP 可单独使用；只有你明确同意后才安装 Host 并使用受控启动入口 |

Muse 不在当前支持范围内。产品企业策略可能禁止用户自行添加 MCP 或通知权限；此时 Agent 应给出管理员需要完成的步骤，不得报告已经连接。

## MCP 授权

办公 Agent 或普通 MCP 客户端在自己的设置中添加所选 OC 的 `/mcp`。客户端会发现 OC OAuth，打开浏览器请求当前账号授权。你应核对：

- 地址属于自己选择的 OC；
- 登录账号正确；
- scope 是 OC MCP 访问，而不是模型账号或供应商 secret；
- 当前产品配置中没有复制长期 Authorization token。

授权后通常需要新建一个 Agent Session 才能看到 `oc-app`。可让 Agent 读取一个自己有权访问的 Project 或 Message，验证 MCP，而不是只看“配置已保存”。

## 通知授权

`notified` 是第二项独立授权。它允许 OC 把最小提醒发送给指定 Provider，但提醒只包含可去重的通知 ID、OC Message 引用和“通过 MCP 读取”的指引，不携带 Project 正文、模型密钥或供应商会话内容。

收到提醒后的固定流程是：

1. Agent 使用已经连接的 OC MCP 读取 Message；
2. Agent 展示当前事实和需要采取的动作；
3. 用户或 Agent 完成动作后，通过 MCP 标记已读、稍后处理或确认；
4. OC 以 Message disposition 和业务对象状态判断结果，不以 Provider 的 HTTP 成功判断完成。

WorkBuddy、Grok Bot 和百度搭子可以主动收到提醒。千问办公只有部署并授权企业 Hook bridge 后才进入条件式 `notified`，且要等下一次活动；未部署时保持 `connected`。

## 受管机器和 Session

Claude Code、Codex、Pi 或 Copilot 需要 OC 创建和恢复工作现场时，再明确同意受管执行：

1. Agent 安装或更新 OC Client，并发起设备授权；
2. 浏览器显示目标机器、Agent 和请求范围；
3. 确认后，把一次性验证码交回发起请求的同一 Agent；
4. Agent 只有在得到单独同意后才能启用 Provider Host；
5. 新建受控 Agent Session，核对“机器与 Agent”中的在线状态和最近检查时间。

macOS Codex 桌面应用使用共享的用户级 Codex MCP 配置；Windows Claude VS Code 扩展使用已有 WSL。用户不需要手动进入 WSL。原生 IDE 或 CLI 中随手新建的日常对话不会自动变成受管 Session；需要受管时使用 OC 声明的启动入口。

## 完成标准

| 目标档位 | 可观察结果 |
| --- | --- |
| `connected` | 新 Agent Session 能通过 MCP 读取当前账号有权访问的 OC 对象 |
| `notified` | 测试 Message 能到达目标产品；Agent 随后通过 MCP 读取同一 Message 引用 |
| `managed` | “机器与 Agent”显示目标机器在线、Agent 可用，并能创建和恢复声明的 Session |

连接成功不代表已经有 Project。办公 Agent 可以直接参与已有 Project；需要代码 Workspace 时，在受管机器的真实仓库根目录启动代码 Agent，再预览并确认 Project 绑定。

## 无法由 Agent 自动完成时

目标产品不允许自行修改 MCP、企业管理员尚未开放 Connector，或者当前没有可用 Agent 时，展开设置页的“其他安装方式”：

1. 使用页面针对当前产品给出的模板或管理员步骤；
2. 只在目标支持本机 Client 时执行页面实时提供的 bootstrap；
3. 无浏览器主机在另一台已登录 Cockpit 的设备上完成批准；
4. 完成后仍按三项状态验收，不以“已复制配置”代替真实调用。

不要为了接入普通 Agent 手动签发宽泛“程序访问”；程序凭据用于明确的机器人或服务，不会自动产生机器、通知或 Session readiness。

## 撤销和更换

- 撤销 MCP：Agent 不能再读取 OC，但不会删除 Project、Task 或 Message。
- 撤销通知：OC 停止联系该 Provider，Agent 原有 MCP 可继续使用。
- 撤销机器：该机器不能再代表账号执行，历史 Session 引用和业务成果保留。
- 更换电脑：按新机器重新授权，不复制旧机器 credential 文件。

## 下一步

- **推荐**：加入现有工作时，继续[打开 Project](04-project.md)。
- 需要真实仓库时，在支持 `managed` 的代码 Agent 上继续[关联工作目录](04-project.md)。
- 只想在办公 Agent 中讨论、处理提醒或安排工作，继续[使用外部 Agent 与自动化](10-agent-and-automation.md)。
- 任一状态与预期不符时，按[诊断与恢复](13-recovery.md)从 MCP、通知、Session 三项分别检查。
