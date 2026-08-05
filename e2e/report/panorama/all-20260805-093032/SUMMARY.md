# Mode B 场景批次终局矩阵

批次目录:`/home/claude-user/workspace/one-creator/e2e/scenarios/../report/panorama/all-20260805-093032`  ·  自动生成(run-all.sh → aggregate.py)

**硬断言合计** ✅ 20 pass · ❌ 2 fail · ⏭️ 0 skip  → 终局:🔴 有硬失败

| 场景 | 状态 | 硬断言 P/F/S | judge 正确/易用/预期 | judge 总评 |
|---|---|---|---|---|
| p0 | 🔴 ran | 5/1/0 | 4/3/4 | 核心面板贯通与权限失明等主流程正确可用，但断链错误合约不达标暴露错误处理粗糙。 |
| p1 | 🟢 ran | 6/0/0 | 5/3/4 | 系统跨面协同与产物落地均正确达成，但远程手取卡后文件定位存在明显摩擦。 |
| p2 | 🟢 ran | 4/0/0 | 5/3/4 | 身份与权限隔离在黑盒层表现正确且严格,但匿名被拒时缺乏引导话术与恢复路径,真实用户易卡在401。 |
| p3 | 🔴 ran | 2/1/0 | 3/3/2 | 人侧与agent侧视图均成功生成但二者意图不一致且agent侧未保真人类决策需求，场景未达成真实用户本该拿到的协同结果。 |
| p4 | 🟢 ran | 3/0/0 | 5/3/4 | 系统在脑断时如实报错且未伪装正常、准入失败闭环可控，但错误话术含乱码且对非技术用户不够友好。 |

## ❌ 硬失败明细(需人工确认是缺陷还是测试问题)
- **p0/P0_UNREACHABLE_SHAPE** — 断链错误形状不合约:期望 503/brain_unreachable,实得 http=500 body={"error":"internal","detail":"brain unreachable: connect failed (UND_ERR_SOCKET)"}
- **p3/P3_SAME_INTENT** — judgment(非缺陷判据,值得人看一眼):{"same_intent": 2, "human_decidable": 5, "agent_faithful": 3, "verdict": "人份聚焦两卡阻塞与备份告警可拍板，agent份却是另一批租借/等待任务且缺阻塞裁决意图，二者并非同一事态且agent侧未保真人类所需决策。"}

> 硬断言 = Zone-0 客观事实(权威)。judge 分 = 独立跨-provider 模型的软体验评估(参考)。
> 结构性人门(硬门有效性 / 手机物理审批 / 新手视角)不在自动化覆盖内,相关步骤记为 skip。
