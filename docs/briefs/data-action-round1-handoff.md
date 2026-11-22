# 数据 + 动作：第一轮交接

> 日期：2026-11-22。分支 `feat/data-action-round1`，从 master `e426e5aa6` 拉出，未合入 master，未推送。
> 设计：[由外而内的统一设计](data-action-outside-in-design.md)（开头有「实施后的更正」）。
> 计划：[实施计划](data-action-outside-in-implementation-plan.md)。决策：[ADR 0167](../adr/0167-data-and-actions-are-the-one-abstraction.md)。
> 第二轮：[第二轮待办](data-action-round2-backlog.md)。逐包实施记录：[实施日志](data-action-round1-log.md)。

## 一、结论

第一轮的 S0 至 S7 全部完成，代码在开发机上验证通过。四个资源（Agent、项目、工作、团队）已经换成统一的资源页模板：
顶部功能区由动作登记生成，下方是集合、对象与右栏 Review / Activity。设计稿第八节的删除全部执行，
个别按约束改为保留（见第三节）。

**没有做的验证**：真实 Agent 执行新动作、桌面客户端、已有实例升级、旧客户端与新服务端互通。这些在测试机上做，清单见第五节。

## 二、做了什么

| 阶段 | 提交 | 内容 |
|---|---|---|
| S0 | — | 基线：后端 151 个检查，9 个本来就失败；前端全部通过 |
| S1 D1 | `bcf9225ee` | 删意图图 |
| S1 D2 | `53b6407ed` | 删执行工作区（含 `oc workspace observe` 命令） |
| S1 D3 | `38d2f2ac7` | 删重复的 project-context 路由与 Adoption 残留表 |
| S1 D4 | `acc0e5d88` | 删文档保存规则与「项目 Git」；沉淀固定写入 `projects/<slug>/documents/<genre>/` |
| S1 D5 | `6248b6f22` | 删知识同步的绑定、排程、覆盖记录 |
| S1 D6 | `2866475b2` | 删「Agent › 外部 Agent」页面（后端保留） |
| S1 D7 | `5412ba825` | 删团队能力优化（SkillOpt、评测、演化、例行任务） |
| S1 D8 | `45b5fd47d` | 删团队能力建设流水线与治理页 |
| S1 D9 | `d9365586b` | 删内置成员的外部工具转发（116 个 Tool、7 个绑定、`team/mcp-canary`） |
| S1 D10 | `1506e0e63` | 删团队用量账本、建议集、重复节点、无调用方路由、`work/next`、`agent/overview` 等 |
| 修正 | `585bf618f` | 去掉从 `oc_team_record` 删行的两条迁移（客户端升级检查会回滚） |
| S2 | `12119e284` | 动作登记扩展：方式、分组、说明、`command`、顺序；登记 18 个直接执行的动作 |
| S3 | `969c46aea` | 会话记录、自述、Agent 变更通知、项目暂停/恢复/归档、任务补充说明、团队草案单一批准路径、「培养中」 |
| S4 | `9d5133950` | 新增 14 个交给 Agent 的动作 |
| S5 | `32b37b207` | 前端通用部件：资源页模板、功能区、悬停卡、复制提示条、Review、Activity、命令面板 |
| S6 | `f9ae0bbca` `96106a9c1` `10598394a` `402086629` `e4ce44f47` | 项目、工作、Agent、团队迁到模板，删旧页面 |
| S7 | `6c3d08bda`、本提交 | ADR 0167、设计更正、现行文档、第二轮待办、第一轮之后的骨架、本交接 |

**规模变化**

| | 开始 | 结束 |
|---|---|---|
| Runtime MCP 节点（Role / Skill / Tool） | 440（77 / 67 / 296） | 273（69 / 76 / 128） |
| 通用 HTTP 路由 | 138 | 94 |
| 迁移 | 39 | 44（新增 `retired.drop.v2` 至 `v6`） |
| 表 | 70 | 57 |
| 界面登记（surfaces） | 25 | 19 |
| 动作 | 14 | 44（交给 Agent 26，直接执行 18；其中 2 个直接执行的暂不显示） |
| 前端单元测试 | 98 | 115 |

## 三、与计划不一样的地方

完整列表在设计稿开头的「实施后的更正」和实施日志里，要点如下：

1. **客户端升级的持久表。** 桌面客户端升级时核对一批表是否存在、行数是否减少，任何一项不符即回滚
   （`frontend/client/host/scripts/windows-apply-update.ps1` 的 `$script:DurableTables`，Windows 与 Mac 共三处）。
   因此 `project_member`、`work_board` 没删，`oc_team_record` 里退役类型的行也保留不读。以后删表前必须先查这份清单。
