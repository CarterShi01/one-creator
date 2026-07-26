#!/usr/bin/env python3
"""project_resolver.py — project 声明层的读取与归一(对标 team/materialize/model/roster_resolver.py)。

声明源 = `project/core/<slug>.yaml`,**每项目一文件**、人写、慢变、可 review。
本模块只做两件事:读进来、按 schema 语义补默认值。

**运行态一个字都不碰**(ADR 0069 的核心分层):
  · local_workdir / substrate / git_remote / remote_host —— 是**每手的物化产物**,不是项目属性
    (同一项目在 Hermes 容器里是 /workspace/x,在 Windows 上是 C:\\...\\x),归各手落点。
  · memory / squad / 卡 / 消耗 —— 是横向同步的运行态,归 brain-mcp(私域或公网同一套 server)。

读方向永远是**声明 → 手**,单向。任何手侧落点都不得回写这里。
"""
import os

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = HERE                                    # 向上找 project/(深度无关,同 team 的写法)
while os.path.basename(PROJECT) != "project" and PROJECT != os.path.dirname(PROJECT):
    PROJECT = os.path.dirname(PROJECT)
REPO = os.path.dirname(PROJECT)
CORE = os.path.join(PROJECT, "core")

# 与 docs/design/team-memory-bus-sync.md §4 的 SLUG_RE 同源(公网侧 apply.py 也用这条)。
SLUG_RE = r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"


def core_dir():
    return CORE


def load_labels():
    """project 自己的闭集值域。division 刻意留空 —— 见 labels.yaml 的 defer_to。"""
    p = os.path.join(CORE, "labels.yaml")
    return (yaml.safe_load(open(p, encoding="utf-8")) or {}).get("dimensions", {}) or {}


def team_divisions():
    """组织树只有一棵:division 值域从 team/core/labels.yaml 读,不在 project 侧复制。"""
    p = os.path.join(REPO, "team", "core", "labels.yaml")
    if not os.path.isfile(p):
        return None                                   # team/ 不在(裸 checkout)→ 调用方降级为跳过
    dims = (yaml.safe_load(open(p, encoding="utf-8")) or {}).get("dimensions", {}) or {}
    return set((dims.get("division", {}) or {}).get("values", []) or [])


def team_project_axis():
    """team/core/labels.yaml 里那份**手抄的项目名册**(project 轴闭集值域)。

    它今天是独立维护的,与本声明层是两份真相 → validate_projects 拿它对账(交叉一致性门)。
    """
    p = os.path.join(REPO, "team", "core", "labels.yaml")
    if not os.path.isfile(p):
        return None
    dims = (yaml.safe_load(open(p, encoding="utf-8")) or {}).get("dimensions", {}) or {}
    vals = (dims.get("project", {}) or {}).get("values", []) or []
    return set(v for v in vals if v != "*")


def project_view(rec):
    """一条声明 → 归一视图(补默认值)。**构造式**:只出声明层字段,运行态无从混入。"""
    r = rec or {}
    slug = r.get("slug")
    out = {
        "slug": slug,
        "board": r.get("board") or slug,              # 缺省 = slug
        "title": r.get("title"),
        "category": r.get("category"),
        "description": (r.get("description") or "").strip(),
        "exposure": r.get("exposure") or "private",   # 缺省 private(ADR 0066:漏配保守不泄漏)
    }
    if r.get("division"):
        out["division"] = r["division"]
    return out


def load_raw(core=None):
    """读全部声明文件 → [(文件名 stem, dict)],按 stem 排序。不归一、不校验(留给 validate)。"""
    d = core or CORE
    rows = []
    if not os.path.isdir(d):
        return rows
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".yaml") or fn == "labels.yaml":
            continue
        p = os.path.join(d, fn)
        rows.append((fn[:-5], yaml.safe_load(open(p, encoding="utf-8")) or {}))
    return rows


def load_projects(core=None):
    """全部项目的归一视图,按 slug 排序。这是所有下游(视图生成 / 物化 / 快照)的唯一读点。"""
    return [project_view(rec) for _stem, rec in load_raw(core)]


def slugs(core=None):
    return set(p["slug"] for p in load_projects(core) if p.get("slug"))


def public_slugs(core=None):
    """exposure=public 的项目 —— 公网那份上"有哪些项目"就是这个集合的导出,不是独立声明。"""
    return set(p["slug"] for p in load_projects(core) if p.get("exposure") == "public")
