# Cockpit Next 系统 E2E 与 Founder 体验 Review

这份手册用于完成同一个闭环：先让 Playwright 像真人一样从 Cockpit Next 验证事实，再由 Founder 在候选环境复做关键路径，判断流程是否合理、可信和顺手。

## 1. 从唯一入口选择回归范围

在仓库根目录执行：

```bash
# 日常开发：根据 Git diff 选择最小完整 Journey 集
bash e2e/run.sh check

# 最低关键链路
bash e2e/run.sh check --feature manual-work

# 主动验证一个用户功能，或先查看 planner 为什么会选择它
bash e2e/run.sh check --feature automation-control
bash e2e/run.sh check --plan

# 当前可执行的全部 Journey
bash e2e/run.sh check --all
```

候选环境真人验收使用 `bash e2e/run.sh review`；它保留线上数据，并通过
`bash e2e/run.sh status` 找到 run-id，确认后执行 `bash e2e/run.sh cleanup <run-id>`。`contract/full`、
area/Journey/Case 选择是迁移期维护者接口，不是日常 Founder 流程。

`contract` 构建并提供生产版 Cockpit Next，启动隔离的 Panel、OC App、Prefect Server/Worker、Information Delivery Worker 和确定性外部 Provider wire。自动 Task、Resident 与 Information Officer 的外部动作都使用运行时 Hand 凭据经认证 MCP 进入产品边界。它使用临时数据根和合成凭据，不读取仓库 `.env`，也不调用付费模型；浏览器不拦截产品 API。

## 2. Journey 目录

| Journey | Founder 完成的业务目标 | 重点 Review |
|---|---|---|
| J01 | 错误登录关闭失败、深链恢复、退出、邀请与成员权限 | 身份、范围和权限后果是否清楚 |
| J02 | 从方向进入项目，创建项目并维护长期材料 | Area/Goal/Project 关系与材料归属 |
| J03 | 创建人工 Task，推进状态、查看 DAG/Context、归档 | 看板、完整任务和执行 Task 是否容易区分 |
| J04 | 配置自动执行，形成 Prefect Attempt/Session，接管、归还并自动完成 | 自动化落点、控制权、证据和完成可信度 |
| J05 | 在 Resident 助理中完成会话、批准、真实 Notebook 写入、澄清、排队、插入和停止 | 连续工作现场、有后果动作边界与 owner 页面结果 |
| J06 | 分诊外部信息，观察 Officer 富化、判断、Outbox 送达与回执，再快速记录、审核知识并读取 Notebook 原文 | 来源、个人判断、Officer、可靠送达和长期知识归属 |
| J07 | 审核 Team Draft、taskset、provider candidate 与学习建议 | 建议、验证、批准和应用是否分层 |
| J08 | 新建目录、上传、阅读、移动、回收和恢复文件 | 路径、etag、回收可逆性与刷新恢复 |
| J09 | 签发一次性程序配置、关闭秘密、撤销和设备授权 | 一次性秘密与长期台账是否明确分离 |
| J10 | 查看来源/存储健康、连接诊断和双 Role Map | unknown/unreachable 不冒充健康，声明与运行面不混淆 |
| J11 | 从执行现场进入核心 Codex、北京 Pi、新加坡 Pi | 三台机器精确落点、真实语义回复、模型标识与非零 token |
| J12 | 在两个项目分别发起北京/新加坡 Pi 自动 Task | Project→Runner→Machine 不回退；findings、PASS、Attempt、Session 构成闭环 |
| J13 | 从消息进入真实执行现场的 Resident 对话 | 同一 Founder、PC/手机深链、Task/Session 上下文与后续控制路径一致 |

机器清单以 `e2e/coverage-manifest.json` 为准；不要用页面点击数或一个笼统百分比代替 Case 的业务义务。

## 3. 先审自动证据

每轮结束都会生成：

```text
output/playwright/system/
  founder-review.md
  stack-process-tail.json
  report/index.html
  test-results/<journey>/
    timeline.json
    01-*.png
    trace.zip          # 失败时
    video.webm         # 失败时
```

按以下顺序判断：

1. 先看命令退出码和 HTML 报告，不把失败 Journey 送去发布验收；
2. 按编号查看截图，确认动作前后页面身份、范围和状态；
3. 查看 `timeline.json` 中的可见结论、HTTP method/path/status 与脱敏 authority 摘要；
4. 失败时打开 trace，对齐页面、请求与首个不成立的不变量；
5. 自动化/启动问题再看 `stack-process-tail.json`，它只保存隔离进程的脱敏尾日志；
6. 打开 `founder-review.md`，确认每个 Checkpoint 只出现一次。

若 artifact 出现真实 Cookie、Authorization、密码、token、完整 prompt/transcript 或 Provider 原文，立即停止传播并按泄露事件处理。`output/` 只留本机且已 gitignore。

