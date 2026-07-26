"""dumper · adapters/projects — 项目注册表的只读适配器(ADR 0004/0005 + 0066)。

真相源:`brain-mcp/registry/projects_registry.py`(每个 `hermes-home/projects/<slug>/project.yaml`
是项目身份的中心化记录)。

**只出索引,不出正文**:memory.md / squad.yaml 的内容一个字都不进快照(ADR 0062 metadata-only)。
本模块只回答"有哪些项目、它们是什么底材、公网可见性如何"。

补的是 `oc-cockpit/PLAN.md` §7 未决 5「快照缺 per-project 维度」——四频道的项目频道原本无数据源。
"""
import _bootstrap
import whitelist as W


def _registry():
    _bootstrap.ensure_brain_mcp()
    import projects_registry as P
    if not hasattr(P, "list_all"):
        raise RuntimeError("projects_registry.list_all 不存在:上游 API 变了,projects 适配器需跟进")
    return P


def index():
    """所有项目的身份索引。裸机(无 hermes-home)返回空表,不是错误。"""
    P = _registry()
    return [W.project_record(r) for r in P.list_all()]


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
    return True
