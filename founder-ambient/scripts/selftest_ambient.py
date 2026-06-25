#!/usr/bin/env python3
"""selftest — founder-ambient 核心逻辑(隔离、无账号、纯 fixture)。

验:① 6 个 schema 都解析;② _lib.validate 对/错样本判得对;③ reflect policy 求值命中;
④ manifest 不变式自洽;⑤ refresh 在无账号时全 skip 不崩。exit 0=过。不碰真实数据/网络。
"""
from __future__ import annotations
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "adapters"))
import _lib

_ok = _fail = 0


def check(name, cond):
    global _ok, _fail
    _ok, _fail = (_ok + (1 if cond else 0)), (_fail + (0 if cond else 1))
    print(f"{'✅' if cond else '❌'} {name}")


def main() -> int:
    # ① 所有 schema 解析
    for e in ["person", "relation", "workspace", "portfolio", "policy", "situational"]:
        s = _lib.load_schema(e)
        check(f"schema {e} 解析且有 properties", isinstance(s, dict) and "properties" in s)

    # ② validate:对样本过、缺 required 报错、enum 越界报错
    person_schema = _lib.load_schema("person")
    good = {"identity": {"name": "x", "role": "founder"}, "context": {"bandwidth": "high"}}
    bad_req = {"context": {"bandwidth": "high"}}                       # 缺 identity
    bad_enum = {"identity": {"name": "x", "role": "f"}, "context": {"bandwidth": "wat"}}
    check("validate 放过合法 person", _lib.validate(good, person_schema) == [])
    check("validate 抓缺 required", any("identity" in e for e in _lib.validate(bad_req, person_schema)))
    check("validate 抓 enum 越界", any("bandwidth" in e for e in _lib.validate(bad_enum, person_schema)))

    # ③ reflect policy 求值:crypto 敞口 42% > 35% 应命中
    import reflect
    state = {"exposure": {"crypto": 0.42}}
    check("policy gt 命中", reflect._cmp("gt", reflect._get(state, "exposure.crypto"), 0.35) is True)
    check("policy gt 不误报", reflect._cmp("gt", reflect._get(state, "exposure.crypto"), 0.50) is False)
    check("policy list 过滤路径", reflect._get(
        {"machines": [{"role": "build", "disk_used_pct": 90}]}, "machines[role=build].disk_used_pct") == 90)

    # ④ manifest 不变式:每 domain 有 schema 字段 + kind 合法
    doms = _lib.domains()
    check("manifest 有 ≥4 domain", len(doms) >= 4)
    check("每 domain kind 合法", all(d.get("kind") in ("declared", "observed") for d in doms.values()))
    check("每 domain 声明 schema", all("schema" in d for d in doms.values()))

    # ⑤ refresh 无账号全 skip 不崩
    import refresh
    rc = refresh.run(only=None, dry=True)
    check("refresh dry 无账号不崩(rc=0)", rc == 0)

    print(f"\n== selftest: {_ok}/{_ok + _fail} passed ==")
    return 1 if _fail else 0


if __name__ == "__main__":
    sys.exit(main())
