# Mode B 场景批次终局矩阵

批次目录:`/home/claude-user/workspace/one-creator/e2e/scenarios/../report/mode-b/all-20260805-093639`  ·  自动生成(run-all.sh → aggregate.py)

**硬断言合计** ✅ 29 pass · ❌ 21 fail · ⏭️ 1 skip  → 终局:🔴 有硬失败

| 场景 | 状态 | 硬断言 P/F/S | judge 正确/易用/预期 | judge 总评 |
|---|---|---|---|---|
| s0 | 🔴 ran | 4/1/0 | 4/2/2 | 核心安装与接入链路可用但首次上手引导完全缺失，新用户易卡在不知如何开始。 |
| s1 | 🔴 ran | 3/6/0 | 2/2/2 | 核心闭环(咨询/启用/装备/沉淀/晋升/验证)大面积失败,仅安全闸与安装清理可用,未达成一人公司AI操作系统的场景目标 |
| s2 | 🔴 ran | 4/5/0 | 2/2/2 | 核心规划与执行链路多处失败，依赖解锁虽对但整体未达成一人公司场景的可靠交付 |
| s3 | 🔴 ran | 2/3/0 | 2/2/2 | 核心采集与消费链路全部失败，仅用量计数与清理达标，场景基本未达成。 |
| s4 | 🟢 ran | 4/0/0 | 5/3/4 | 核心链路正确且隔离安全，但用户可见话术与可发现性不足导致实操摩擦。 |
| s5 | 🔴 ran | 2/2/0 | 2/2/2 | 隔离能力部分成立但核心看板与解析器失效，场景未达成 |
| s6 | 🔴 ran | 1/2/0 | 2/2/2 | 离线缓存兜底可用但降级与恢复均失败，核心容灾场景未达成 |
| s7 | 🔴 ran | 3/1/0 | 3/2/2 | 并发隔离达标但协作伙伴工作指令失效且话术绕弯，未达成真实协作场景预期 |
| s8 | 🔴 ran | 2/1/1 | 2/2/2 | 通知链燃料已就绪且清理正常，但核心代持卡未发出导致关键动作失败，需人工补操作的体验不达标。 |
| s9 | 🟢 ran | 4/0/0 | 5/3/4 | 核心变更/漂移/同步/回滚链路功能正确且收敛，但黑盒交互中缺乏状态可见性与操作引导，真实用户易有摩擦。 |

## ❌ 硬失败明细(需人工确认是缺陷还是测试问题)
- **s0/S0_BRAIN** — 上手引导缺失
- **s1/S1_CONSULT** — cons=0 commit=0
- **s1/S1_ENABLE** — squad 仍全空:{
  "slug": "algorithm_practice",
  "enabled": {
    "profiles": [],
    "skills": [],
    "mcp": [],
    "plugins": []
  },
  "configured": true
}
- **s1/S1_EQUIP_JIT** — transcript 未见装备面提醒注入(见 jsonl 原始流)
- **s1/S1_DEPOSIT** — 没走 learn_deposit
- **s1/S1_PROMOTE** — 显式确认后仍未落盘,见 S1_PROMOTE.md
- **s1/S1_VERIFY** — team_resources 候选面找不到新 skill(资源中心→咨询面链路断),复利闭环未证实
- **s2/S2_PLAN_EXPLICIT** — 落卡不全(匹配 0/3),见 S2_PLAN_EXPLICIT.md
- **s2/S2_CLAIM_LOCAL** — 本机 CC 未见完成①②任一,见 S2_CLAIM_LOCAL.md
- **s2/S2_RECONCILE** — 对账不齐:文件ok=0 板剩=0
- **s2/S2_COCKPIT_OPS** — 探针卡未落成,cm={
  "project": "algorithm_practice",
  "via": "explicit",
  "error": "自动建 WorkItem 失败:WorkItemValidationError: unknown project_ref: project://algorithm_practice"
}
- **s2/S2_CLEANUP** — 对比开跑基线仍有新增残留:?? array/container_with_most_water/
?? build_new/
- **s3/S3_SRC_MANUAL** — 手动源未见落卡,见 S3_SRC_MANUAL.log
- **s3/S3_SRC_CRON** — cron 源未见落卡,见 S3_SRC_CRON.log
- **s3/S3_LOOP_CONSUME** — done_n=0 empty_retreat=0,见 S3_LOOP_CONSUME-*.log
- **s5/S5_BOARD_ISO** — inA=0 inB=0 pid=
- **s5/S5_RESOLVER** — ra= rb= rz=
- **s6/S6_DOWN** — 降级话术不符:python3: can't open file '/home/claude-user/.claude/hooks/lib/squad-sync.py': [Errno 2] No such file or directory
- **s6/S6_UP** — 恢复后未收敛,见 S6_UP.log
- **s7/S7_PARTNER_WORK** — aA=0 touchedB=0
- **s8/S8_NOTIFY** — 卡未被代持(pid=t_a499dea5,6min 窗口)——dispatcher 排队超窗或真故障,查 stuck 告警与 running 占用

> 硬断言 = Zone-0 客观事实(权威)。judge 分 = 独立跨-provider 模型的软体验评估(参考)。
> 结构性人门(硬门有效性 / 手机物理审批 / 新手视角)不在自动化覆盖内,相关步骤记为 skip。
