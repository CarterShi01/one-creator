#!/usr/bin/env python3
"""Behavioural gate over assertions as their own type. See
docs/design/infra-ontology.md §4.

    python3 infra/infra-ops/selftest_expectations.py

`doctor` used to be a field on a node, which allowed exactly one check per node.
This gate watches six things:

    1. lossless derivation — byte-faithful, so doctor's behaviour is unchanged and
                             the existing tables need no edits
    2. `declared` derives zero — the null-object yields no assertion, so "nobody
                                 watches this" becomes visible in the shape
    3. several assertions per node — the thing the old model could not express must
                                     really be expressible
    4. worst wins — one green and one red make the object red; green must not mask red
    5. derived ≠ declared — each carries `source`
    6. probe round-trips losslessly — render(parse(s)) == s, including a `cmd:`
                                      containing colons

The first matters most: this step's entire safety rests on the derivation being
faithful. If it stops being equivalent to the old field, the persisted health
state drifts — and the cockpit's health adapter reads it by node name.

Read-only. stdlib + PyYAML; no jsonschema needed.
"""
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from infra import api                                              # noqa: E402

OK = []


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))
    OK.append(bool(cond))


def main():
    items = api.expectations()
    raw = api._raw_model()

    print("── ① 过渡期无损:派生逐字节忠实 ──────────────────────────")
    derived = {i["asserts"]: i for i in items if i["source"] == "derived"}
    mismatch = []
    for stem in api._STEMS:
        scheme = api._SCHEME_OF[stem]
        for row in raw[stem]:
            ref = "%s://%s" % (scheme, row["name"])
            check = (row.get("doctor") or {}).get("check")
            got = derived.get(ref)
            if not check or check == "declared":
                if got:
                    mismatch.append((ref, check, "不该有派生条"))
                continue
            if not got:
                mismatch.append((ref, check, "缺派生条"))
            elif api.render_probe(got["probe"]) != check:
                mismatch.append((ref, check, api.render_probe(got["probe"])))
    chk("每个节点的 `doctor.check` 都能逐字节还原", not mismatch, mismatch[:5])
    chk("派生条的 severity 逐字节对应旧的 `critical`",
        all(derived["%s://%s" % (api._SCHEME_OF[s], r["name"])]["severity"]
            == ("critical" if r.get("critical") else "warn")
            for s in api._STEMS for r in raw[s]
            if "%s://%s" % (api._SCHEME_OF[s], r["name"]) in derived))

    print("── ② `declared` 派生出零条 ─────────────────────────────")
    declared_nodes = ["%s://%s" % (api._SCHEME_OF[s], r["name"])
                      for s in api._STEMS for r in raw[s]
                      if (r.get("doctor") or {}).get("check") == "declared"]
    by_target = api.expectations_by_target()
    silent = [n for n in declared_nodes
              if not [i for i in by_target.get(n, []) if i["source"] == "derived"]]
    chk("`check: declared` 的 %d 个节点一条派生断言都没有" % len(declared_nodes),
        len(silent) == len(declared_nodes), sorted(set(declared_nodes) - set(silent)))
    chk("`parse_probe('declared')` 是 None(null-object 不进模型)",
        api.parse_probe("declared") is None)

    print("── ③ 一个节点多条断言(旧模型表达不了的)──────────────")
    multi = {t: [i["name"] for i in v] for t, v in by_target.items() if len(v) > 1}
    chk("至少有一个节点挂了 2 条断言", bool(multi), multi)

    print("── ④ 最坏优先 ─────────────────────────────────────────")
    sys.path.insert(0, os.path.join(REPO, "infra", "infra-ops"))
    import importlib.util                                          # noqa: PLC0415
    spec = importlib.util.spec_from_file_location(
        "oc_doctor", os.path.join(REPO, "infra", "infra-ops", "doctor.py"))
    doctor = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(doctor)

    green = {"name": "g", "probe": {"kind": "cmd", "args": ["true"]}, "severity": "warn"}
    red = {"name": "r", "probe": {"kind": "cmd", "args": ["false"]}, "severity": "warn"}
    chk("一绿一红 ⇒ 对象红", doctor.evaluate([green, red])["state"] == "red")
    chk("全绿 ⇒ 绿", doctor.evaluate([green])["state"] == "ok")
    chk("零断言 ⇒ skip(不是绿)", doctor.evaluate([])["state"] == "skip")
    chk("warn 级的红**不**叫醒人", doctor.evaluate([red])["critical_red"] is False)
    chk("critical 级的红叫醒人",
        doctor.evaluate([dict(red, severity="critical")])["critical_red"] is True)

    got = doctor.evaluate([green, red])
    chk("两条断言 ⇒ 明细逐条给出(聚合成一句话人就看不出哪条红了)",
        [e["name"] for e in got["expectations"]] == ["g", "r"], got["expectations"])
    chk("零断言 ⇒ 明细为空", doctor.evaluate([])["expectations"] == [])

    print("── ⑤ 派生 ≠ 声明 ───────────────────────────────────────")
    chk("每条断言都带 source", all(i.get("source") in ("declared", "derived") for i in items))
    chk("声明的那些确实来自 expectations.yaml",
        {i["name"] for i in items if i["source"] == "declared"}
        == {r["name"] for r in
            (api._load_yaml(os.path.join(api.CORE, "expectations.yaml")).get("expectations") or [])})

    print("── ⑥ probe 往返无损 ────────────────────────────────────")
    for sample in ("container:oc-hermes-agent", "backup-age:hermes-home:1",
                   "port:127.0.0.1:8317", "path:a/b.json", "host-cron:doctor.py",
                   "gateway:default", "cmd:python3 x.py --flag a:b"):
        chk("往返无损 %s" % sample, api.render_probe(api.parse_probe(sample)) == sample,
            api.render_probe(api.parse_probe(sample)))

    print("── ⑦ 断言指到的对象都存在 ──────────────────────────────")
    known = {"%s://%s" % (api._SCHEME_OF[s], r["name"])
             for s in api._STEMS for r in raw[s]}
    dangling = sorted({i["asserts"] for i in items} - known)
    chk("没有断言指向不存在的对象", not dangling, dangling)

    print("\ninfra expectations selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
