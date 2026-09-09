# Cockpit Next 系统 E2E 与人工体验 Review

这条路径用于复核“机器已经证明链路闭合”之后，页面是否真的符合 Founder 的使用预期。自动测试和人工
Review 使用同一 Persona Journey；前者判断事实是否成立，后者判断信息层级、反馈和操作手感是否合适。

## 1. 先运行免费的隔离回归

在仓库根目录执行：

```bash
bash e2e/run.sh contract
```

预期看到两个 Cockpit Next 系统 Journey 通过：

- P01：登录 → 任务看板 → 创建人工任务 → 推进到进行中 → 新浏览器会话恢复 → DAG/Task Context → 归档；
- P06：错误密码拒绝 → 正确登录恢复深链 → 退出 → 刷新仍未登录 → 再次登录。

该命令只绑定 loopback，使用临时 Storage/Account 和 synthetic Kanboard wire，不读取仓库 `.env`，不调用
真实模型。结束后 `/tmp/oc-system-e2e-*` 与 5391–5394 端口不应有残留。

## 2. Review 自动证据

成功截图和脱敏时间线位于：

```text
output/playwright/system/test-results/
```

HTML 报告位于：

```text
output/playwright/system/report/index.html
```

按 `01` 到最后一张截图依次检查，不要只看最后一页：

1. 登录后是否明确知道当前身份、项目范围和所在工作面；
2. 新建表单的“标题 / 任务目标 / 推进方式 / 完成标准 / 执行补充”是否符合你描述工作的自然顺序；
3. 创建后卡片是否进入预期列，页面有没有让人误以为只是本地保存；
4. 进入详情后，“进行中”等动作是否表达清楚且反馈及时；
5. 新会话恢复时，范围、状态和任务身份是否保持，不需要重新寻找；
6. DAG、协作上下文和归档的关系是否容易理解；
7. 归档后从活动看板消失是否符合你的心理模型，是否需要更明显的回执或撤销入口。

`timeline.json` 应只包含 step、页面 URL、可见结论、HTTP method/path/status 和脱敏 authority 摘要。若出现
Cookie、Authorization、密码、token、完整 prompt/transcript 或真实响应正文，应立即停止传播该 artifact。

## 3. 在 Cockpit Next 候选环境亲自走一次

使用专用测试项目，不要在真实工作项目里制造回归数据：

1. 打开 Cockpit Next 候选地址并登录；
2. 进入「空间 → 任务」，在“项目范围”选择专用测试项目；
3. 点击「＋ 新建任务」；
4. 标题填“人工 Review：Cockpit Next E2E”，推进方式保留「我来推进」；
5. 任务目标写明本次要验证的体验，完成标准至少写两行，再创建；
6. 确认卡片在「待办」，打开卡片并点击「进行中」；
7. 刷新页面，确认卡片仍在「进行中」；再退出、重新登录，确认仍能找到；
8. 打开任务，进入「执行 DAG」，检查事项说明、任务约定和协作材料的文案与层级；
9. 点击「归档」，回到任务看板确认活动列表不再显示；
10. 记录任何“结果正确但表达不顺”的地方；这类问题属于 experience 缺陷，不应因自动测试绿色而忽略。

## 4. 对真实候选运行同一自动 Journey

只有目标环境是专用测试项目，并确认真实 Provider 资源可安全归档时才运行 `full`。凭据应由本机 secret store
或 CI secret 注入环境，不写入仓库文件或命令参数：

```bash
export OC_E2E_COCKPIT_ORIGIN='https://candidate.example'
export OC_E2E_USER='<from secret store>'
export OC_E2E_PASSWORD='<from secret store>'
export OC_E2E_PROJECT='<dedicated test project>'
bash e2e/run.sh full
```

当前 P01 会为真实运行生成唯一标题，并在最后归档自己创建的 Task；P06 只验证当前测试账号的会话生命周期。
任何清理失败都按失败处理。不要把包含真实页面内容的 `output/playwright/` 上传到未经批准的制品系统。

## 5. 接受标准

本轮体验接受需要同时满足：

- `contract` 两条 Journey 全绿，且没有浏览器 API mock；
- 时间线显示真实 `/api/login`、Task mutation、board、DAG 与 context 请求；
- authority 状态与页面列一致，且新浏览器会话能恢复；
- 归档和退出都经刷新验证，没有 React cache 假阳性；
- 你亲自走完第 3 节后，确认流程、用词和反馈符合预期；
- 本地 Git diff 和待提交文件不含真实凭据或运行 artifact。
