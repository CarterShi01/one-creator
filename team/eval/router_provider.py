#!/usr/bin/env python3
"""promptfoo exec provider — the CTO router under test.

promptfoo calls:  python3 router_provider.py "<task text>"
We print ONE token: the chosen role. promptfoo asserts it equals expected_role.

⚠️ BASELINE ONLY: this routes by routing.md keyword signals so the eval pipeline
runs end-to-end today (no Hermes needed) and the confusion matrix is real.
Before真正校准, REPLACE _route() with a call to the actual Hermes cto router
(its API / kanban dispatch) so you evaluate the real routing path, not this proxy.
"""
import sys, re

# task-signal keyword -> role (mirrors team/routing.md; first match wins).
SIGNALS = [
    (r"选型|契约|架构|技术路线", "architect"),
    (r"后端|实现|provider 适配|规范化|编排网关|api", "dev"),
    (r"小程序|h5|前端|竖排图展示|录音.*页面", "frontend"),
    (r"测试|回归|smoke|审 ?pr|正确性|健康", "qa"),
    (r"secret|owasp|cve|安全|泄漏", "security"),
    (r"独立.*评审|代码评审", "code-reviewer"),
    (r"部署|监控|回滚|运维", "devops"),
    (r"语料|数据质量|微调|数据集", "data"),
    (r"蒙文|fvs|mvs|menksoft|整形|转写|编码", "mongolist"),
    (r"需求澄清|优先级|写票|写清.*票", "pm"),
    (r"ux|ui|设计|大字|老年友好.*设计|排版", "designer"),
    (r"市场|用户|痛点|竞品|需求信号", "market-researcher"),
    (r"深度调研|政策背景|文献|引用综合", "researcher"),
    (r"种草|科普|文案|双语.*内容|内容草稿", "content-writer"),
    (r"品牌定位|营销策略|渠道统筹", "marketing-lead"),
    (r"seo|aso|关键词|应用商店", "seo"),
    (r"小红书|抖音|视频号|公众号.*运营|社媒", "social-media"),
    (r"漏斗|裂变|留存|增长实验", "growth"),
    (r"成本|定价|runway|融资|财务", "finance"),
    (r"客服|意图分类|回复草稿|工单", "support"),
    (r"拆.*目标|派.*看板|路由|日报|升级", "cto"),
]


def _route(task: str) -> str:
    t = (task or "").lower()
    for pat, role in SIGNALS:
        if re.search(pat, t):
            return role
    return "cto"  # default: escalate to orchestrator


def main() -> None:
    task = sys.argv[1] if len(sys.argv) > 1 else sys.stdin.read()
    sys.stdout.write(_route(task))


if __name__ == "__main__":
    main()
