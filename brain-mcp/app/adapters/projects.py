"""brain-mcp · app/adapters/projects — 项目注册表的只读适配器(ADR 0004/0005 + 0066)。

真相源:`brain-mcp/domains/project/projects_registry.py`(每个 `hermes-home/projects/<slug>/project.yaml`
是项目身份的中心化记录)。

**只出索引,不出正文**:memory.md / squad.yaml 的内容一个字都不进快照(ADR 0062 metadata-only)。
本模块只回答"有哪些项目、它们是什么底材、公网可见性如何"。

补的是 `oc-cockpit/PLAN.md` §7 未决 5「快照缺 per-project 维度」——四频道的项目频道原本无数据源。
"""
import json
import os

import _repo
import egress as W


def _registry():
    _repo.ensure_brain_mcp()
    import projects_registry as P
    if not hasattr(P, "list_all"):
        raise RuntimeError("projects_registry.list_all 不存在:上游 API 变了,projects 适配器需跟进")
    return P


def index():
    """所有项目的身份索引。裸机(无 hermes-home)返回空表,不是错误。"""
    P = _registry()
    return [W.project_record(r) for r in P.list_all()]


# 声明层的派生视图(B1 产出)—— goals 与项目的 goals 引用都在这一份里。
# 只读 `.gen` 不读 `core/`:归一逻辑(默认值补全、排序、strip)只写一次。
_GEN = os.path.join(_repo.REPO, "project", ".gen", "projects.v1.json")


def _gen():
    if not os.path.isfile(_GEN):
        return None
    with open(_GEN, encoding="utf-8") as f:
        return json.load(f)


def areas():
    """注意力配额的声明(ADR 0076 —— 分母住这里)。

    **派生视图里没有 areas 键 → 抛** —— 由 `probe()` 兜成 `sources.areas.ok=false`,
    且顶层 `areas` 键**不出现**(不是 `[]`)。同 `goals()` 一条纪律。
    """
    d = _gen()
    if d is None:
        raise RuntimeError(f"{_GEN} 不存在 —— 先跑 gen-projects-view.py")
    if "areas" not in d:
        raise RuntimeError("派生视图里无 areas 键 —— 领域层(ADR 0076)尚未落地")
    return [W.area_record(a) for a in (d.get("areas") or [])]


def goals():
    """目标的声明(ADR 0073 建,ADR 0076 改 —— 已不册带 budget)。

    **派生视图里没有 goals 键 → 抛** —— 由 `probe()` 兜成 `sources.goals.ok=false`,
    且顶层 `goals` 键**不出现**(不是 `[]`)。
    缺席 = 该层尚未落地；空数组 = 声明了零个目标。两者语义不同,座舱靠它们决定
    是“目标频道降级”还是“你一个目标都没设”。
    """
    d = _gen()
    if d is None:
        raise RuntimeError(f"{_GEN} 不存在 —— 先跑 gen-projects-view.py")
    if "goals" not in d:
        raise RuntimeError("派生视图里无 goals 键 —— goal 层(ADR 0073)尚未落地")
    return [W.goal_record(g) for g in (d.get("goals") or [])]


def project_attention():
    """`{slug: {"area": str|None, "goals": [goal_slug]}}` —— 项目在注意力链上的归属。

    `area` **单值**(归属唯一,ADR 0076)、`goals` **多值可空**(服务于哪些目标)。
    拿不到就空字典。

    不并进 `index()`:那边读的是物化层的 registry(“本手物化了哪些项目”),
    这边读的是声明层(“声明了什么”)—— ADR 0069 的三层分离,不在适配器里掺在一起。
    """
    d = _gen() or {}
    return {p["slug"]: {"area": p.get("area") or None,
                        "goals": list(p.get("goals") or [])}
            for p in (d.get("projects") or []) if p.get("slug")}


def selftest():
    """契约测试:盯住 `projects_registry.list_all` 的签名与返回形状。"""
    P = _registry()
    rows = P.list_all()
    assert isinstance(rows, list), "list_all 不再返回 list"

    out = index()
    assert all(set(r) <= set(W.PROJECT_KEYS) for r in out), "白名单外的字段漏出来了"
    assert all("slug" in r for r in out), "缺 slug"

    # 构造式白名单:正文/路径类字段进不来
    dirty = {"slug": "x", "board": "x", "substrate": "t2", "memory": "正文不许出",
             "local_workdir": "/home/私域路径不许出", "git_remote": "git@凭据不许出",
             "note": "私域备注不许出"}
    picked = W.project_record(dirty)
    assert "memory" not in picked and "local_workdir" not in picked and "git_remote" not in picked, \
        "私域路径/正文漏出来了"
    assert "note" not in picked, "物化层的私域备注漏出来了(ADR 0069:note 永不出境)"

    # description 按 exposure 分级(ADR 0069 ③):private 不带、public 才带
    priv = W.project_record({"slug": "p", "description": "私有项目的路由面"})
    assert priv["exposure"] == "private" and "description" not in priv, \
        "private 项目的 description 不该出境"
    pub = W.project_record({"slug": "p", "exposure": "public",
                            "description": "公开项目\n  的描述"})
    assert pub.get("description") == "公开项目 的描述", \
        f"public 项目应带归一为单行的 description,得到 {pub.get('description')!r}"

    # 领域/目标(ADR 0076):定义信息显式出境;budget 仍只在领域上
    a = W.area_record({"slug": "venture", "title": "创业变现", "budget": 50,
                       "status": "active", "objects": ["Signal"],
                       "why": "为什么做\n  允许披露", "standard": "什么算健康"})
    assert set(a) <= set(W.AREA_KEYS), f"AREA_KEYS 外的字段漏出来了:{set(a) - set(W.AREA_KEYS)}"
    assert a.get("why") == "为什么做 允许披露" and a.get("standard") == "什么算健康", \
        "领域的 why/standard 应作为对象定义显式出境"
    g = W.goal_record({"slug": "g", "title": "t", "area": "venture", "budget": 99,
                       "why": "本季为什么做", "success": ["拿到\n 真实结果"]})
    assert set(g) <= set(W.GOAL_KEYS), f"GOAL_KEYS 外的字段漏出来了:{set(g) - set(W.GOAL_KEYS)}"
    assert g.get("why") == "本季为什么做" and g.get("success") == ["拿到 真实结果"], \
        "目标的 why/success 应作为对象定义显式出境"
    assert "budget" not in g, "ADR 0076:配额住领域,目标身上不该再有 budget"
    assert g.get("area") == "venture", "目标必须带 area(单值归属)"

    for bad, label in (
        ({"slug": "a", "title": "a", "budget": 1, "status": "active"}, "Area 定义"),
        ({"slug": "g", "title": "g", "area": "venture", "status": "active"}, "Goal 定义"),
    ):
        try:
            W.area_record(bad) if label.startswith("Area") else W.goal_record(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"{label}缺失必须失败,不许构造降级对象")
    return True
