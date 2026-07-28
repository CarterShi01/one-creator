"""跨语言契约测试(私域侧一半)。

喂给它的是**公网受理器真实产出**的意图(`opc/api/src/intent-samples.ts` 打出来的),
在这里跑私域权威校验器 `brain-mcp/gate/ingress.py::partition()`。

全过 = 两侧对齐;任何一条被拒 = 契约漂移,当场暴露。

用法:python3 tools/verify_intent_contract.py <samples.json>
"""
import json
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "brain-mcp"))
import _paths  # noqa: E402,F401  brain-mcp 全子目录入 path
import ingress as intents  # noqa: E402  (gate/ingress:2026-07-28 前叫 dumper/intents)


def main():
    if len(sys.argv) < 2:
        sys.exit("用法:verify_intent_contract.py <samples.json>")

    with open(sys.argv[1], encoding="utf-8") as f:
        samples = json.load(f)

    ok, bad = intents.partition(samples)

    print("公网产出 %d 条 → 私域校验:%d 过 · %d 拒" % (len(samples), len(ok), len(bad)))
    for b in bad:
        print("  X %s: %s" % (b.get("id"), b.get("reason")))

    # 逐条比对:私域 validate() 是**构造式**的,构造出来的字段必须和公网送来的一致,
    # 否则说明公网送了私域根本不看的字段(= 白送,或更糟:以为送到了其实没有)。
    drift = []
    by_id = {s.get("id"): s for s in samples}
    for clean in ok:
        src = by_id.get(clean["id"], {})
        for k, v in clean.items():
            if v is not None and src.get(k) != v:
                drift.append("%s.%s: 公网送 %r,私域构造出 %r" % (clean["id"], k, src.get(k), v))
        extra = [k for k in src if k not in clean]
        if extra:
            drift.append("%s: 公网多送了私域不看的字段 %s" % (clean["id"], extra))

    for d in drift:
        print("  ! 漂移 %s" % d)

    failed = len(bad) + len(drift)
    print("契约对齐:%s" % ("通过" if failed == 0 else "失败(%d 项)" % failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
