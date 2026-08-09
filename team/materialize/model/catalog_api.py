"""Team 的能力目录读写门(skill / mcp / cc-plugin / command / hook)。

真相源 `team/core/catalog.yaml` —— 122 条**角色装备**的统一注册表。

## 为什么它在 team 而不是自己一个顶层(ADR 0101,2026-08-08)

它曾短暂住过 `capability/`(ADR 0099 从 team 拆出),理由是「名义上属于 Team、事实上
登记了全系统」。六轴模型给了它反驳:**⑥ 治理面说「一级公民资源管理就是 team 的 meta role」**
—— team 管全系统的装备不是越权,那正是它的职责。而 `capability/` 那半套骨架
(只有 core + api、没有 domain.yaml、没有 *-ops、manager 就是 team-builder)
说明它从来不是一个独立公民,只是 team 的一部分被搬了出去。

判据:**一级公民 = 有 as-code 声明源 + 自己的 manager + 自己的治理工具箱。**
capability 三条只占第一条。

⚠️ 2026-08-08:旧路径的兼容回落已删。它当初是为「catalog 搬去 capability/」那次迁移留的
过渡,而现在 catalog 就住 `team/core/` —— 回落指向的是同一个目录下一个不存在的旧文件名,
留着只会让 `selftest_restructured_paths` 恒红,且掩盖真正的缺文件。
"""
from __future__ import annotations

import os
from pathlib import Path

import yaml


HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent.parent   # model/ → materialize/ → team/ → repo
CANONICAL = Path("team/core/catalog.yaml")
CANONICAL_SCHEMA = Path("team/core/catalog.schema.json")


def _repo(repo_root=None) -> Path:
    return Path(repo_root).resolve() if repo_root else REPO


def catalog_path(repo_root=None, *, require=False) -> Path:
    """Return the canonical catalog path。"""
    root = _repo(repo_root)
    for rel in (CANONICAL,):
        path = root / rel
        if path.exists():
            return path
    path = root / CANONICAL
    if require:
        raise FileNotFoundError(str(path))
    return path


def schema_path(repo_root=None, *, require=False) -> Path:
    root = _repo(repo_root)
    for rel in (CANONICAL_SCHEMA,):
        path = root / rel
        if path.exists():
            return path
    path = root / CANONICAL_SCHEMA
    if require:
        raise FileNotFoundError(str(path))
    return path


def load(repo_root=None, *, normalize=False) -> dict:
    """Load the catalog document.

    `normalize=True` mirrors the lightweight convenience shape used by Team's
    materialize resolver: `labels.kind` is lifted to `kind`, and kind-specific
    payload blocks are exposed as top-level fields without mutating the file.
    """
    path = catalog_path(repo_root, require=True)
    with path.open(encoding="utf-8") as stream:
        doc = yaml.safe_load(stream) or {}
    if not normalize:
        return doc
    for item in doc.get("resources") or []:
        if not isinstance(item, dict):
            continue
        labels = item.get("labels") or {}
        kind = labels.get("kind")
        if not kind:
            continue
        item["kind"] = kind
        block = item.get(kind)
        if isinstance(block, dict):
            for key, value in block.items():
                item.setdefault(key, value)
    return doc


def resources(repo_root=None, *, kind=None, normalize=False) -> list[dict]:
    items = list((load(repo_root, normalize=normalize).get("resources") or []))
    if kind is None:
        return items
    return [item for item in items
            if isinstance(item, dict) and (item.get("labels") or {}).get("kind") == kind]


def names(repo_root=None, *, kind=None) -> set[str]:
    return {str(item.get("name")) for item in resources(repo_root, kind=kind)
            if isinstance(item, dict) and item.get("name")}


def append_text(text: str, repo_root=None) -> Path:
    """Append a YAML list item block to the catalog and return the touched path."""
    path = catalog_path(repo_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    current = path.read_text(encoding="utf-8") if path.exists() else "resources:\n"
    separator = "" if current.endswith("\n") else "\n"
    path.write_text(current + separator + text, encoding="utf-8")
    return path


def relpath(path: os.PathLike[str] | str, repo_root=None) -> str:
    return os.path.relpath(os.fspath(path), _repo(repo_root))
