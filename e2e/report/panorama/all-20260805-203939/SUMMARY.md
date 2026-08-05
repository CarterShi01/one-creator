# Mode B 场景批次终局矩阵

批次目录:`/home/claude-user/workspace/one-creator/e2e/scenarios/../report/panorama/all-20260805-203939`  ·  自动生成(run-all.sh → aggregate.py)

**硬断言合计** ✅ 19 pass · ❌ 2 fail · ⏭️ 1 skip  → 终局:🔴 有硬失败

| 场景 | 状态 | 硬断言 P/F/S | judge 正确/易用/预期 | judge 总评 |
|---|---|---|---|---|
| p0 | 🔴 ran | 4/1/1 | 4/3/4 | 核心面板贯通与匿名隔离达标，但断链错误合约不符且报错不友好影响体验 |
| p1 | 🟢 ran | 6/0/0 | 5/4/5 | 端到端任务闭环正确且两面一致，远程手按卡落地产物并清理无残留，达成一人公司场景预期。 |
| p2 | 🟢 ran | 4/0/0 | 5/3/4 | 权限与隔离机制严格正确但匿名被拒时缺乏引导，真实用户能拿到安全结果却可能困惑。 |
| p3 | 🔴 ran | 2/1/0 | 4/3/3 | 人侧与agent侧视图均成功生成但意图重叠低、agent侧噪声大未突出关键阻塞，未达真实用户期望的协同一致性。 |
| p4 | 🟢 ran | 3/0/0 | 5/3/4 | 系统在断网故障下诚实报错且未错误放行，但错误展示含乱码且话术偏技术化，普通用户难理解。 |

## ❌ 硬失败明细(需人工确认是缺陷还是测试问题)
- **p0/P0_UNREACHABLE_SHAPE** — 断链错误形状不合约:期望 503/brain_unreachable,实得 http=500 body={"error":"internal","detail":"brain unreachable: connect failed (UND_ERR_SOCKET)"}
- **p3/P3_SAME_INTENT** — judgment(非缺陷判据,值得人看一眼):{"same_intent": 2, "human_decidable": 5, "agent_faithful": 3, "verdict": "人份聚焦阻塞裁决与红警恢复可决，agent份暴露大量无关租借卡且未突出阻塞卡，二者意图重叠低且agent易跑偏。"}

> 硬断言 = Zone-0 客观事实(权威)。judge 分 = 独立跨-provider 模型的软体验评估(参考)。
> 结构性人门(硬门有效性 / 手机物理审批 / 新手视角)不在自动化覆盖内,相关步骤记为 skip。
