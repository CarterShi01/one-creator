#!/usr/bin/env python3
"""validate.py — ambient-as-code 不变式校验(骑 [[consistency-invariants-as-ci-rules]],漂移即红)。

强制 SCHEMA.md 的硬规则:① 每 domain 有 schema 文件;② kind∈{declared,observed};
③ state 文件类型与 kind 匹配(declared→.md / observed→.amb.yaml);④ schema 自身可解析;
⑤ 任何已存在的 state 文件必须合 schema。被 run-selftests.sh + CI 调,exit 1 = 漂移。
用法:python founder-ambient/scripts/validate.py
"""
from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib

_ok = _fail = 0


def check(name: str, cond: bool, detail: str = ""):
    global _ok, _fail
    if cond:
        _ok += 1
    else:
        _fail += 1
    print(f"{'✅' if cond else '❌'} {name}" + (f" — {detail}" if detail and not cond else ""))


def main() -> int:
    man = _lib.manifest()
    check("ambient.yaml 可解析且有 domains", bool(man.get("domains")))
    for name, spec in _lib.domains().items():
        kind = spec.get("kind")
        check(f"[{name}] kind 合法", kind in ("declared", "observed"), f"kind={kind}")
        sp = _lib.schema_path(name.rstrip("s"))  # person/relation/workspace/portfolio
        # manifest 的 schema 字段是权威,但 entity 名兜底
        schema_ref = _lib.rel(spec["schema"]) if spec.get("schema") else sp
        check(f"[{name}] schema 文件存在", schema_ref.exists(), str(schema_ref))
        if schema_ref.exists():
            check(f"[{name}] schema 可解析", isinstance(_lib.load_yaml(schema_ref), dict))
        state = spec.get("state", "")
        if kind == "declared":
            check(f"[{name}] declared state 是 .md", state.endswith(".md"), state)
        elif kind == "observed":
            check(f"[{name}] observed state 是 .yaml", state.endswith((".yaml", ".yml")), state)
        # 已存在的真实 state → 必须合 schema
        sfile = _lib.rel(state)
        if sfile.exists() and schema_ref.exists():
            data = _lib.load_state(name)
            errs = _lib.validate(data, _lib.load_yaml(schema_ref))
            check(f"[{name}] 现有 state 合 schema", not errs, "; ".join(errs))
    # situational schema 存在
    check("situational schema 存在", _lib.schema_path("situational").exists())
    check("policy schema 存在", _lib.schema_path("policy").exists())
    print(f"\n== validate: {_ok}/{_ok + _fail} 不变式通过 ==")
    return 1 if _fail else 0


if __name__ == "__main__":
    sys.exit(main())
