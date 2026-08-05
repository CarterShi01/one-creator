# Mode B 场景批次终局矩阵

批次目录:`/home/claude-user/workspace/one-creator/e2e/scenarios/../report/panorama/all-20260805-091345`  ·  自动生成(run-all.sh → aggregate.py)

**硬断言合计** ✅ 14 pass · ❌ 7 fail · ⏭️ 0 skip  → 终局:🔴 有硬失败

| 场景 | 状态 | 硬断言 P/F/S | judge 正确/易用/预期 | judge 总评 |
|---|---|---|---|---|
| p0 | 🔴 ran | 5/1/0 | 4/3/4 | 核心贯通与权限失明等硬功能达标，但断链错误合约不符且匿名无引导致体验有摩擦。 |
| p1 | 🔴 ran | 3/3/0 | 2/2/1 | 座舱与任务派发可用但执行层未真正产出目标产物且两面状态不一致，场景核心目标未达成 |
| p2 | 🔴 ran | 3/1/0 | 2/3/2 | 身份与权限隔离基本正确但核心归属机制失败，未达成一人公司资产唯一归属预期 |
| p3 | 🔴 ran | 2/1/0 | 3/3/2 | 系统能分别产出人侧与agent侧视图但二者意图严重错位，未达成一人公司场景下统一意图协同的本该结果。 |
| p4 | 🔴 ran | 1/1/0 | 2/2/2 | 系统对未知字段直接返回400且错误信息暴露内部字段名，准入失败闭环但用户无法从提示中自助恢复，场景未达成友好结果 |

## ❌ 硬失败明细(需人工确认是缺陷还是测试问题)
- **p0/P0_UNREACHABLE_SHAPE** — 断链错误形状不合约:期望 503/brain_unreachable,实得 http=500 body={"error":"internal","detail":"brain unreachable: connect failed (UND_ERR_SOCKET)"}
- **p1/P1_HAND_WORKS** — codex 跑完但文件里没有 P1-091436(活没真干或改错地方)· tools=
- **p1/P1_UI_REFLECTS** — ⚠️ 两面不一致:权威 status='',屏幕命中=1
- **p1/P1_ARTIFACT** — ⚠️ 产物缺失:/home/claude-user/workspace/oc-e2e-demo/p1-panorama.txt 里没有 P1-091436(看板可能说 done 但活没干)
- **p2/P2_OWNER_UNIQUE** — 🔴 归属缺失/非唯一:wi_e5997045c8a94f38a8006fd560f40ee0,wi_d9cdf1eed95049f2aa82edfa9f03be44,wi_66aa0329f8154f509f921427052e9877,wi_86e394851b2a43338ad8d4fc613c5f4b,wi_43ccdfbaff2d43969a47581416499b6a,wi_67ec74
- **p3/P3_SAME_INTENT** — judgment(非缺陷判据,值得人看一眼):{"same_intent": 2, "human_decidable": 5, "agent_faithful": 1, "verdict": "人份聚焦待决阻塞卡与备份告警，agent份仅暴露工具参数校验错误，二者意图与可用信息严重错位。"}
- **p4/P4_RELAY_HONEST** — 结果不明:http=400 body={"error":"invalid_agent_start","detail":"含未知字段:input"}

> 硬断言 = Zone-0 客观事实(权威)。judge 分 = 独立跨-provider 模型的软体验评估(参考)。
> 结构性人门(硬门有效性 / 手机物理审批 / 新手视角)不在自动化覆盖内,相关步骤记为 skip。
