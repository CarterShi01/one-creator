# 下一版发布说明（草稿）

状态：未发布。内容来自「数据 + 动作」两轮精简（第一轮 [ADR 0167](../adr/0167-data-and-actions-are-the-one-abstraction.md)，
第二轮 [ADR 0168](../adr/0168-agents-connect-by-oauth-and-oc-calls-no-model.md)）与之后的模块收拢
（[ADR 0169](../adr/0169-modules-follow-the-entries-ten-modules-six-mcp-roots.md)）；三批一起在测试机上验证后再发布。

## 你会看到的变化

- **四个资源页一个样子**：Agent、项目、工作、团队顶部是功能区。带青色圆点的按钮只复制一句话交给 Agent；
  其他按钮由页面直接执行。右栏是 Review（等你决定的）和 Activity（谁改了什么）。
- **Agent**：每个 Agent 显示它的名字，可以单独「改名」「断开」；断开只影响这一个 Agent。
  「程序访问」并进了 Agent › 接入新 Agent 的「已允许」，页面不再签发程序凭据，Agent 一律经 OAuth 接入。
  Agent 的自述出现在 系统 › 文件 的 `agents/` 里，每次更新都有历史版本。
- **项目**：「新建一页」不再覆盖同名页；建目录、移动、回收只在「笔记」「资料」下；回收进空间历史，可以恢复；
  页面上可以暂停和继续项目。
- **工作**：状态词全站一套：待办、可以开始、进行中、卡住、完成、已归档；卡住的手动任务可以直接完成；
  补充说明写明是哪个 Agent 代写的；成员版本过旧时出现「换到当前版本」。「工作 › 项目自动化」页删除，
  项目的自动化说明在项目页 `resources/automation.md` 编辑。
- **团队**：成员分「内置」「我沉淀的」「培养中」；成员上可以「给它沉淀能力」；成员的 Activity 列出改过它的草案。
  团队只放领域专家：四个内置成员 `team-consult`、`team-discuss`、`project-learner`、`personal-assistant` 移出团队。要讨论一个问题，用团队页的
  新按钮「组织讨论」；要看一遍全部项目，用项目目录的新按钮「组合审查」；个人助理的做法在 Agent 打开 `automation` 时能看到。
  如果你改过这几位成员（例如给 `team-consult` 加过能力），升级后它作为「我沉淀的」成员保留。
- **系统**：只剩 文件、设置、诊断 三项，地址改为 `v=system`，旧地址自动跳转。信息集成、基础设施、外部工具三页删除。
- **安全**：退出登录后这次会话的令牌立即失效（Agent 不受影响）；匿名的 `/admission` 删除；
  移除托管电脑时它的凭据确实被吊销（服务端兼容旧客户端的调用写法）。
- **OC 不调用模型**：信息事件的「材料抽取」（`enrich`）删除。
- **Agent 看到的 OC 更简单**：OC 给 Agent 的入口从十个变成六个：Agent、项目、工作、团队、自动化、账号。
  会话归档的工具在 `agent` 下；团队管理的工具直接在 `team` 下；消息、中控、外部事件、定时上报都在 `automation` 下
  （`automation/inbox`、`automation/router`、`automation/sources`、`automation/reports`）。
  页面、按钮和网页地址都不变。被指定为中控的 Agent 能看到的范围也不变。

## 升级前后

- 升级会依次执行删除迁移 `retired.drop.v2` 至 `v9`，以及 `account.v6`（会话撤销表）、`project.v3`（改写项目旧字段，行数不变）。
  被删功能的数据不迁移。桌面客户端升级时核对的持久表一张没删、行数不减。
- 服务端和客户端一起升级。旧客户端连新服务端时，程序访问、信息集成、基础设施、外部工具、外部 Agent 等已删页面会读取失败；
  新客户端连旧服务端时功能区只有交给 Agent 的按钮。
- 已经发出的启动器地址 `/oc-codex.ps1`、`/oc-mcp.ps1` 会跳转到 `oc.ps1?agent=…`，旧启动器仍能更新。
- 模块收拢这一批不加迁移、不删表、不删行；网页地址与接口都保留（Agent 会话另加了 `/v1/agent/*`，旧的 `/v1/reconciliation/*` 照旧可用）。
  唯一删除的接口是没有页面在用的 `POST /v1/receipts`（Agent 不能再自报回执，回执由 OC 自己写）。
- 团队里你批准过的改动在升级后都在；改名搬家的工具保留原来的身份，从它们绑出的工具照常可用。
  如果你曾从已经删除的「写回执」工具（`audit/append`）绑出过自己的工具，团队的核心升级会被拒绝并报出这个工具，数据不受影响；
  删除那个工具后再升级。
- **Hermes 必须和 OC 一起升级。** 只升级 OC 时，旧 Hermes 的常驻上报会失败（报「Resident root not uniquely disclosed」），
  自动化 › 定时 页不再有新内容；信息实例也会找不到原来的工具。
- 已经签发给 Agent、在权限范围里写了旧入口名（`information`、`resident`、`reconciliation`、`team/ops`）的凭据不需要重新签发：
  OC 把旧名对应到新位置；写了 `audit` 的部分被忽略。
- 自己装了 Agent 唤醒插件（`OC_AGENT_NOTIFICATION_PLUGIN`）的，插件里旧的 import 路径 `oc_app.modules.notifications` 仍然可用，
  新路径是 `oc_app.modules.automation.delivery.api`。

## 需要你手工清理

升级不会替你删除下面两样，需要时手工处理：

1. **团队「例行任务」留下的定时条目**：更早的版本可能在主机上写过运行 `python -m skillopt_sleep` 的定时条目。
   Linux/macOS 用 `crontab -l` 查找并删除这一行；Windows 在「任务计划程序」里删除对应任务。
2. **Claude Code 的遥测设置**：如果曾按旧说明在 Agent 所在机器上设置过把遥测发到 OC 4318 端口的 `OTEL_*` 环境变量，
   OC 已不再接收，请删掉这些环境变量。
