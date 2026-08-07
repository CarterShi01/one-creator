"""Use case: summarize harvest metadata for a WorkItem."""

import glob
import os


def run(service, manifest):
    """关单汇总(ADR 0085 ④):这单产生了什么 + 哪些留长期。"""
    summary = {"documents": [], "harvest": {}, "pending": [],
               "long_term_count": 0, "blocking": False}
    state = service.context_state(manifest)
    summary["root_ref"] = state["root_ref"]
    unit = state.get("unit")
    if not unit or not os.path.isdir(unit):
        summary["reason"] = state.get("reason")
        return summary
    if not os.path.isdir(unit):
        summary["reason"] = state.get("reason")
        return summary
    grouped = {name: [] for name in service.HARVEST_DESTINATIONS}
    for path in sorted(glob.glob(os.path.join(unit, "**", "*.md"), recursive=True)):
        front = service._frontmatter(path)
        if not front:
            continue
        name = os.path.relpath(path, unit).replace(os.sep, "/")
        entries = [e for e in (front.get("harvest") or []) if isinstance(e, str)]
        summary["documents"].append({"file": name, "doc": front.get("doc"),
                                     "status": front.get("status"),
                                     "harvest_count": len(entries)})
        if front.get("status") not in ("done", "integrated") and not entries:
            # 还没走到收割那一步 —— 报出来,但不拦。
            summary["pending"].append("%s(status=%s)" % (name, front.get("status")))
        for entry in entries:
            destination, _, body = entry.partition(":")
            grouped.setdefault(destination.strip(), []).append(
                {"file": name, "note": body.strip()})
    summary["harvest"] = {k: v for k, v in grouped.items() if v}
    summary["long_term_count"] = sum(
        len(grouped.get(name) or []) for name in service.LONG_TERM)
    return summary
