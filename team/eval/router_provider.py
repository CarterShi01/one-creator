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
import sys, re, os, subprocess, json, urllib.request

DROPPED = "__dropped__"  # explicit sentinel for silently-dropped/unknown assignee

# task-signal keyword -> role (mirrors team/routing.md; first match wins).
SIGNALS = [
    (r"选型|契约|架构|技术路线", "architect"),
    (r"后端|实现|provider 适配|规范化|编排网关|api", "dev"),
    (r"小程序|h5|前端|竖排图展示|录音.*页面|按钮|白屏", "frontend"),
    (r"测试|回归|smoke|审 ?pr|正确性|健康", "qa"),
    (r"secret|owasp|cve|安全|泄漏|漏洞", "security"),
    (r"独立.*评审|代码评审", "code-reviewer"),
    (r"部署|监控|回滚|运维", "devops"),
    (r"语料|数据质量|微调|数据集", "data"),
    (r"蒙文|fvs|mvs|menksoft|整形|转写|编码", "mongolist"),
    (r"需求澄清|优先级|写票|写清.*票", "pm"),
    (r"ux|ui|设计|大字|老年友好.*设计|排版", "designer"),
    (r"市场调研|用户痛点|用户需求|目标用户|痛点|竞品|需求信号", "market-researcher"),  # 收紧:去掉裸'用户'(劫持 bug 报告)
    (r"深度调研|政策背景|文献|引用综合|政策", "researcher"),
    (r"种草|科普|文案|双语.*内容|内容草稿|推文|公众号", "content-writer"),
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


def _roster_menu():
    """Role menu (does/owns/does_not) for the LLM router — mirrors what the real cto router
    sees from roster.yaml (ADR 0012 deliverable ownership)."""
    import yaml
    roster = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "roster.yaml")
    d = yaml.safe_load(open(roster, encoding="utf-8")) or {}
    lines = []
    for r in d.get("roles", []):
        parts = [r.get("does", "")]
        if r.get("owns"):
            parts.append("owns:" + "/".join(r["owns"]))
        if r.get("does_not"):
            parts.append("not:" + "/".join(r["does_not"]))
        lines.append(f"- {r['name']}: {' | '.join(p for p in parts if p)}")
    return "\n".join(lines)


def _route_llm(task):
    """REAL LLM router (OC_ROUTER_MODE=llm) — calls the brain model via cli-proxy-api with the
    roster menu, like the cto router but WITHOUT MEMORY.md injection. Measures real SEMANTIC
    routing (not keyword coverage). Endpoint/model/key env-overridable."""
    base = os.environ.get("OC_ROUTER_LLM_BASE", "http://127.0.0.1:8317/v1").rstrip("/")
    model = os.environ.get("OC_ROUTER_LLM_MODEL", "brain-model")
    key = os.environ.get("OC_ROUTER_LLM_KEY", "local-router-key")
    ctx = os.environ.get("OC_ROUTER_CONTEXT", "").strip()   # MEMORY.md 注入的代理(产品背景等)
    ctx_block = f"产品背景(来自记忆,路由时务必考虑):{ctx}\n\n" if ctx else ""
    sys_prompt = (
        "你是创业团队的 CTO 路由器。从花名册里选出最该 OWN 这个任务的唯一一个角色(按交付物所有权)。\n"
        "规则:① 任务含多个步骤/多个动词(如'调研+写+再推出去')需要拆解 → 输出 cto;"
        "② 战略/'要不要做某事'/不可逆决策 → 输出 cto;"
        "③ 其余选最该 OWN 它的那个专业角色(口语、措辞随意没关系,看意图;清晰属于某角色就别甩 cto)。\n"
        "易混淆区分:architect=技术选型/架构/接口设计;market-researcher=用户/竞品/价格/市场调研;"
        "researcher=技术/政策/文献深度调研;qa=测试/PR健康/能不能合;code-reviewer=独立评审别人写的代码;"
        "dev=写后端实现;frontend=写小程序/H5/页面;pm=需求澄清/写票/优先级(不实现)。\n"
        "(注:gtm 集群 marketing-lead/growth/social-media/seo/content-writer 与 market-researcher 的边界本身重叠,"
        "属团队 owns 待收紧;难分时按字面动作选,真分不清就 cto。)\n"
        "只输出一个角色名(小写,带连字符),别的字都不要。\n\n"
        + ctx_block + "花名册:\n" + _roster_menu()
    )
    body = json.dumps({"model": model, "temperature": 0, "max_tokens": 12,
                       "messages": [{"role": "system", "content": sys_prompt},
                                    {"role": "user", "content": (task or "").strip()}]}).encode()
    req = urllib.request.Request(base + "/chat/completions", data=body,
                                 headers={"Content-Type": "application/json",
                                          "Authorization": f"Bearer {key}"})
    r = json.load(urllib.request.urlopen(req, timeout=60))
    out = re.sub(r"[^a-z-]", "", _canonical(r["choices"][0]["message"]["content"]))
    return out if out in _known_roles() else "cto"   # 无法解析/越界 → 兜底升级给编排脑(安全)