2. **常驻上报后端保留。** 自动化 › 定时、系统 › 信息集成、手机端都在读它，只删了 Agent 能力页面。
3. **`work_board` 的写入保留。** `work_task`、`work_task_lease` 有外键指向它，去掉写入会让带项目的任务建不出来。
4. **「确认结果」** 是自动化里中控建任务等你确认；Work 里没有「结果等你确认」的状态（示意图是编的）。
5. **对象上的动作是单独的声明**：`project/create-sub`、`work/take-task`、`project/plan`。「全部盘点」没有登记，「给它加能力」没有加。
6. **`GET /v1/actions` 默认只返回交给 Agent 的动作**，新功能区请求 `kind=all`，已安装的旧客户端不受影响。
7. **团队「我沉淀的」是近似判断**：服务端没有「内置 / 自建」标记，凡被已批准草案点名的成员都算作我沉淀的。
8. **成员级的 Activity 为空**：团队历史记录不带成员，成员的改动看「历史版本」。

## 四、在开发机上验证过什么

- 后端全量检查 142 个：失败的就是基线那 9 个（`check_distribution_facade`、两个 expertcompose 外部检查、
  `test_distribution_entrypoints`、`test_runtime_instruction_reviews_native`、`check_oc_app_architecture`、
  `check_vertical_ownership`、`check_domain_layout`、`check_product_entrypoints`），没有新失败。
- 存储自测：relational、preflight、team usage 通过；transactions 的 4 个失败与基线相同。
- 打包相关：`check_product_staging`、部署计划、启动目录、主机 cron 检查通过。
- 前端：workspace / web / client 类型检查、115 个单元测试、两处 lint、19 个脚本测试、路由迁移检查（19 个界面、46 个动作、110 条旧地址）通过。
- 浏览器界面合同用例（无头 Chromium）：网页 163 通过；客户端 93 通过。剩下的失败判断为环境或原有问题
  （`managed-team-native` 缺原生 wire 目录、`resource-stream` 的 Python 缺 contexture、手机 PWA 离线冷启动超时、
  `handbook-admission` 找链接但它是菜单项、`macos-window` 产品名溢出），没有在基线分支上逐一复核。
- 文档：ADR 校验（严格模式）、当前系统文档检查、新人验收检查通过。

## 五、交给测试机的事项

1. **每个新动作在真实 Agent 里执行一次**（至少 Claude Code 和 Codex）。重点：`agent/archive-session`（上传 → 归档方案 → 在 Agent 页 Review 批准 → 写入项目）、
   `agent/organize-sessions`（没写范围时应拒绝）、`team/hire`（草案格式能通过批准）、`project/use`、`work/take`。
2. **桌面客户端**：四个页签的新版式、悬停浮层、复制到剪贴板（桌面与网页实现不同）、直接执行的各个处理（上传确认、归档、停止确认、团队编辑提交草案）。
3. **已有实例升级**：`retired.drop.v2` 至 `v6` 依次执行；特别是 `v5` 重建 `reconcile_run`；客户端升级检查不回滚。
4. **新旧版本互通**：旧客户端连新服务端时，被删接口对应的页面读取失败（预期）；新客户端连旧服务端时，功能区退化为只有交给 Agent 的动作。
5. **System E2E 三条旅程**（`frontend/web/e2e-system/journeys/` 下的项目资料、任务生命周期、信息分拣的沉淀步骤）仍在操作已删除的页面，需要在有真实服务的环境里改写后再跑。
6. **主机清理**：曾用团队「例行任务」写入的 crontab 行、曾向 4318 端口发 Claude Code 遥测的 `OTEL_*` 设置，需要手工删除（文档已写明）。

## 六、合入与发布前要定的事

1. **合入方式**：分支有 20 余个提交，含两个合并提交。建议以合并提交并入 master，保留逐包历史，便于第二轮回查。
2. **发布顺序**：服务端删了接口，旧客户端对应页面会读取失败；服务端与新客户端需一起发布，或先发客户端。
3. **已知未修缺陷**（属于第二轮范围，不在本轮修）：移除托管电脑时吊销凭据的路径错误；
   `ApplicationServices._credential_facts` 总取空，导致自动化认不出 Agent 调用方、名册显示客户端编号。

## 七、界面上能看出来的小问题

- 部分命令图标还是占位圆点，没有正式图标。
- 窄屏下功能区右上的图例「复制一句话给 Agent / 直接执行」被截断。
- 自动化 › 消息仍使用旧的「交给 Agent」按钮组件（自动化不在本轮范围）。
- 「Agent 与连接」这个旧名字还出现在客户端连接流程和网页设备设置页（连接范围，本轮不动）。

## 八、改这块代码要注意

- **加动作**：在模块的 `actions.py` 加一条声明。交给 Agent 的写过程文档 `actions/<name>.md`，然后刷新指令审阅指纹、
  图种子、角色图谱、能力清单和几处计数测试（步骤见实施日志开头附的操作手册）；直接执行的写 `command`，
  并在前端处理表里注册同名处理，前端不认识的 `command` 不显示。
- **删表**：先查客户端持久表清单（第三节第 1 条）；在 `oc_app/bootstrap/retired_schemas.py` 的 `RETIRED_DROPS` 追加一条，
  被外键引用的表要用前置 SQL 先重建引用方；同步 `storage/storage-ops/selftest_relational.py` 的数量与顺序。
- **页面**：四个资源都在 `frontend/workspace/src/surfaces/resource/` 的模板上；新增数据类型时，功能区按 `module + target` 取动作。