## 4. Founder 在 Cockpit Next 亲自复做

使用 Founder 本人的正常 Cockpit 身份和专用验收项目。`release` 与 `review` 必须是同一个 Founder principal；二者
只在数据是否自动清理上不同。先在 `founder-review.md` 选择本轮 Journey，然后只通过页面操作：

1. 从正常登录入口进入，确认当前身份、项目范围和构建版本；
2. 按清单中的“自动可见结论”复做业务动作，不调用 API/MCP/数据库捷径；
3. 每个关键写入后整页刷新；涉及身份恢复时退出并重新登录；
4. 对每个 Checkpoint 填写 `符合 / 有摩擦 / 错误` 和一句原因；
5. 一次性秘密只判断呈现和消失，不截图、不复制进 Receipt；
6. 将问题写回对应 Case ID，并回填到其所属用户功能。修复后用 `bash e2e/run.sh check --feature <feature>`
   重跑完整 Journey；维护者仍可在迁移期使用精确 Case 选择定位。
7. 最后填写 Founder Acceptance Receipt 的总结、阻断项、非阻断摩擦、Review 人和时间。

J04 人工 Review 特别检查：

1. 新 Runner 默认 disabled，Machine → Hand → Agent 关系是否易懂；
2. Workspace、默认 Agent 与“开启自动化”是否是清晰的三个边界；
3. automatic Task 进入 DAG 后，Attempt、Session、运行状态是否能被非实现者理解；
4. “人工接管/归还自动控制”的后果与反馈是否足以防止并行误操作；
5. 自动完成后，Task 状态、succeeded Attempt、`findings.md` 与逐项 `acceptance.md` 是否共同构成可信交付；
6. 返回项目看板后，Root Task 是否位于“完成”列且刷新仍成立。

J11/J12 人工 Review 还要检查：从 Cockpit 进入 Studio 的身份交接是否自然；选择 Machine、Agent、Workspace 时
是否足以避免误选；真实回复返回后 Cockpit 是否能恢复相同 Session；automatic Task 是否明确显示唯一 Attempt、
Session、执行机器、模型发布的 findings 与逐项 PASS，且北京任务没有跑到新加坡（反之亦然）。

## 5. 候选环境自动验证

只有目标是可清理的专用环境、Provider 费用和数据边界已经确认时，才运行 `full`。所有真实值只经当前进程或 secret store 注入：

```bash
export OC_E2E_COCKPIT_ORIGIN='https://candidate.example'
export OC_E2E_SESSION_TOKEN='<short-lived token from secret store>'
export OC_E2E_PROJECT='<dedicated test project>'
export OC_E2E_CORE_HOST_ID='<current core Host id>'
export OC_E2E_BEIJING_HOST_ID='<current Beijing Host id>'
export OC_E2E_SINGAPORE_HOST_ID='<current Singapore 2 Host id>'
export OC_E2E_CODEX_AGENT_ID='<registered Codex agent id>'
export OC_E2E_PI_AGENT_ID='<registered Pi agent id>'
export OC_E2E_CORE_WORKSPACE='<core test workspace>'
export OC_E2E_BEIJING_WORKSPACE='<Beijing test workspace>'
export OC_E2E_SINGAPORE_WORKSPACE='<Singapore test workspace>'
export OC_E2E_BEIJING_PROJECT='<Beijing canary project>'
export OC_E2E_SINGAPORE_PROJECT='<Singapore canary project>'
export OC_E2E_BEIJING_RUNNER='<Beijing Pi runner>'
export OC_E2E_SINGAPORE_RUNNER='<Singapore Pi runner>'
bash e2e/run.sh release
```

公开的 `release/review` 不接受普通测试账号替代 Founder Session；`OC_E2E_USER` + `OC_E2E_PASSWORD` 仅供迁移期
旧 `full` 维护命令。不要把真实值放进命令参数、仓库文件、截图或 CI 日志。`full` 中创建的资源必须带本轮唯一
标识并可归档/释放；清理失败就是测试失败。Contract 产生的
确定性 Agent 回执只证明协议装配，不得用于签署 J11/J12 或任何模型语义验收。

## 6. 发布接受标准

候选发布同时满足：

- 受影响 Journey 自动全绿，关键发布至少通过 smoke；
- 浏览器没有产品 API mock，关键动作真实经过 Next → Panel → OC App → authority；
- 写入结果经 reload、重登或新 context 恢复；
- 没有重复 Attempt/Session、未解释的 cleanup 或敏感 artifact；
- `founder-review.md` 的阻断项为空，所有摩擦都绑定 Case ID；
- 本地 diff 和待提交文件通过凭据扫描，不包含真实账号、token 或运行制品。

详细架构、选择规则与迁移门见 [`docs/design/80-verification/e2e.md`](../design/80-verification/e2e.md)。
