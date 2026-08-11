#!/usr/bin/env python3
"""OC 母项目专属状态的规范位置 —— 单一真相源,杜绝路径漂移。

one-creator 是「母项目」:它的元工作状态(学习回流候选 .oc-candidates.json、
团队整队形建议 .oc-suggestions.json 等)属于**项目层**,该落在 Hermes 原生的
per-project home `$HERMES_HOME/projects/one-creator/`,而**不是全局根** `$HERMES_HOME/`
(全局根只放 Hermes 原生、跨所有项目通用的状态:USER/MEMORY/sessions/config…)。
这对齐 CLAUDE.md 的「全局层 vs 项目层,冲突项目层优先」——这些本就是项目层、曾被错放进全局层。

凡读写这些 OC 台账的代码(reflux-reflect / promote-learned / gen-portal / 整队形 workflow)
都经此模块,**任何一方自拼路径 = 漂移**(= .oc-suggestions.json 曾被写错层那种 bug 的根因)。
"""
import glob
import os
import re
import sys

OC_PROJECT_SLUG = "one-creator"
_PROJECT_SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")
_HERE = os.path.dirname(os.path.abspath(__file__))
_TEAM = os.path.dirname(os.path.dirname(_HERE))
_REPO = os.path.dirname(_TEAM)

_STORAGE_STORES = {
    "resource-usage.jsonl": "ledger.usage",
    "usage-sweep-state.json": "ledger.usage",
    "gateway-usage-state.json": "ledger.usage",
    "hermes-usage-state.json": "ledger.usage",
    ".oc-candidates.json": "ledger.reflux",
    ".oc-suggestions.json": "team.operations",
    ".oc-team-drafts.json": "team.operations",
}


def _storage_ledger(name, ensure_dir=False):
    """Resolve a known OC ledger through Storage when the instance is cut over."""
    if _REPO not in sys.path:
        sys.path.append(_REPO)
    import storage
    if not storage.configured():
        return None
    storage.root(required=True)
    storage.require_activation(storage.OC_CORE_SCOPE)
    try:
        store_id = _STORAGE_STORES[name]
    except KeyError as exc:
        raise RuntimeError("OC ledger is not declared in Storage Catalog: %s" % name) from exc
    directory = storage.container_path(store_id)
    if ensure_dir:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return os.fspath(directory / name)


def resolve_hermes_home(team_dir=None):
    """统一解析 $HERMES_HOME:OC_HERMES_HOME → HERMES_HOME → glob /home/*/.hermes → fallback。
    team_dir 传 team/ 目录时,最后兜底到其同级的 hermes-home。"""
    for h in (os.environ.get("OC_HERMES_HOME"), os.environ.get("HERMES_HOME")):
        if h and os.path.isdir(h):
            return h
    cands = [c for c in sorted(glob.glob("/home/*/.hermes")) if os.path.isdir(os.path.join(c, "projects"))]
    if cands:
        return cands[0]
    if team_dir:
        return os.path.join(os.path.dirname(team_dir), "hermes-home")
    return os.path.expanduser("~/.hermes")


def oc_project_home(hermes_home):
    """OC 母项目 home = $HERMES_HOME/projects/one-creator/(Hermes 原生 per-project home)。"""
    return os.path.join(hermes_home, "projects", OC_PROJECT_SLUG)


def oc_ledger(hermes_home, name, ensure_dir=False):
    """OC 专属台账规范路径,如 oc_ledger(h, '.oc-candidates.json')。
    写方传 ensure_dir=True 自动建 projects/one-creator/(读方不必)。"""
    selected = _storage_ledger(name, ensure_dir=ensure_dir)
    if selected:
        return selected
    home = oc_project_home(hermes_home)
    if ensure_dir:
        os.makedirs(home, exist_ok=True)
    return os.path.join(home, name)


def project_suggestions(hermes_home, slug, ensure_dir=False):
    """Project learner suggestions have project scope, unlike team operations."""
    value = str(slug or "")
    if not _PROJECT_SLUG.fullmatch(value):
        raise ValueError("invalid project slug")
    if _REPO not in sys.path:
        sys.path.append(_REPO)
    import storage
    if storage.configured():
        storage.root(required=True)
        storage.require_activation(storage.OC_CORE_SCOPE)
        target = storage.location("project.suggestions", project=value).path
    else:
        from pathlib import Path
        target = Path(hermes_home) / "projects" / value / ".oc-suggestions.json"
    if ensure_dir:
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    return os.fspath(target)


def reflux_pending(hermes_home):
    """Resolve the learning queue without exposing its physical ledger layout."""
    if _REPO not in sys.path:
        sys.path.append(_REPO)
    import storage
    if storage.configured():
        storage.root(required=True)
        storage.require_activation(storage.OC_CORE_SCOPE)
        return os.fspath(storage.container_path("ledger.reflux") / "pending.md")
    return os.path.join(hermes_home, "memories", ".reflux", "pending.md")