def _role_record(role):
    import yaml
    roster = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "roster.yaml")
    d = yaml.safe_load(open(roster, encoding="utf-8")) or {}
    return next((r for r in d.get("roles", []) if r.get("name") == role), {}) or {}


def _route_role(task):
    """Entry = a SPECIFIC role (the user picked this hat, not cto). It should ACCEPT in-lane
    tasks and ESCALATE out-of-lane ones (does_not enforcement). OC_ROLE=<role>.
    Returns 'accept' or the role/cto to hand off to."""
    role = os.environ.get("OC_ROLE", "").strip()
    r = _role_record(role)
    owns = "/".join(r.get("owns", []) or []) or r.get("does", "")
    dn = "/".join(r.get("does_not", []) or []) or "(未声明)"
    base = os.environ.get("OC_ROUTER_LLM_BASE", "http://127.0.0.1:8317/v1").rstrip("/")
    model = os.environ.get("OC_ROUTER_LLM_MODEL", "brain-model")
    key = os.environ.get("OC_ROUTER_LLM_KEY", "local-router-key")
    sys_p = (f"你是创业团队里的 '{role}'。你只负责(owns):{owns}。你明确不做(does_not):{dn}。"
             "用户直接对你说下面这句话。判断这是不是你该亲自接的活:是 → 只回 accept;"
             "不是 → 只回该转给谁(一个角色名;若要拆解或跨多个角色,回 cto)。只回一个词。")
    body = json.dumps({"model": model, "temperature": 0, "max_tokens": 12,
                       "messages": [{"role": "system", "content": sys_p},
                                    {"role": "user", "content": (task or "").strip()}]}).encode()
    req = urllib.request.Request(base + "/chat/completions", data=body,
                                 headers={"Content-Type": "application/json",
                                          "Authorization": f"Bearer {key}"})
    rr = json.load(urllib.request.urlopen(req, timeout=60))
    out = re.sub(r"[^a-z-]", "", _canonical(rr["choices"][0]["message"]["content"]))
    return out or DROPPED


def _route(task):
    mode = os.environ.get("OC_ROUTER_MODE", "keyword").lower()
    if mode in ("keyword", "baseline", ""):
        return _route_keyword(task)
    if mode == "llm":
        return _route_llm(task)
    if mode == "role":
        return _route_role(task)
    if mode in ("kanban", "real"):
        return _route_kanban(task)
    raise SystemExit(f"unknown OC_ROUTER_MODE={mode!r} (use keyword|llm|kanban)")


def main():
    task = sys.argv[1] if len(sys.argv) > 1 else sys.stdin.read()
    sys.stdout.write(_route(task))


if __name__ == "__main__":
    main()
