# Mode B 场景批次终局矩阵

批次目录:`/home/claude-user/workspace/one-creator/e2e/scenarios/../report/panorama/all-20260805-175622`  ·  自动生成(run-all.sh → aggregate.py)

**硬断言合计** ✅ 9 pass · ❌ 1 fail · ⏭️ 0 skip  → 终局:🔴 有硬失败

| 场景 | 状态 | 硬断言 P/F/S | judge 正确/易用/预期 | judge 总评 |
|---|---|---|---|---|
| p0 | ⏭️ skip | — | — | 依赖缺失:THIN |
| p1 | ⏭️ skip | — | — | 依赖缺失:THIN |
| p2 | 🟢 ran | 4/0/0 | 5/3/4 | 身份与权限隔离严格正确且无兜底泄漏，但匿名被拒时缺乏引导造成一定使用摩擦 |
| p3 | 🔴 ran | 2/1/0 | 3/3/3 | 人侧与agent侧视图均成功生成但意图一致性判据失败，agent上下文缺失阻塞卡易跑偏，未完全达成一人公司场景下的可靠协同。 |
| p4 | 🟢 ran | 3/0/0 | — | (judge skipped) |

## ❌ 硬失败明细(需人工确认是缺陷还是测试问题)
- **p3/P3_SAME_INTENT** — judgment(非缺陷判据,值得人看一眼):{"same_intent": 2, "human_decidable": 5, "agent_faithful": 3, "verdict": "人份聚焦两卡阻塞待裁决与备份告警可决，agent份暴露大量租借探针卡且阻塞卡缺失致意图不全同、agent易跑偏。"}

> 硬断言 = Zone-0 客观事实(权威)。judge 分 = 独立跨-provider 模型的软体验评估(参考)。
> 结构性人门(硬门有效性 / 手机物理审批 / 新手视角)不在自动化覆盖内,相关步骤记为 skip。
