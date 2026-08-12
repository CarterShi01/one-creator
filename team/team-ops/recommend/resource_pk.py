#!/usr/bin/env python3
"""Resource pick: given several candidates of the same kind, which one?

Not a static structural question but a runtime choice: given a need and a set of
same-kind candidate resources, score and rank them by relevance to the need plus
adoption (how many roles bind it — an evidence of having been vetted). Reuses
consult's word/bigram matching plus roster binding counts; a deterministic pure
function, no LLM.

Orthogonal to team-consult, which recommends who does the work — this picks which
piece of equipment among equivalents.

CLI:
  resource_pk.py "<need>" --kind skill [--top 5]
  resource_pk.py --selftest
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_TEAM = HERE                                            # walk up to team/, depth-independent
while os.path.basename(_TEAM) != "team" and _TEAM != os.path.dirname(_TEAM):
    _TEAM = os.path.dirname(_TEAM)
sys.path.insert(0, _TEAM)   # through materialize's public gate, never its internals
from materialize import api  # noqa: E402
rres = api.resolver
oc_usage = api.usage  # measured usage is the popcon evidence

_STOP = frozenset("的 了 和 与 或 一个 帮 做 需要 想 要 谁 该 用 这 那 a an the to of for and or".split())


def _bigrams(text):
    s = re.sub(r"\s+", "", (text or "").lower())
    return {s[i:i + 2] for i in range(len(s) - 1) if any("一" <= c <= "鿿" for c in s[i:i + 2])}


def _relevance(query, hay):
    """The relevance of query against hay (name+description): a whole-word hit weighted
    ×3, falling back to bigram overlap."""
    words = [w for w in re.split(r"[\s,，。、:：;；/()()]+", query.lower()) if len(w) >= 2 and w not in _STOP]
    word_hits = sum(1 for w in words if w in hay.lower())
    return word_hits * 3 + len(_bigrams(query) & _bigrams(hay))


def adoption_counts(roster, registry=None):
    """How many roles resolve to each resource: the binding count as adoption, a
    vetted-by-use signal. {name: count}."""
    counts = {}
    for role in roster.get("roles", []) or []:
        res = rres.resolve_resources(role, roster, registry)
        for names in res.values():
            for n in names:
                counts[n] = counts.get(n, 0) + 1
    return counts


def _popularity(name, usage, tier):
    """The popcon signal: the declared tier prior is a floor, and measured usage can
    only raise popularity, never lower it. Monotonic: more use never scores below
    less use, and usage is capped to prevent runaway growth."""
    measured = min(usage.get(name, 0), 10)
    prior = max(0, 3 - tier) if isinstance(tier, int) else 0
    return max(measured, prior)


def pk(query, kind, roster=None, registry=None, top=5, usage=None):
    """Rank same-kind candidates by relevance plus adoption plus popularity, where
    popularity is the measured usage evidence when available, falling back to the
    tier prior. Returns ranked entries."""
    reg = registry or rres.load_resources()
    roster = roster if roster is not None else rres.load_roster(os.path.join(rres.TEAM, "core", "roster.yaml"))
    adopt = adoption_counts(roster, reg)
    usage = usage if usage is not None else oc_usage.usage_counts()   # the ledger; empty on a bare host falls back to tier
    out = []
    for r in reg.get("resources", []):
        if r.get("kind") != kind:
            continue
        name, desc = r.get("name", ""), (r.get("description") or "")
        tier = (r.get("labels") or {}).get("tier")
        rel = _relevance(query, f"{name} {desc}")
        ad = adopt.get(name, 0)
        pop = _popularity(name, usage, tier)
        score = rel + ad + pop                # relevance leads; adoption plus popularity break ties
        out.append({"name": name, "score": score, "relevance": rel, "adoption": ad,
                    "usage": usage.get(name, 0), "tier": tier, "popularity": pop, "description": desc[:80]})
    return sorted(out, key=lambda x: (-x["score"], -x["popularity"], -x["adoption"], x["name"]))[:top]


def _selftest():
    ok = True

    def chk(n, c):
        nonlocal ok
        print(("✓" if c else "✗"), n); ok = ok and c
    # use the real registry/roster: same-kind candidates exist and rank sensibly
    r = pk("浏览器 网页 自动化", "mcp", top=5)
    chk("mcp PK 返回候选", len(r) > 0)
    chk("每条带 score/relevance/adoption", all({"score", "relevance", "adoption"} <= set(x) for x in r))
    chk("排序降序", all(r[i]["score"] >= r[i + 1]["score"] for i in range(len(r) - 1)))
    # relevance: a matching description ranks first
    top_names = [x["name"] for x in r[:3]]
    chk("浏览器类 mcp 排前(相关度起效)", any("browser" in n or "playwright" in n for n in top_names))
    # adoption: a skill bound by several roles has adoption > 0
    rs = pk("软件开发 工程", "skill", top=5)
    sd = next((x for x in rs if x["name"] == "software-development"), None)
    chk("software-development 采用度>0(被工程组绑)", sd is not None and sd["adoption"] > 0)
    # pure function: relevance computation
    chk("_relevance 整词命中加权", _relevance("浏览器", "驱动浏览器截图") > _relevance("浏览器", "写文档"))
    # measured usage feeds popularity; an empty ledger falls back to the tier prior
    ru = pk("软件开发 工程", "skill", usage={"software-development": 8}, top=5)
    sd2 = next((x for x in ru if x["name"] == "software-development"), None)
    chk("usage 证据喂排序(usage=8→popularity≥8、usage 字段透出)",
        sd2 is not None and sd2["popularity"] >= 8 and sd2["usage"] == 8)
    chk("空 usage(裸 host)优雅回落 tier 先验,不抛", isinstance(pk("软件开发", "skill", usage={}, top=3), list))
    print("\n" + ("== resource_pk selftest PASS ==" if ok else "== FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "--selftest":
        sys.exit(_selftest())
    if len(a) >= 1 and not a[0].startswith("-"):
        import argparse
        ap = argparse.ArgumentParser()
        ap.add_argument("query")
        ap.add_argument("--kind", default="skill")
        ap.add_argument("--top", type=int, default=5)
        ns = ap.parse_args(a)
        import json
        print(json.dumps(pk(ns.query, ns.kind, top=ns.top), ensure_ascii=False, indent=2))
        sys.exit(0)
    print(__doc__); sys.exit(2)
