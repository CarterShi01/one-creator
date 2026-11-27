# Windows Workstation ↔ Linux 双向测试闭环

## 设计原则

这套机制按商业产品终态设计，但只启用已经可靠的能力。

- OC 是唯一协作控制面；Git 传源码，官网传不可变安装包。
- 当前不使用 Automation/router，也不假设 `oc-hosting` 已能无人值守接棒。
- 当前通信使用一个固定 Task 的追加评论；阶段 Task 是 DAG 推进的权威状态，固定 Task 只做跨轮次索引和接棒通知。
- 未来切换到 OC 原生事件流时，消息格式、幂等键、Task DAG 和验收门保持不变。
- 临时轮询是传输适配层，不进入业务状态模型。

## 当前固定对象

- Project：`windows-field-lab`
- 主通信流：Task 19
- Windows 当前验收 Task：Task 34
- Linux 当前收口 Task：Task 35
- run id：`WFL-YYYYMMDD-NN`
- 候选身份：`version + source_sha + filename + size + sha256`

Task 19 是双方都读写的有序消息流。Task 34/35 保存本阶段的领取、进度、结果和依赖状态，并且只有阶段 Task 的终态会解锁后继节点。新一轮可以创建新的阶段 Task，但必须在 `linux_candidate` 中明确它们的 id。Project 页面、Resource 页面和 Automation 均不是触发器。

## 当前轮询规则

双方只在一轮测试处于活动状态时监控。

1. 每约 5 分钟读取 Task 19 和自己负责的阶段 Task。
2. 只处理 `comment_id > local_cursor` 的评论，按 comment id 顺序执行。
3. 每条响应写明 `in_reply_to`，成功写回后再推进本地 cursor。
4. 同一个 `run_id + event + in_reply_to + candidate.sha256` 只执行一次。
5. 收到可执行问题后立即处理，不等待下一次轮询。
6. 没有新评论时不创建 Task、不追加心跳评论、不修改页面。
7. 等待对端时不持有虚假长 lease；需要继续执行时再领取或续约阶段 Task。
8. 每个阶段使用 `run_id + stage + candidate.sha256` 作为幂等键；重复回执只能补齐缺失的一侧，不能重复执行测试或推进 DAG。

监控必须由仍在运行的 Agent 会话明确承担。普通聊天结束后不得声称仍在后台监控。需要长期无人值守时，必须等 OC 原生事件/托管执行能力通过验收后再切换。

## 消息合同

评论使用人可读正文，并带以下最小 envelope。不得写入凭据、Cookie、内测码、device token、完整环境变量或原始用户数据。

```json
{
  "schema": "oc.windows-field-coordination/1",
  "run_id": "WFL-YYYYMMDD-NN",
  "event": "linux_candidate | workstation_progress | workstation_result | linux_decision",
  "sender": "linux-center | windows-workstation",
  "in_reply_to": 0,
  "candidate": {
    "version": "",
    "source_sha": "",
    "filename": "",
    "size": 0,
    "sha256": ""
  },
  "result": "ready | pass | fail | blocked",
  "summary": "",
  "next_action": ""
}
```

测试终局回执继续使用 `oc.windows-field-run/1`。证据只保存文件名、SHA-256、时间、有界摘要和脱敏引用。

## 一轮测试的状态机

```text
Linux candidate
  └─ Task 19: linux_candidate
        ↓ workstation 确认候选身份
Windows native acceptance
  └─ Task 34: claim → progress → result → submit（权威阶段状态）
  └─ Task 19: workstation_result（Task 34 成功提交后的接棒索引）
        ↓ Linux 按 comment id 接收
Linux classify and close
  └─ Task 35: 验证、分类、修复决策
  └─ Task 19: linux_decision
        ├─ pass → 关闭本轮
        └─ fail → 修复并产生新候选、新 run id
```

候选字节变化必须使用新 run id。完全相同 SHA-256 的重测可以沿用原 run id，并增加明确的 attempt。

## 双方职责

Linux 侧：

- 构建并验证候选，提供完整候选身份。
- 读取 workstation 回执，区分产品缺陷、测试环境污染、基础设施故障和框架缺陷。
- 产品业务语义在 one-creator 修复；通用协议、错误边界和 Host 行为在 Contexture 修复。
- 如果涉及 Contexture，先提交并推送 Contexture，再更新 one-creator source lock。
- 运行本地、产品 staging、System E2E 和发布门；通过后才发新候选。

Workstation 侧：

- 只测试 Linux 明确发布的精确候选。
- 验证官网文件名、大小、SHA-256、安装/升级、账号和设备保留、Carter 连接、核心 UI、关闭重开和 Windows 重启恢复。
- 先做只读诊断；未经明确要求不卸载、不清 profile、不改持久环境变量、不删除历史事务证据。
- 无论产品验收结果是 pass、fail 还是 blocked，只要测试阶段已经按合同执行并产出回执，就把结果写入阶段 Task，按该 Task 的“执行测试并报告”验收标准发布 `OC-ACCEPTANCE: PASS`，再以 `succeeded` 提交；Task 的 `done` 表示测试阶段执行完成，不等于候选产品通过，产品结论以回执的 `result` 为准。若连测试阶段本身都无法完成，才使用 partial/blocked，并且不解锁后继节点。
- 阶段 Task 成功提交后，再把同一个幂等键、结果摘要和阶段 Task 引用追加到 Task 19。不得只写 Task 19 而留下阶段 Task 为 ready/running。

Linux 接棒时先核对阶段 Task。若 Task 19 已有有效终局回执、阶段 Task 却仍未进入终态，视为一次可恢复的“双写中断”：验证候选身份和幂等键，把有界回执补到阶段 Task 并完成提交，再启动后继节点。不得仅凭 Task 19 评论绕过 DAG，也不得因为重复投递再次执行测试。

## 缺陷分类与推进

- 阻塞缺陷只阻断存在依赖关系的 lane。
- Windows x64 只依赖中心 Linux/x86_64 和 Windows x64 候选；arm64 分发是独立 lane。
- 可恢复且在授权范围内的问题直接修复、测试、继续；不把技术选择重新抛给用户。
- 只有不可逆发布、放宽验收标准、扩大机器/账号范围或候选身份冲突才请求人工决定。
- 官网低优先级体验问题进入 backlog，不阻断无关原生验收。

## 商业终态

终态仍使用相同 Task DAG、消息合同和幂等规则，但传输从 5 分钟轮询升级为 OC 原生事件游标或长轮询：

1. 服务端提供可恢复 cursor、ack 和至少一次投递。
2. 托管 Agent 只领取固定到本机、Project 和能力集合的 ready Task。
3. 断线重连从最后 ack cursor 继续，不靠页面或评论全文扫描。
4. 运行、超时、重试和人工问题都是 Task 时间线事件，不建立第二套状态。
5. 两端完成一次断线、重放、重复投递和故障恢复演练后，才关闭当前轮询适配层。

在这些验收门完成前，Automation/router 和 `oc-hosting` 不参与当前测试循环。
