"""brain-mcp · think tools — Hermes reasoning on engine ① (LKEAP), exposed to CC.

ADR 0002, slice 3. This is the FIRST place brain-mcp actually *thinks*: it sends a
prompt to the brain's own non-Anthropic LLM (Tencent LKEAP via the local
cli-proxy-api router) and returns structured reasoning. It is what lets the cheap
brain (①) FRONT-LOAD work — decompose goals + route tasks — so the founder's
in-loop CC time (② flat Max) is pure leverage, not from-scratch thinking.

COST / SAFETY DISCIPLINE (ADR 0002 — the whole point of this slice):
  - These tools reason on **engine ① only**: the router at cli-proxy-api → LKEAP.
    That pool is cheap, non-Anthropic, and OUTSIDE the 6-15 metered/ban domain.
  - They must **NEVER** hit Anthropic or spawn `claude -p` (③). `_guard_engine_one`
    refuses an Anthropic base_url or a claude* model as a hard backstop.
  - These tools are PURE REASONING: they return a plan/decision and write NOTHING.
    Staging the plan into kanban cards is a separate Zone-0 step (kanban_* tools),
    kept apart so "think (①)" and "data op (Zone 0)" never blur.

The LLM call is injectable (`chat=` / module `router_chat`) so the offline
selftest runs deterministically with a fake — no network, no spend.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

# Engine ① (LKEAP via local router). Overridable by env for other deployments,
# but the defaults are the in-container brain LLM. See ADR 0002 §三引擎.
DEFAULT_BASE_URL = os.environ.get("OC_BRAIN_LLM_BASE_URL", "http://cli-proxy-api:8317")
DEFAULT_API_KEY = os.environ.get("OC_BRAIN_LLM_API_KEY", "local-router-key")
DEFAULT_MODEL = os.environ.get("OC_BRAIN_LLM_MODEL", "tc-code")

# The 7 permanent HITL hard gates (docs/hitl-governance.md). decompose_goal marks
# any subtask that trips one so the founder's attention is reserved for exactly these.
HARD_GATES = [
    "对外发送(代你给外部发消息/邮件/发布)",
    "花钱(下单/付款/计费操作)",
    "删除数据(不可恢复的删除/覆盖)",
    "改凭证(密钥/令牌/密码/权限)",
    "改运行栈/上线(部署、重启服务、改生产配置)",
    "不可逆动作(无法回滚)",
    "拿不准/越权(超出明确授权范围)",
]

# Coarse default roles for route_task when the caller passes none. The real roster
# (team/*.yaml, 23×11) is slice 4; here routing reasons over whatever roles it's given.
DEFAULT_ROLES = ["architect", "dev", "devops", "qa", "security",
                 "pm", "researcher", "writer"]


class LLMError(Exception):
    """Raised when the engine-① call fails or returns something unusable."""


def _guard_engine_one(base_url, model):
    """Hard backstop for ADR 0002: think tools reason on ① (LKEAP/non-Anthropic) ONLY.
    Refuse an Anthropic endpoint or a claude* model so a misconfig can never silently
    route thinking through ③ (metered + ban-exposed)."""
    host = (urllib.parse.urlsplit(base_url).hostname or "").lower()
    if "anthropic" in host:
        raise LLMError(
            f"refusing: base_url host '{host}' is Anthropic — think tools must run "
            "on engine ① (LKEAP/router), never ③.")
    if model.lower().startswith("claude"):
        raise LLMError(
            f"refusing: model '{model}' is an Anthropic model — think tools must run "
            "on engine ① (non-Anthropic), never ③.")


def router_chat(messages, *, base_url=None, api_key=None, model=None,
                temperature=0.2, timeout=120):
    """Send a chat completion to engine ① and return the assistant text.

    Plain stdlib (urllib) so brain-mcp stays dependency-light; mirrors the
    production webui pure-chat call (vendor/hermes-webui/api/pure_chat.py).
    """
    base_url = base_url or DEFAULT_BASE_URL
    api_key = api_key or DEFAULT_API_KEY
    model = model or DEFAULT_MODEL
    _guard_engine_one(base_url, model)
    url = base_url.rstrip("/") + "/v1/chat/completions"
    payload = {"model": model, "messages": messages,
               "temperature": temperature, "stream": False}
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {api_key}"},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise LLMError(f"engine-① router call failed: {e}") from e
    except json.JSONDecodeError as e:
        raise LLMError(f"engine-① returned non-JSON HTTP body: {e}") from e
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as e:
        raise LLMError(f"unexpected router response shape: {str(data)[:300]}") from e


def _extract_json(text):
    """Parse a JSON object/array out of model output, tolerating ``` fences / prose."""
    s = (text or "").strip()
    if s.startswith("```"):
        # drop the opening fence (``` or ```json) and the trailing fence
        inner = s[3:]
        if inner[:4].lower() == "json":
            inner = inner[4:]
        if "```" in inner:
            inner = inner[:inner.rfind("```")]
        s = inner.strip()
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        pass
    for open_c, close_c in (("{", "}"), ("[", "]")):
        i, j = s.find(open_c), s.rfind(close_c)
        if i != -1 and j > i:
            try:
                return json.loads(s[i:j + 1])
            except json.JSONDecodeError:
                continue
    raise LLMError(f"could not parse JSON from model output: {(text or '')[:200]}")


