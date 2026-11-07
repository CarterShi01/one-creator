# 诊断、恢复与安全退出

先判断哪一层不成立，再在原对象上恢复。不要用重装、重建 Project、重复建 Task 或新开 Session 掩盖可恢复故障。

## 四步诊断法

1. **身份**：右上角账号是否正确，是否仍有目标 Project 权限；
2. **业务对象**：Project、Task、revision、控制模式是否仍是预期；
3. **运行路线**：机器在线、Agent 可用、Workspace confirmed、默认 Agent/worker ready；
4. **外部 authority**：Kanboard、Prefect、Omnigent、当前 Agent、Notebook 或 Storage 是否可达。

从最外层第一个不成立的事实开始处理。页面应区分 empty、unknown、unavailable 和 failure；“没有数据”不是它们的通用翻译。

## 常见恢复路径

### 无法登录或会话失效

保留当前 URL，重新登录。深链应恢复原页面。若账号被停用或全部会话被撤销，联系 Owner；不要清除浏览器数据来绕过服务端裁决。

### 机器离线或 Agent 不可用

打开“系统 → 接入与权限 → 机器与 Agent”，选择目标机器的“诊断”。根据 binary missing、needs auth、version too low 或连接失败分别处理。Agent 厂商登录只在目标机器完成。

### MCP 已连接但没有收到提醒

先核对目标是否支持 `notified`。Grok 等 `connected` 目标不会被 OC 主动联系；千问办公即使配置企业 Hook，也要等下一次 Session 或用户提示。目标支持通知时，再检查是否完成单独的供应商授权、通知 route 是否属于当前 principal，以及测试 Message 是否达到最低优先级。不要重新授权 MCP 来掩盖通知侧故障，原 Message 仍可通过 MCP 或“今天”读取。

### 收到提醒但无法恢复 Session

`notified` 不包含 Session 控制。WorkBuddy、Grok Bot 和百度搭子收到提醒后应回到 OC MCP 读取 Message，而不是出现在“机器与 Agent”的受管 Session 列表。只有明确启用 `managed` 的 Claude Code、Codex、Pi 或 Copilot 才检查 Host、受控启动入口和 Session ref。

### Project 找不到 Workspace

在真实仓库根目录重新启动 OC Agent，让 Client 报告当前 Project 和绑定 receipt，并刷新 Workspace 观察。绑定已撤销时由 Agent 重新走显式绑定；固定路由不会在 Cockpit 中靠手填绝对路径恢复。

### Session 暂不可达

在运行中心用原 Session ref 重试。Provider 不可达不代表 Session 已删除；不要立即创建替代 Session。若确认已经 terminal，有 Task 时从原 Task 创建新现场；直接 Project 现场则回到原 Project 重新开始。

### Resident 转工作预览丢失

回到原 Resident Conversation，选择“转为 Project 工作”，重新选择目标 Project。Conversation 是讨论来源；短期浏览器 handoff 只帮助恢复字段，不是唯一 authority。重新进入预览不得创建第二个 Conversation、占位 Task 或重复业务写入。

### 自动 Task 卡住

打开 Attempt，先读 outcome reason：

- waiting human：回答或人工接管；
- Provider/网络失败：恢复依赖后选择重新执行；
- acceptance failed：修正 Task/材料或显式接管，不直接标 done；
- policy changed：重新确认 Workspace/Agent 后创建新 Attempt。

旧 Attempt 和 Session 保留证据，不覆写。

### 写入冲突

CAS/revision 冲突表示对象已被其他会话修改。回读最新状态，重新展示差异并让用户决定；不要自动覆盖或无限重试。

### 页面来源不可达

一个路由失败不应阻塞应用壳和其他路由。使用页面“重试/重新读取”；健康页刷新只读已有 receipt，不会悄悄运行 doctor。需要主动诊断时进入连接诊断或由运维运行明确的检查。

## 安全退出与撤销

| 情况 | 动作 | 不会删除什么 |
| --- | --- | --- |
| 退出当前浏览器 | 顶栏退出 | Project、Task、Session 历史 |
| 离开一台机器 | Agent 中预览 `/oc leave` 后确认 | 远端仓库和 OC 业务对象 |
| 撤销 Agent MCP | 对应 OAuth/程序访问台账撤销 | 账号、Project 和业务成果 |
| 撤销 Agent 通知 | 撤销供应商授权或通知 route | Agent 的 MCP 连接和 OC Message |
| 停用成员 | Owner 停用并撤销会话 | 业务审计和已有成果 |
| 结束 Session | 运行中心结束现场 | Task Context 和 Provider 历史引用 |

## 报告问题时带什么

提供：发生时间、账号 ID（不含凭据）、Project、Task/Session/Attempt ref、页面 URL、可见错误和你期望的结果。不要发送 Cookie、Authorization、密码、邀请码、token、完整 transcript 或未经脱敏的 Provider 原文。

## 完成标准

- 恢复沿用原 Project/Task/Session identity，不制造重复对象。
- 失败原因与下一步属于同一个页面上下文。
- 敏感凭据不进入日志、截图、Git 或聊天。
- 恢复后通过刷新再次验证最终事实。

## 下一步

- **推荐**：恢复成功后返回触发故障的原 Project、Task、Session 或 Attempt，并从原位置继续；不要从首页另建替代对象。
- 身份仍不成立：回到[账号与登录恢复](01-account.md)。机器/Agent 仍不成立：回到[机器接入](02-connect-machine.md)。
- 恢复后已经没有待处理事项：回到[“今天”](06-daily-loop.md)。
