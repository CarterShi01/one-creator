#!/usr/bin/env python3
"""Generate docs/adr/README.md index from ADR frontmatter (decision log view).

Usage:  gen-adr-index.py [ADR_DIR]   (default: docs/adr)
Builds a chronological/numbered table: id · title · status · date · deciders · supersede链.
Deps: PyYAML.
"""
import os, re, sys, glob

try:
    import yaml
except ImportError:
    sys.exit("ERROR: 需要 PyYAML(pip install pyyaml)")

FM_RE = re.compile(r"^---\n(.*?)\n---\n", re.DOTALL)
STATUS_EMOJI = {"proposed": "🟡", "accepted": "✅", "rejected": "🚫",
                "superseded": "↩️", "deprecated": "⚠️"}

def main():
    adr_dir = sys.argv[1] if len(sys.argv) > 1 else "docs/adr"
    rows = []
    for f in sorted(glob.glob(os.path.join(adr_dir, "*.md"))):
        b = os.path.basename(f).lower()
        if b.startswith("readme") or "template" in b:   # 索引/模板不是 ADR
            continue
        m = FM_RE.match(open(f, encoding="utf-8").read())
        if not m:
            continue
        fm = yaml.safe_load(m.group(1)) or {}
        rows.append((str(fm.get("id", "")), fm, os.path.basename(f)))
    rows.sort(key=lambda r: r[0])

    out = ["# 决策记录(ADR)索引", "",
           "> ★自动生成★(`adr/scripts/gen-adr-index.py`),勿手编。新决策从 `adr-template.md` 起。", "",
           "| # | 决策 | 状态 | 日期 | Deciders | 演化 |",
           "|---|---|---|---|---|---|"]
    for fid, fm, base in rows:
        st = fm.get("status", "")
        evo = ""
        if fm.get("superseded_by"): evo = f"→ {fm['superseded_by']}"
        elif fm.get("supersedes"):  evo = f"取代 {fm['supersedes']}"
        deciders = ", ".join(fm.get("deciders", []) or [])
        out.append(f"| [{fid}]({base}) | {fm.get('title','')} | "
                   f"{STATUS_EMOJI.get(st,'')} {st} | {fm.get('date','')} | {deciders} | {evo} |")
    out.append("")
    target = os.path.join(adr_dir, "README.md")
    open(target, "w", encoding="utf-8").write("\n".join(out))
    print(f"✓ 写出 {target}({len(rows)} 份 ADR)")

if __name__ == "__main__":
    main()
