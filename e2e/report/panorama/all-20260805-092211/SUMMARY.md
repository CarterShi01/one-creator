# Mode B 场景批次终局矩阵

批次目录:`/home/claude-user/workspace/one-creator/e2e/scenarios/../report/panorama/all-20260805-092211`  ·  自动生成(run-all.sh → aggregate.py)

**硬断言合计** ✅ 6 pass · ❌ 3 fail · ⏭️ 0 skip  → 终局:🔴 有硬失败

| 场景 | 状态 | 硬断言 P/F/S | judge 正确/易用/预期 | judge 总评 |
|---|---|---|---|---|
| p1 | 🔴 ran | 4/2/0 | 2/3/2 | 看板与状态一致但核心交付物缺失，手未真正落地任务，场景未达成 |
| p4 | 🔴 ran | 2/1/0 | 3/1/2 | 中继层如实报错但前端完全吞掉故障提示，用户会被误导以为系统正常，关键可观测性缺失。 |

## ❌ 硬失败明细(需人工确认是缺陷还是测试问题)
- **p1/P1_HAND_WORKS** — codex 跑完但文件里没有 P1-092211(活没真干或改错地方)· tools=
- **p1/P1_ARTIFACT** — ⚠️ 产物缺失:/home/claude-user/workspace/oc-e2e-demo/p1-panorama.txt 里没有 P1-092211(看板可能说 done 但活没干)
- **p4/P4_UI_SHOWS_ERROR** — 🔴 脑断后屏幕上没有任何故障提示 —— 人会以为看到的是现实 · {"before":878,"after":878,"hasError":false,"sample":"OC Cockpit Phase 1 落地\nM1a dumper:读真相源 → 快照 → 推 bus\nM1b applier:意图回流 + 白名单\nM3 PC 工作台第一屏\n跳到������

> 硬断言 = Zone-0 客观事实(权威)。judge 分 = 独立跨-provider 模型的软体验评估(参考)。
> 结构性人门(硬门有效性 / 手机物理审批 / 新手视角)不在自动化覆盖内,相关步骤记为 skip。
