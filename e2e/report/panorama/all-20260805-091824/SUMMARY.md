# Mode B 场景批次终局矩阵

批次目录:`/home/claude-user/workspace/one-creator/e2e/scenarios/../report/panorama/all-20260805-091824`  ·  自动生成(run-all.sh → aggregate.py)

**硬断言合计** ✅ 12 pass · ❌ 3 fail · ⏭️ 0 skip  → 终局:🔴 有硬失败

| 场景 | 状态 | 硬断言 P/F/S | judge 正确/易用/预期 | judge 总评 |
|---|---|---|---|---|
| p1 | 🔴 ran | 4/2/0 | 2/3/2 | 看板与状态一致但核心交付物缺失，手实际没把活干出来，场景未真正达成。 |
| p2 | 🟢 ran | 4/0/0 | 5/3/4 | 身份与权限隔离在黑盒层表现正确且严格,但匿名被拒时缺乏引导话术与恢复路径,真实用户易卡在401。 |
| p3 | 🔴 ran | 2/1/0 | 4/3/3 | 系统正确分发了人/agent双视图但两视图意图仅部分重合，人侧未察觉agent侧租约卡、agent侧隐匿阻塞与告警，真实用户难获完整一致态势 |
| p4 | 🟢 ran | 2/0/0 | 5/2/3 | 系统在断网时如实报错且准入失败闭环正确，但错误话术晦涩、用户无助且不可恢复，真实用户难独立应对。 |

## ❌ 硬失败明细(需人工确认是缺陷还是测试问题)
- **p1/P1_HAND_WORKS** — codex 跑完但文件里没有 P1-091824(活没真干或改错地方)· tools=
- **p1/P1_ARTIFACT** — ⚠️ 产物缺失:/home/claude-user/workspace/oc-e2e-demo/p1-panorama.txt 里没有 P1-091824(看板可能说 done 但活没干)
- **p3/P3_SAME_INTENT** — judgment(非缺陷判据,值得人看一眼):{"same_intent": 2, "human_decidable": 5, "agent_faithful": 4, "verdict": "两份编译自同一系统状态但聚焦不同：人版突出待裁决阻塞卡与备份告警，agent版暴露自身租约卡且完全未提阻塞与告警，意图仅部分重合。"}

> 硬断言 = Zone-0 客观事实(权威)。judge 分 = 独立跨-provider 模型的软体验评估(参考)。
> 结构性人门(硬门有效性 / 手机物理审批 / 新手视角)不在自动化覆盖内,相关步骤记为 skip。
