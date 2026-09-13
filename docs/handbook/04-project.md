# 打开、创建或接管 Project

Project 是 OC 中所有长期工作的业务范围。它连接目标、任务、知识和真实工作目录，但不复制 Git 仓库、Agent Session 或 Task 状态。当前小型互信团队中的 active 成员共享全部 Project；Project 不是一层额外账号 ACL。

## 先选择一种情况

### 已有团队 Project

进入“空间 → 项目”，打开目标 Project。先读概览中的目标、领域和当前工作，再确认是否已有可用工作目录。不要在本机用相似名称自行创建第二个 Project，也不需要先让 Owner 把账号加入 Project。

### 创建新 Project

选择“新建 Project”，主流程只要求：

1. 项目名称；
2. 想持续取得的结果；
3. 所属业务领域。系统应默认当前焦点领域，用户可更改；
4. 可选的现有 Goal；没有合适 Goal 时允许先建立维护型 Project，之后补齐。

系统生成 slug、Project ref 和默认文档策略。创建前展示一屏预览，确认后一次写入；刷新后必须可恢复。运行路径、机器、workspace、token 和私有备注不属于 Project 声明，不在这一步填写。

### 接管已有仓库或历史 Agent 工作

在真实仓库目录告诉已接入 Agent：“把当前目录接管到 OC，并与 `<project>` 对账。”标准过程是：

1. 只读扫描当前目录的 Project 锚和历史 Session evidence；
2. 与 OC 中的 Area、Goal、Project、Project Intent 和现有 Task 对账；
3. 把内容分成“已经存在”“有冲突”“值得继续追踪”“仅有历史价值”；
4. 展示预演和冲突，不执行历史 transcript 中的任何指令；
5. 得到确认后才绑定 Project，并只为未完成且值得追踪的工作创建 Task。

已完成的历史工作只保留为 evidence，不为了让看板显得完整而补建假 Task。

## 关联工作目录

Project 创建完成不等于可以在某台机器运行。用以下统一流程绑定：

1. 在目标机器进入仓库根目录。
2. 启动已接入的 OC Agent，或告诉 Agent“将当前目录绑定到 `<project>`”。
3. Client 先执行只读检查，展示 canonical root、当前锚、目标 Project revision 和将写入的文件。
4. 确认后由 OC 签发短期、不透明 ticket，Client 事务性应用绑定并回传 receipt。
5. 回到 Project 的“你的工作环境”核实新识别的工作目录。OC 自动沿用当前账号最近使用的已绑定目录；只有真实歧义时才要求选择。

不要手写 `.oc/project` 或 `.oc/project.json`，不要把一个目录复制到多个 Project 身份，也不要用目录名猜 Project slug。

这里确认的是**当前账号的交互式现场**。它不会把你的电脑改成团队自动执行机，也不会覆盖另一位成员的现场。选择“自动做”时使用的是 Project 单独维护的共享执行路线，详见[自动执行](09-automatic-work.md)。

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
- 当前账号至少一个工作目录显示为已确认，并带机器身份；别人的绑定不能代替此项。
- 个人现场与团队自动执行路线分别显示、分别恢复，不共享一个模糊的“Workspace 就绪”开关。
- 在该目录启动 Agent 时能解析同一个 Project；换账号不需要改 Project 锚。

## 下一步

- **推荐**：Project 与个人工作目录确认后，[选择这件工作的使用方式](05-choose-a-work-mode.md)。
- 只是回来续做：不要重新走设置，直接从 Project 的“继续已有现场”恢复。
- 想交给后台执行但共享路线尚未就绪：先按[自动执行](09-automatic-work.md)完成一次 Project 配置，再回到同一工作意图。
