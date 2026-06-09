#!/usr/bin/env python3
"""promptfoo exec provider — the CTO router under test.

promptfoo calls:  python3 router_provider.py "<task text>"
We print ONE token: the chosen role. promptfoo asserts it equals expected_role.

TWO MODES (env OC_ROUTER_MODE):
  - keyword  (default): route by routing.md keyword SIGNALS so the pipeline runs
    end-to-end today with no Hermes needed. This is a BASELINE PROXY — it has no
    memory, so it measures keyword coverage, NOT the real (memory-bearing) router.
    Keep eval-summary "sample": true while in this mode.
  - kanban   (real path, §6.0 contract): shell out to the real Hermes cto router
    via OC_ROUTER_CMD (a decompose→assign path) and read back the chosen assignee.
    This evaluates the true routing path (with MEMORY.md injection). Flip
    eval-summary "sample" to false once this mode is wired to a live runtime.

§6.0 contract:  {task: str} -> {assignee: str}
The real dispatcher SILENTLY DROPS an unknown assignee (routing.md guard), so the
adapter maps "empty / unknown role" to the explicit sentinel DROPPED instead of an
empty string — otherwise the eval would misread a drop as a blank answer.
"""
import sys, re, os, subprocess

DROPPED = "__dropped__"  # explicit sentinel for silently-dropped/unknown assignee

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


def _known_roles():
    """Roles declared in team/roster.yaml — used to map unknown -> DROPPED."""
    roster = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "..", "roster.yaml")
    roles = set()
    try:
        with open(roster, encoding="utf-8") as fh:
            for line in fh:
                m = re.match(r"\s*-\s*name:\s*([a-z0-9-]+)", line)
                if m:
                    roles.add(m.group(1))
    except OSError:
        pass
    # Fall back to the SIGNALS roles if roster is unreadable.
    roles |= {role for _, role in SIGNALS}
    return roles


def _route_keyword(task):
    t = (task or "").lower()
    for pat, role in SIGNALS:
        if re.search(pat, t):
            return role
    return "cto"  # default: escalate to orchestrator


def _route_kanban(task):
    """Real path (§6.0): shell out to the live router, read back the assignee.

    OC_ROUTER_CMD is a shell command template; {task} is substituted, or the task
    is passed as the final argv / on stdin. It must print the chosen assignee.
    Unknown / empty -> DROPPED sentinel (mirrors dispatcher silently dropping it).
    """
    cmd = os.environ.get("OC_ROUTER_CMD")
    if not cmd:
        raise SystemExit(
            "OC_ROUTER_MODE=kanban but OC_ROUTER_CMD is unset. Set it to the real "
            "Hermes router invocation, e.g.\n"
            "  export OC_ROUTER_CMD='python3 -m hermes_cli.kanban_decompose --assign-only --task {task}'\n"
            "(see report §6.0). Refusing to silently fall back to the keyword proxy."
        )
    shell_cmd = cmd.replace("{task}", _shquote(task)) if "{task}" in cmd else cmd
    proc = subprocess.run(
        shell_cmd, shell=True, input=(task if "{task}" not in cmd else None),
        capture_output=True, text=True,
    )
    assignee = (proc.stdout or "").strip().splitlines()[-1].strip() if proc.stdout.strip() else ""
    assignee = _canonical(assignee)
    if not assignee or assignee not in _known_roles():
        return DROPPED
    return assignee


def _canonical(name):
    """Light assignee normalisation (mirrors kanban_db _canonical_assignee)."""
    return (name or "").strip().lower().lstrip("@").replace("_", "-")


def _shquote(s):
    return "'" + (s or "").replace("'", "'\\''") + "'"


def _route(task):
    mode = os.environ.get("OC_ROUTER_MODE", "keyword").lower()
    if mode in ("keyword", "baseline", ""):
        return _route_keyword(task)
    if mode in ("kanban", "real"):
        return _route_kanban(task)
    raise SystemExit(f"unknown OC_ROUTER_MODE={mode!r} (use keyword|kanban)")


def main():
    task = sys.argv[1] if len(sys.argv) > 1 else sys.stdin.read()
    sys.stdout.write(_route(task))


if __name__ == "__main__":
    main()
