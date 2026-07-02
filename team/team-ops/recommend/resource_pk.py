#!/usr/bin/env python3
"""resource_pk.py — 资源 PK(team 精简范式 P8 / 运行期正交线):同 kind 多候选,选哪个?

不是静态结构(kind/label),是**运行期选择**:有个需求 + 同 kind 一堆候选资源,按
"与需求相关度 + 采用度(被多少角色绑=被验证过的信号)" 评分排序,给推荐。复用 consult 的
word/bigram 匹配思路 + roster 绑定计数,纯函数可单测、不发 LLM(确定性;LLM 排序是上层可选增强)。

与 team-consult(推 profile/角色)正交:那个选"谁干",本器选"同类装备里用哪个"。

CLI:
  resource_pk.py "<需求>" --kind skill [--top 5]
  resource_pk.py --selftest
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_TEAM = HERE                                            # 向上找 team/(深度无关)
while os.path.basename(_TEAM) != "team" and _TEAM != os.path.dirname(_TEAM):
    _TEAM = os.path.dirname(_TEAM)
sys.path.insert(0, _TEAM)   # ADR 0055:走 materialize 公共门,不深捅内部
from materialize import api  # noqa: E402
rres = api.resolver
oc_usage = api.usage  # (ADR 0051/E11:实测 usage = popcon 证据)

_STOP = frozenset("的 了 和 与 或 一个 帮 做 需要 想 要 谁 该 用 这 那 a an the to of for and or".split())


def _bigrams(text):
    s = re.sub(r"\s+", "", (text or "").lower())
    return {s[i:i + 2] for i in range(len(s) - 1) if any("一" <= c <= "鿿" for c in s[i:i + 2])}


def _relevance(query, hay):
    """query 对 hay(name+description)的相关度:整词命中 ×3 + 中文 bigram 重叠兜底。"""
    words = [w for w in re.split(r"[\s,，。、:：;；/()()]+", query.lower()) if len(w) >= 2 and w not in _STOP]
    word_hits = sum(1 for w in words if w in hay.lower())
    return word_hits * 3 + len(_bigrams(query) & _bigrams(hay))


def adoption_counts(roster, registry=None):
    """每个资源被多少角色 resolve 到(绑定计数=采用度/被验证信号)。{name: count}。"""
    counts = {}
    for role in roster.get("roles", []) or []:
        res = rres.resolve_resources(role, roster, registry)
        for names in res.values():
            for n in names:
                counts[n] = counts.get(n, 0) + 1
    return counts


def _popularity(name, usage, tier):
    """popcon 信号(ADR 0051):tier 先验当【地板】,实测 usage 当【证据】只能抬高不能压低。
    单调:用得越多 popularity 越高;绝不让"用过一次"反低于"没用过"(review #2 修)。usage 封顶防 runaway。"""
    measured = min(usage.get(name, 0), 10)
    prior = max(0, 3 - tier) if isinstance(tier, int) else 0
    return max(measured, prior)


def pk(query, kind, roster=None, registry=None, top=5, usage=None):
    """同 kind 候选按 (相关度 + 采用度 + popularity) 排序。popularity = 实测 usage 证据(无则 tier 先验,ADR 0051)。
    返回 ranked [{name, score, relevance, adoption, usage, tier, popularity, description}]。"""
    reg = registry or rres.load_resources()
    roster = roster if roster is not None else rres.load_roster(os.path.join(rres.TEAM, "core", "roster.yaml"))
    adopt = adoption_counts(roster, reg)
    usage = usage if usage is not None else oc_usage.usage_counts()   # 实测台账(裸 host 不存在=空→回落 tier)
    out = []
    for r in reg.get("resources", []):
        if r.get("kind") != kind:
            continue
        name, desc = r.get("name", ""), (r.get("description") or "")
        tier = (r.get("labels") or {}).get("tier")
        rel = _relevance(query, f"{name} {desc}")
        ad = adopt.get(name, 0)
        pop = _popularity(name, usage, tier)
        score = rel + ad + pop                # 相关度为主;采用度(绑定)+ popularity(实测/先验)兜底破平
        out.append({"name": name, "score": score, "relevance": rel, "adoption": ad,
                    "usage": usage.get(name, 0), "tier": tier, "popularity": pop, "description": desc[:80]})
    return sorted(out, key=lambda x: (-x["score"], -x["popularity"], -x["adoption"], x["name"]))[:top]


def _selftest():
    ok = True

    def chk(n, c):
        nonlocal ok
        print(("✓" if c else "✗"), n); ok = ok and c
    # 用真 registry/roster(确定性:同 kind 候选存在 + 排序合理)
    r = pk("浏览器 网页 自动化", "mcp", top=5)
    chk("mcp PK 返回候选", len(r) > 0)
    chk("每条带 score/relevance/adoption", all({"score", "relevance", "adoption"} <= set(x) for x in r))
    chk("排序降序", all(r[i]["score"] >= r[i + 1]["score"] for i in range(len(r) - 1)))
    # 相关度:含"浏览器/网页"描述的应排前(如 a-browser/playwright)
    top_names = [x["name"] for x in r[:3]]
    chk("浏览器类 mcp 排前(相关度起效)", any("browser" in n or "playwright" in n for n in top_names))
    # 采用度:skill 里被多角色绑的 software-development 采用度应 > 0
    rs = pk("软件开发 工程", "skill", top=5)
    sd = next((x for x in rs if x["name"] == "software-development"), None)
    chk("software-development 采用度>0(被工程组绑)", sd is not None and sd["adoption"] > 0)
    # 纯函数:相关度计算
    chk("_relevance 整词命中加权", _relevance("浏览器", "驱动浏览器截图") > _relevance("浏览器", "写文档"))
    # E11(ADR 0051):实测 usage 喂 popularity(证据);裸 host 空台账 → 回落 tier 先验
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
