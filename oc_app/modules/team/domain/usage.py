"""Pure Team resource-usage envelope and aggregation policy."""

from __future__ import annotations


FAIL_OUTCOMES = frozenset(
    {"error", "crashed", "timed_out", "gave_up", "fail", "failed", "blocked"}
)
FUNNEL_KINDS = frozenset(
    {"learn_deposit", "reflect_run", "skill_candidate", "skill_promoted"}
)
METERED = {
    "role": "联邦自看板(交易权威,永不进账本);修剪决策的主语",
    "skill": "脑内 .usage.json + 手内 OTel 两探头;promote/退役决策靠它",
    "mcp": "leaf-mcp 经网关 prometheus scrape;下线决策",
}
NOT_METERED = {
    "cc-plugin": "物化成 CC 内 skill/command,价值已透 skill 激活显形;单独计=重复",
    "command": "plumbing,全局少量;去留是设计判断非数据判断",
    "hook": "plumbing,全局少量;去留是设计判断非数据判断",
}
ROLE_KIND = "role"


def usage_event(*, name: str, now: int, kind: str | None = None,
                hand: str | None = None, outcome: str | None = None,
                count: int = 1, user: str | None = None) -> dict | None:
    """Build the metadata-only append envelope; invalid/empty input is ignored."""
    if not str(name or "").strip() or isinstance(count, bool):
        return None
    try:
        amount = int(count)
    except (TypeError, ValueError):
        return None
    if amount <= 0:
        return None
    event = {"ts": int(now), "name": str(name)}
    for key, value in (("kind", kind), ("hand", hand), ("user", user),
                       ("outcome", outcome)):
        if value:
            event[key] = str(value)
    if amount != 1:
        event["count"] = amount
    return event


def aggregate_usage(events, *, kinds=None) -> dict[str, int]:
    """Aggregate successful resource activations without conflating funnel events."""
    counts: dict[str, int] = {}
    for event in events:
        if kinds is None and event.get("kind") in FUNNEL_KINDS:
            continue
        if event.get("outcome") in FAIL_OUTCOMES:
            continue
        name = str(event.get("name") or "")
        if name:
            counts[name] = counts.get(name, 0) + int(event.get("count", 1))
    return counts


__all__ = [
    "FAIL_OUTCOMES", "FUNNEL_KINDS", "METERED", "NOT_METERED", "ROLE_KIND",
    "aggregate_usage", "usage_event",
]
