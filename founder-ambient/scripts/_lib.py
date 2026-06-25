#!/usr/bin/env python3
"""_lib.py — founder-ambient 路径/manifest/schema 单一真相源(别在别处自拼路径,自拼=漂移)。

所有 runner(refresh/reflect/validate)+ oc-ambient MCP server 都从这里取路径与 schema。
对齐 [[oc-state-belongs-to-project-home]] 的"单一真相源"纪律。纯 stdlib + PyYAML。
"""
from __future__ import annotations
import os
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover - yaml 是 OC 环境标配
    yaml = None

MODULE_ROOT = Path(__file__).resolve().parent.parent   # founder-ambient/
MANIFEST = MODULE_ROOT / "ambient.yaml"


class NotConfigured(Exception):
    """采集件/账号/数据缺失 —— 结构在但跑不通(预期,不是错误)。runner 捕获后 skip。"""


def _require_yaml():
    if yaml is None:
        raise RuntimeError("PyYAML 未安装(OC 环境应自带);pip install pyyaml")


def load_yaml(path: os.PathLike | str) -> dict:
    _require_yaml()
    p = Path(path)
    if not p.exists():
        return {}
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def load_yaml_str(text: str) -> dict:
    _require_yaml()
    return yaml.safe_load(text) or {}


def load_frontmatter(path: os.PathLike | str) -> dict:
    """读 declared/*.md 的 YAML frontmatter(--- … ---)成 dict;无则空。"""
    import re
    p = Path(path)
    if not p.exists():
        return {}
    m = re.search(r"^---\n(.*?)\n---", p.read_text(encoding="utf-8"), re.S)
    return load_yaml_str(m.group(1)) if m else {}


def load_state(domain: str) -> dict:
    """按 kind 读 domain 的当前状态:declared→frontmatter(.md);observed→derived(.yaml)。"""
    spec = domains().get(domain, {})
    sp = rel(spec.get("state", ""))
    if spec.get("kind") == "declared" and sp.suffix == ".md":
        return load_frontmatter(sp)
    return load_yaml(sp)


def save_yaml(path: os.PathLike | str, data: dict) -> None:
    _require_yaml()
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")


def manifest() -> dict:
    return load_yaml(MANIFEST)


def rel(p: str) -> Path:
    """manifest 里的相对路径 → 绝对路径(全部相对 MODULE_ROOT)。"""
    return MODULE_ROOT / p


def domains() -> dict:
    return manifest().get("domains", {})


def schema_path(entity: str) -> Path:
    return rel(f"schemas/{entity}.schema.yaml")


def load_schema(entity: str) -> dict:
    return load_yaml(schema_path(entity))


# ---- 轻量 schema 校验(够 CI 守不变式,不引 jsonschema 重依赖)----
def validate(data: dict, schema: dict, _path: str = "") -> list[str]:
    """best-effort:检查 required 缺失 + enum 越界 + object 递归。返回错误列表(空=过)。"""
    errs: list[str] = []
    if not isinstance(schema, dict):
        return errs
    props = schema.get("properties", {})
    for key in schema.get("required", []):
        if key not in (data or {}):
            errs.append(f"{_path or '<root>'}: 缺 required 字段 '{key}'")
    if isinstance(data, dict):
        for key, sub in props.items():
            if key in data and isinstance(sub, dict):
                node = data[key]
                if "enum" in sub and node not in sub["enum"]:
                    errs.append(f"{_path}.{key}: '{node}' 不在 enum {sub['enum']}")
                if sub.get("type") == "object":
                    errs.extend(validate(node, sub, f"{_path}.{key}"))
                if sub.get("type") == "array" and isinstance(node, list):
                    item_schema = sub.get("items", {})
                    for i, it in enumerate(node):
                        errs.extend(validate(it, item_schema, f"{_path}.{key}[{i}]"))
    return errs
