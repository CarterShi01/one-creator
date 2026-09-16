# 打开、创建或接管 Project

Project 是 OC 中所有长期工作的业务范围。它连接目标、任务、知识和真实工作目录，但不复制 Git 仓库、Agent Session 或 Task 状态。当前小型互信团队中的 active 成员共享全部 Project；Project 不是一层额外账号 ACL。

## 先选择一种情况

### 已有团队 Project

进入“空间 → 项目”，打开目标 Project。先读概览中的目标、领域和当前工作，再确认是否已有可用工作目录。不要在本机用相似名称自行创建第二个 Project，也不需要先让 Owner 把账号加入 Project。

### 创建新 Project

在目标机器打开准备工作的目录，然后告诉已接入的 Agent“创建一个 Project”。Agent 默认使用当前目录，也可以在确认前改选同一机器上的其他目录。主流程只要求：

1. 项目名称；
2. 想持续取得的结果；
3. 所属业务领域。系统应默认当前焦点领域，用户可更改；
4. 可选的现有 Goal；没有合适 Goal 时允许先建立维护型 Project，之后补齐；
5. 绑定目录，默认就是 Agent 当前目录。

Agent 生成 slug、Project ref 和默认文档策略，并用本机 Client 检查目录身份。创建前只展示一屏预览；一次确认后完成 Project 提交、首个目录绑定、Workspace 登记和默认自动化路由。绝对路径只留在受权的 Workspace 记录中，不进入 Project 声明；token 和私有备注也不会写入声明。

Cockpit 不提供 Project 创建表单。它列出已有 Project；开始现场时，再列出这个 Project 由 Agent 绑定且当前可用的 Workspace。

### 接管已有仓库或历史 Agent 工作

在真实仓库目录告诉已接入 Agent：“把当前目录接管到 OC，并与 `<project>` 对账。”标准过程是：

1. 只读扫描当前目录的 Project 锚和历史 Session evidence；
2. 与 OC 中的 Area、Goal、Project、Project Intent 和现有 Task 对账；
3. 把内容分成“已经存在”“有冲突”“值得继续追踪”“仅有历史价值”；
4. 展示预演和冲突，不执行历史 transcript 中的任何指令；
5. 得到确认后才绑定 Project，并只为未完成且值得追踪的工作创建 Task。

已完成的历史工作只保留为 evidence，不为了让看板显得完整而补建假 Task。

## 既有 Project 的目录维护

新建 Project 已在创建时完成目录绑定。以下流程只用于接管旧 Project、恢复撤销的绑定或显式迁移：

1. 在目标机器进入仓库根目录。
2. 启动已接入的 OC Agent，或告诉 Agent“将当前目录绑定到 `<project>`”。
3. Client 先执行只读检查，展示 canonical root、当前锚、目标 Project revision 和将写入的文件。
4. 确认后由 OC 签发短期、不透明 ticket，Client 事务性应用绑定并回传 receipt。
5. Client 在同一步登记目录。新增 Workspace 不会静默切换默认自动化路由；手动现场可直接选择任一可用绑定。

不要手写 `.oc/project` 或 `.oc/project.json`，不要把一个目录复制到多个 Project 身份，也不要用目录名猜 Project slug。

一个 Project 可以绑定多个 Workspace。Cockpit 开始新工作时选择 Project、本次使用的可用 Workspace 和 Agent；它只使用 Agent 已完成的绑定，不在浏览器中创建或管理绑定。自动执行使用单独的默认 Workspace 路由，并仍需配置默认 Agent 和启用策略，详见[自动执行](09-automatic-work.md)。

## Project 首页应回答什么

一个可工作的 Project 首页应在一屏内回答：

- 这个 Project 为什么存在，成功是什么；
- 当前领域与 Goal；
- 当前账号在哪台机器上的哪个目录已经确认；
- 正在推进的完整任务、等待你的事项和最近结果；
- “开始工作”“继续已有现场”“配置自动执行”三个下一步。

Intent、Memory、Documents、Knowledge 和 Task DAG 按需进入，不应在首页一次加载全部正文。

## Project 文档策略

每类长期材料只有一个写入位置：

- 与仓库一起评审、发布的工程文档写入 Project Git；
- 不适合进入仓库但属于该 Project 的材料写入 OC 管理的 Project Documents；
- 临时执行上下文写入 Task Context；
- 个人未分类文件写入 Desk，不因为目录名相似就冒充 Project 文档。

## 完成标准

- Project 列表和深链都能稳定恢复该 Project。
- Project 目标、领域和文档策略清楚；组织内访问不依赖一份额外成员清单。
- Project 至少一个工作目录显示为已确认，并带机器身份；没有绑定的草案不会作为已创建 Project 出现在 Cockpit。
- Cockpit 开始新工作选择已有 Project、已绑定 Workspace 与 Agent，不提供目录绑定管理。
- 在该目录启动 Agent 时能解析同一个 Project；换账号不需要改 Project 锚。

## 下一步

- **推荐**：Agent 完成 Project 与目录绑定后，[选择这件工作的使用方式](05-choose-a-work-mode.md)。
- 只是回来续做：不要重新走设置，直接从 Project 的“继续已有现场”恢复。
- 想交给后台执行但共享路线尚未就绪：先按[自动执行](09-automatic-work.md)完成一次 Project 配置，再回到同一工作意图。
