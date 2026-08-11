#!/usr/bin/env python3
"""Batch summary matrix for the Mode B scenario layer.

Scans every scenario subdirectory of a batch (report/mode-b/all-<ts>/) for
results.jsonl (hard assertions), judge.json (independent soft scoring), and
meta.json (ran/skipped, written by run-all), then generates SUMMARY.md.

Exits 1 when any hard assertion failed, so it works as a CI gate.
"""
import json, os, sys, glob


def read_jsonl(p):
    rows = []
    if os.path.isfile(p):
        for ln in open(p, encoding="utf-8", errors="replace"):
            ln = ln.strip()
            if ln:
                try: rows.append(json.loads(ln))
                except Exception: pass
    return rows


def read_json(p):
    try: return json.load(open(p, encoding="utf-8"))
    except Exception: return {}


def main(argv):
    if not argv:
        print("usage: aggregate.py <batch-dir>"); return 2
    batch = argv[0].rstrip("/")
    scen_dirs = sorted(d for d in glob.glob(os.path.join(batch, "*")) if os.path.isdir(d))
    rows, tot_p = [], {"pass": 0, "fail": 0, "skip": 0}
    any_fail = False
    for d in scen_dirs:
        scen = os.path.basename(d)
        meta = read_json(os.path.join(d, "meta.json"))
        steps = read_jsonl(os.path.join(d, "results.jsonl"))
        judge = read_json(os.path.join(d, "judge.json"))
        p = sum(1 for s in steps if s.get("status") == "pass")
        f = sum(1 for s in steps if s.get("status") == "fail")
        k = sum(1 for s in steps if s.get("status") == "skip")
        tot_p["pass"] += p; tot_p["fail"] += f; tot_p["skip"] += k
        if f: any_fail = True
        rows.append({"scen": scen, "meta": meta, "p": p, "f": f, "k": k, "n": len(steps), "judge": judge})

    md = ["# Mode B 场景批次终局矩阵", "",
          f"批次目录:`{batch}`  ·  自动生成(run-all.sh → aggregate.py)", ""]
    tp, tf, tk = tot_p["pass"], tot_p["fail"], tot_p["skip"]
    md.append(f"**硬断言合计** ✅ {tp} pass · ❌ {tf} fail · ⏭️ {tk} skip  "
              f"→ 终局:{'🔴 有硬失败' if tf else '🟢 硬断言全过'}")
    md.append("")
    md.append("| 场景 | 状态 | 硬断言 P/F/S | judge 正确/易用/预期 | judge 总评 |")
    md.append("|---|---|---|---|---|")
    for r in rows:
        m = r["meta"]
        if m.get("status") == "skipped":
            md.append(f"| {r['scen']} | ⏭️ skip | — | — | {m.get('reason','')[:70]} |")
            continue
        j = r["judge"]
        emo = "🔴" if r["f"] else ("🟢" if r["p"] else "·")
        if j.get("status") == "judged":
            js = f"{j.get('correctness','?')}/{j.get('usability','?')}/{j.get('as_expected','?')}"
            jv = (j.get("verdict") or "")[:70]
        else:
            js = "—"; jv = f"(judge {j.get('status','n/a')})"
        md.append(f"| {r['scen']} | {emo} ran | {r['p']}/{r['f']}/{r['k']} | {js} | {jv} |")

    md.append("")
    fails = [(r["scen"], s) for r in rows for s in read_jsonl(os.path.join(batch, r["scen"], "results.jsonl"))
             if s.get("status") == "fail"]
    if fails:
        md.append("## ❌ 硬失败明细(需人工确认是缺陷还是测试问题)")
        for scen, s in fails:
            md.append(f"- **{scen}/{s.get('step')}** — {s.get('evidence','')[:200]}")
        md.append("")
    md.append("> 硬断言 = Zone-0 客观事实(权威)。judge 分 = 独立跨-provider 模型的软体验评估(参考)。")
    md.append("> 结构性人门(硬门有效性 / 手机物理审批 / 新手视角)不在自动化覆盖内,相关步骤记为 skip。")

    out = os.path.join(batch, "SUMMARY.md")
    open(out, "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))
    print(f"\n(written: {out})", file=sys.stderr)
    return 1 if any_fail else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
