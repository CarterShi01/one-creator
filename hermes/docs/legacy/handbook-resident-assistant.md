# 历史：Hermes 聊天与自动化兼容面

“聊天”是跨页面长期存在的个人协作入口。它连接唯一 Resident Hermes，适合讨论、整理和信息处理；“自动化”是并列的一级入口，管理 schedule。两者都不是第二个 Task 系统，也不是通用远程开发终端。

## 对话

打开一级“聊天”，直接说明目标。Resident 会恢复同一原生 Conversation Session，并按顺序展示 reasoning、tool、reply 等实时事件。

适合：

- 把模糊想法问清楚；
- 总结今天的注意力和待决事项；
- 查找 OC 中已授权的 Project、Task、Project Resource 或 Notebook；
- 准备一个稍后交给交互式/自动线路的工作摘要；
- 处理不依赖具体代码目录的日常协助。

不适合：

- 在远端仓库中长时间编码或运行 terminal；
- 绕过 Task/Project 权限直接写业务对象；
- 用 transcript 代替 Task Context 或 Project Resource。

## 在 iPhone 上说话和听取回复

从主屏幕打开 Cockpit，进入“聊天”。输入区的语言选择只影响语音识别提示；选择“自动识别”即可处理中英文混合内容。

1. 点击麦克风，并在 iPhone 第一次询问时允许使用麦克风；
2. 说完后点击“停止”；也可以点“取消”丢弃本段录音；
3. 等待文字进入输入框，检查并修改转写结果；
4. 点击原来的发送按钮，文字才会交给 Hermes。

转写不会自动发送，也不会建立另一位语音助理。Hermes 的模型、会话、工具和审批路径与文字输入完全相同。每条已经完成的助手回复旁都有“AI 播报”；点击后生成并播放语音，再次点击可暂停。同一时间只播放一条回复。播报声音由 AI 生成，并非 Hermes 本人的真人录音。

若麦克风按钮不可用，先确认 Safari 的麦克风权限和服务端语音配置；即使语音服务不可用，文字对话仍可继续。

## 有后果的动作

助理可以提出写入或外部动作，但必须经过闭集 action 和服务端授权：

1. 页面说明将修改什么、作用范围和风险；
2. 用户批准、拒绝或要求澄清；
3. 批准后由 OC App 调用对应 owner Module；
4. 结果在真正 owner 页面可见；
5. 对话只保留 Session 事实，不复制业务真相。

队列、steer、stop 和批准必须绑定当前 run。切换或恢复 Session 后，旧 run 的动作不能落到新 run。

## 把讨论转为 Project 工作

当讨论形成可行动目标时，选择“转为 Project 工作”：

1. 若讨论从 Project“开始工作”进入，沿用原 Project 和原表单；否则明确选择目标 Project；
2. 助理生成目标、边界、成功标准和 Conversation 来源引用摘要；
3. 进入与 Project“开始工作”相同的预览，选择直接现场、单 Task 或 Task DAG；
4. 当前 Session 能完成时不创建 Task；需要续做、交接或正式验收时，用户确认后才创建 Task/DAG；
5. 后续结果回到同一 Project；若创建了 Task，则写入其 Context，而不是只留在聊天中。

转换必须是一次可恢复的预览，不是一次隐式写入。来自 Project 的目标、完成标准和约束应原字段恢复；Resident 摘要与 Conversation ref 单独可见。三个执行方式初始都不选中，用户明确确认后只向最终选中的 authority 写一次。浏览器可短期保留结构化 handoff，但它不是讨论的唯一来源；关闭页面、草稿失效或换入口后，仍可从原 Resident Session 再次选择“转为 Project 工作”。

## 自动化 Schedule

一级“自动化”管理用户级日程工作：查看、创建、立即运行、停用和恢复。创建时说清：

- 什么时候运行；
- 做什么；
- 结果写到哪里；
- 哪些动作需要批准；
- 失败如何上浮给人。

Schedule 的时钟和原生运行状态由 Resident Provider 持有；OC 管理业务归属、授权和用户可见 receipt。系统级维护 job 与用户 Schedule 分开，不出现在普通用户列表。

## 信息集成

“系统 → 信息集成”解释 Information Officer、入站、处理、工具和出站连接是否可用。这里只读真实身份和连接，不允许从列表直接扩大 Provider 权限。机器、Agent、外部程序和成员账号的准入不在这里，统一前往“系统 → 接入与权限”。

## 恢复与停止

- 断线后恢复同一 Conversation ref 和有序事件，不创建第二个助理会话。
- Provider 不可达时显示连接故障，保留输入和位置，不伪装成“没有历史”。
- Project 工作预览丢失时回到原 Conversation，重新选择“转为 Project 工作”；不要重新讨论、复制 transcript 或先建一个占位 Task。
- “停止”只停止当前活动 run，不删除 Conversation 或已写入的业务结果。
- 页面重载后仍能从 owner 页面确认已经批准的写入。

## 完成标准

- 一个用户只有一个明确的 Resident 助理入口，没有同名第二 Agent。
- 聊天、自动化和信息集成三面职责清楚。
- 任何业务写入都有确认、receipt 和 owner 页面终态。
- 需要代码现场或长期追踪时能无损转入 Project/Task 工作流。

## 下一步

- **推荐**：讨论已经形成行动时，转到目标 Project 的[工作方式选择](05-choose-a-work-mode.md)和[计划预览](07-plan-and-track-work.md)。
- 只是周期提醒或个人协助：留在同一 Resident/Schedule，并从[“今天”](06-daily-loop.md)处理真正需要人的结果。
- 对话产出形成长期材料时，按[信息与知识](11-information-and-knowledge.md)选择一个 authority，不把 transcript 当正文。