_DECOMPOSE_SYS = (
    "你是 one-creator 的规划大脑(在便宜的非 Anthropic 引擎上思考)。把一个高层目标拆成"
    "有序、依赖清晰的子任务,让执行者(交互式 Claude Code)能逐张拉卡执行。\n"
    "规则:\n"
    "- 每个子任务要可独立交付、有验收标准。\n"
    "- 用 depends_on 列出它依赖的前序子任务的 seq 编号(从 1 开始;无依赖填 [])。\n"
    "- 若子任务会触发以下任一『HITL 硬门』,把 hitl_gate 设为 true:\n  "
    + ";".join(HARD_GATES) + "\n"
    "- role 从给定角色里挑一个最合适的。\n"
    "只输出一个 JSON 对象,形如:"
    '{"subtasks":[{"title":..,"rationale":..,"role":..,"depends_on":[..],'
    '"hitl_gate":true|false,"acceptance":..}]} —— 不要任何额外文字或解释。'
)

_ROUTE_SYS = (
    "你是 one-creator 的路由大脑(在便宜的非 Anthropic 引擎上思考)。给一个任务,决定:"
    "(1) 派给哪个角色;(2) 用哪个执行引擎;(3) 是否撞 HITL 硬门。\n"
    "引擎只能从这三个里选(ADR 0002):\n"
    "- '①-hermes-think':纯思考/拆解/路由/蒸馏 —— 跑在便宜的 LKEAP。\n"
    "- '②-interactive-cc':要真执行(写代码/多文件/操作手) —— 跑在交互式 Claude Code(创始人在环)。\n"
    "- '③-headless-AVOID':无人值守 headless —— 默认禁用(贵 + 封号风险),除非创始人显式开。\n"
    "默认:动脑→①,动手→②,几乎永远不要 ③。\n"
    "若任务触发以下任一硬门则 hitl_gate=true:" + ";".join(HARD_GATES) + "\n"
    "只输出一个 JSON 对象:"
    '{"assignee_role":..,"engine":"①-hermes-think|②-interactive-cc|③-headless-AVOID",'
    '"hitl_gate":true|false,"gate":..|null,"rationale":..} —— 不要额外文字。'
)


def decompose_goal(goal, context=None, roles=None, max_subtasks=8, *, chat=None):
    """Break a high-level GOAL into ordered, dependency-aware subtasks (reasons on ①).

    PURE reasoning — returns the plan, writes nothing. Hand the returned subtasks to
    the kanban_* tools to stage cards. Each subtask: seq, title, rationale, role,
    depends_on (seq numbers), hitl_gate (trips a 7-hard-gate), acceptance.
    """
    if not goal or not goal.strip():
        return {"error": "empty goal"}
    chat = chat or router_chat
    roles = roles or DEFAULT_ROLES
    user = f"目标:{goal.strip()}\n可选角色:{', '.join(roles)}\n最多 {max_subtasks} 个子任务。"
    if context:
        user += f"\n背景上下文:{context}"
    try:
        raw = chat([{"role": "system", "content": _DECOMPOSE_SYS},
                    {"role": "user", "content": user}])
        plan = _extract_json(raw)
    except LLMError as e:
        return {"error": str(e)}
    subtasks = plan.get("subtasks") if isinstance(plan, dict) else plan
    if not isinstance(subtasks, list):
        return {"error": "model did not return a subtask list",
                "raw": (raw or "")[:500]}
    norm = []
    for i, st in enumerate(subtasks[:max_subtasks], 1):
        if not isinstance(st, dict):
            continue
        norm.append({
            "seq": i,
            "title": str(st.get("title", "")).strip(),
            "rationale": str(st.get("rationale", "")).strip(),
            "role": st.get("role") or st.get("assignee"),
            "depends_on": st.get("depends_on") or [],
            "hitl_gate": bool(st.get("hitl_gate", False)),
            "acceptance": st.get("acceptance") or st.get("acceptance_criteria"),
        })
    return {"goal": goal.strip(), "count": len(norm), "subtasks": norm}


def route_task(task, roles=None, *, chat=None):
    """Route a TASK to a role + recommend execution engine + flag HITL (reasons on ①).

    `task` may be a string (title) or a dict with title/body. Engine recommendation
    follows ADR 0002: think→①, execute→② interactive CC, ③ avoided for routine.
    """
    if isinstance(task, dict):
        title = str(task.get("title", "")).strip()
        body = str(task.get("body", "")).strip()
    else:
        title, body = str(task or "").strip(), ""
    if not title:
        return {"error": "empty task"}
    chat = chat or router_chat
    roles = roles or DEFAULT_ROLES
    user = f"任务标题:{title}"
    if body:
        user += f"\n任务详情:{body}"
    user += f"\n可选角色:{', '.join(roles)}"
    try:
        raw = chat([{"role": "system", "content": _ROUTE_SYS},
                    {"role": "user", "content": user}])
        d = _extract_json(raw)
    except LLMError as e:
        return {"error": str(e)}
    if not isinstance(d, dict):
        return {"error": "model did not return a routing object", "raw": (raw or "")[:500]}
    return {
        "task": title,
        "assignee_role": d.get("assignee_role") or d.get("role"),
        "engine": d.get("engine"),
        "hitl_gate": bool(d.get("hitl_gate", False)),
        "gate": d.get("gate"),
        "rationale": str(d.get("rationale", "")).strip(),
    }
