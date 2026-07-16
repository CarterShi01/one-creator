# Mode B 场景批次终局矩阵

批次目录:`/home/claude-user/workspace/one-creator/e2e/scenarios/../report/mode-b/all-20260715-132723`  ·  自动生成(run-all.sh → aggregate.py)

**硬断言合计** ✅ 37 pass · ❌ 10 fail · ⏭️ 1 skip  → 终局:🔴 有硬失败

| 场景 | 状态 | 硬断言 P/F/S | judge 正确/易用/预期 | judge 总评 |
|---|---|---|---|---|
| s0 | 🟢 ran | 5/0/0 | 5/4/4 | 核心安装与初始化流程完整可用，但新用户引导缺乏真实交互示例，上手路径略显抽象。 |
| s1 | 🔴 ran | 5/4/0 | 2/2/1 | 系统分析能力清晰但执行链断裂:咨询-启用-落盘的关键环节(CONSULT/ENABLE/DEPOSIT/PROMOTE)均失败,用户最终未获 |
| s2 | 🔴 ran | 6/3/0 | 2/2/2 | 座舱依赖建模与状态转移正常,但卡落板不全(0/3匹配)、本机未执行、文件未还原净,核心工作流不可用。 |
| s3 | 🔴 ran | 2/3/0 | 2/2/1 | 核心数据采集与消费链路完全未生效，仅清理与计数机制可用，未达成一人公司 AI 操作系统的基础数据闭环。 |
| s4 | 🟢 ran | 4/0/0 | 5/3/4 | 核心功能链全部跑通且数据一致，但用户无法感知内部状态与结果，体验偏黑盒。 |
| s5 | 🟢 ran | 4/0/0 | 5/3/5 | 隔离与切换功能全部正确实现，但用户无法感知隔离状态与切换结果，体验偏黑盒。 |
| s7 | 🟢 ran | 4/0/0 | 5/3/5 | 权限隔离和多身份协作核心目标达成,但权限被拦后缺乏降级提示、多卡操作流程需优化。 |
| s8 | 🟢 ran | 3/0/1 | 4/3/3 | 核心通知和清理自动化成功,但手机审批需人工操作导致流程不完全自动化。 |
| s9 | 🟢 ran | 4/0/0 | 5/3/5 | 核心变更、漂移检测、同步收敛与回滚能力均通过，但交互过程透明度不足，用户难以感知状态变化。 |

## ❌ 硬失败明细(需人工确认是缺陷还是测试问题)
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
- **s1/S1_DEPOSIT** — 没走 learn_deposit
- **s1/S1_PROMOTE** — 显式确认后仍未落盘,见 S1_PROMOTE.md
- **s2/S2_PLAN_EXPLICIT** — 落卡不全(匹配 0/3),见 S2_PLAN_EXPLICIT.md
- **s2/S2_CLAIM_LOCAL** — 本机 CC 未见完成①②任一,见 S2_CLAIM_LOCAL.md
- **s2/S2_CLEANUP** — 文件还原不净: M array/scatter_sorted_array/scatter.cc
 M array/search_in_rotated_sorted_array/search.cc
?? array/maximum_subarray/
?? string/longest_palindrome/
?? string/valid_parentheses/
- **s3/S3_SRC_MANUAL** — 手动源未见落卡,见 S3_SRC_MANUAL.log
- **s3/S3_SRC_CRON** — cron 源未见落卡,见 S3_SRC_CRON.log
- **s3/S3_LOOP_CONSUME** — done_n=0 empty_retreat=1,见 S3_LOOP_CONSUME-*.log

> 硬断言 = Zone-0 客观事实(权威)。judge 分 = 独立跨-provider 模型的软体验评估(参考)。
> 结构性人门(硬门有效性 / 手机物理审批 / 新手视角)不在自动化覆盖内,相关步骤记为 skip。
