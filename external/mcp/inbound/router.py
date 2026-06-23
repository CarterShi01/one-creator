"""inbound · router —— 入站路由 + 能力网格(ADR 0043)。

一条 IM 消息进来:认证(信任门)→ 分级(trust)→ 分类(plan_mode/workflow/risk)→ 选能力包
(bundle profile)→ 执行门(auto/hitl)。声明式 `policy.yaml` 是唯一真相;本模块**只跑匹配,
不自造引擎** —— 资源匹配交 roster_v2.selector、规划交 plan_tools.prepare_goal、面门交 surface。

形态(业界源码级核实,见 ADR 0043 §业界对照):
  · 访问控制门 = LangBot bansess(whitelist/blacklist,group_*/person_*/<id>)
  · 有序首匹配路由 + 兜底 = LangBot resolve_pipeline_uuid(rule 首匹配胜,default 兜底,__discard__ 丢弃)
  · 选 bundle = 选目标自带能力 = OpenClaw 选 agent / LangBot 选 pipeline(不自造 per-message ACL)
  · 信任梯子 = CSA L1只读→L4自治;安全不变式 = Meta Rule-of-Two(不可信来源不自治)
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_IM = os.environ.get("OC_INBOUND_IM", "feishu")


def _policy_path():
    p = os.environ.get("OC_INBOUND_POLICY")
    if p:
        return p
    real = os.path.join(HERE, "policy.yaml")
    return real if os.path.isfile(real) else os.path.join(HERE, "policy.example.yaml")


def load_policy(path=None):
    import yaml
    with open(path or _policy_path(), encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


# ── 来源/内容提取 ──────────────────────────────────────────────────────────────
def _source(item):
    return (str(item.get("im") or DEFAULT_IM),
            str(item.get("chat_id") or ""),
            str(item.get("sender") or ""))


def _has_image(item):
    return bool(item.get("image_files") or item.get("image_refs"))


def _haystack(item):
    return ((item.get("text") or "") + " " + " ".join(item.get("links") or [])).lower()


# ── 匹配原语 ────────────────────────────────────────────────────────────────────
def _match_source(rule, im, chat_id, sender):
    """rule 里出现的 im/chat_id/sender 字段必须全等(缺省字段=不约束);{}=兜底全匹配。"""
    if "im" in rule and str(rule["im"]) != im:
        return False
    if "chat_id" in rule and str(rule["chat_id"]) != chat_id:
        return False
    if "sender" in rule and str(rule["sender"]) != sender:
        return False
    return True


def _access_allowed(policy, im, chat_id, sender):
    ac = policy.get("access_control") or {}
    mode = (ac.get("mode") or "whitelist").lower()
    lst = ac.get("list") or []
    keys = {f"{im}:{chat_id}", f"{im}:{chat_id}/{sender}", f"{im}:*"}
    hit = any(k in lst for k in keys)
    if mode == "whitelist":
        return hit            # 白名单:命中才放行
    return not hit            # 黑名单:命中即拒


def _trust(policy, im, chat_id, sender):
    for rule in policy.get("trust_tiers") or []:
        if _match_source(rule.get("match") or {}, im, chat_id, sender):
            return rule.get("trust", "untrusted")
    return "untrusted"


def _route_content(policy, item):
    """有序首匹配:has_image / contains_any / {} 兜底 → (plan_mode, workflow, risk)。"""
    hay = _haystack(item)
    img = _has_image(item)
    for rule in policy.get("routes") or []:
        m = rule.get("match") or {}
        if "has_image" in m and bool(m["has_image"]) != img:
            continue
        if "contains_any" in m and not any(str(s).lower() in hay for s in m["contains_any"]):
            continue
        return rule.get("plan_mode", "dynamic"), rule.get("workflow"), rule.get("risk", "medium")
    return "dynamic", None, "medium"   # 无 routes → 兜底现场规划


def _gate(policy, trust, risk):
    g = (policy.get("gate") or {}).get(trust) or {}
    decision = g.get(risk, "hitl")
    # Rule-of-Two(保守式):不可信来源一律 hitl,覆盖 auto
    r2 = policy.get("rule_of_two") or {}
    if r2.get("enforce") and trust in (r2.get("untrusted_tiers") or ["untrusted"]):
        decision = "hitl"
    return decision


# ── 入口 ────────────────────────────────────────────────────────────────────────
def route(item, policy=None):
    """item(inbox JSON)→ 路由决策 dict。消费者据它决定:丢弃 / 固定流 / 现场规划 + 门。"""
    policy = policy if policy is not None else load_policy()
    im, chat_id, sender = _source(item)

    if not _access_allowed(policy, im, chat_id, sender):
        return {"action": "discard", "reason": f"access-control 拒绝 {im}:{chat_id}/{sender}"}

    trust = _trust(policy, im, chat_id, sender)
    plan_mode, workflow, risk = _route_content(policy, item)
    bundle = (policy.get("bundles") or {}).get(trust, "researcher")
    gate = _gate(policy, trust, risk)

    return {
        "action": "process",
        "trust": trust,
        "plan_mode": plan_mode,      # fixed | dynamic
        "workflow": workflow,        # fixed 时的流名
        "bundle": bundle,            # 能力包 profile(= 路由目标)
        "risk": risk,                # low | medium | high
        "gate": gate,                # auto | hitl
        "reason": f"trust={trust} mode={plan_mode} risk={risk} gate={gate} bundle={bundle}",
    }
