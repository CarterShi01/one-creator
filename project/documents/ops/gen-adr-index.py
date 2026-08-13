#!/usr/bin/env python3
"""Generate docs/adr/README.md index AND inject status banners into superseded/deprecated ADRs.

Usage:  gen-adr-index.py [ADR_DIR]   (default: docs/adr)
Two outputs (both committed; CI diffs the whole ADR dir to catch drift):
  1) README.md decision-log table: id, title, status, date, deciders, supersede chain.
  2) A top-of-body banner injected into every superseded/deprecated ADR, so a reader (human
     or agent) who reads the BODY — not just frontmatter — is stopped from using a dead ADR
     as a live principle. Idempotent: the banner lives between auto-markers and is re-derived
     each run; non-dead ADRs have any stale banner stripped.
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
BANNER_START = "<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->"
BANNER_END = "<!-- ADR-STATUS-BANNER:END -->"
BANNER_RE = re.compile(re.escape(BANNER_START) + r".*?" + re.escape(BANNER_END) + r"\n*", re.DOTALL)


def _z(x):
    s = str(x); return s.zfill(4) if s.isdigit() else s


def _banner_text(fm, base_by_id):
    """Banner markdown for a dead ADR, or None if the ADR is live."""
    st = fm.get("status", "")
    note = (fm.get("superseded_note") or "").strip()
    if st == "superseded":
        sb = _z(fm.get("superseded_by") or "")
        link = (f"[{sb}]({base_by_id[sb]})" if base_by_id.get(sb) else sb) or note or "现行设计"
        body = (f"> ⚠️ **历史决策,已被取代({link})——不代表现行设计。** "
                f"**现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;"
                f"当时对、今天未必)。")
    elif st == "deprecated":
        body = ("> ⚠️ **历史决策,已废弃——不代表现行设计。** "
                "**现状真相在 `docs/design/`,别把本文当 live 约束。**")
    else:
        return None
    return f"{BANNER_START}\n{body}\n{BANNER_END}\n"


def inject_banner(path, fm, base_by_id):
    """Strip any existing auto-banner; (re)insert one iff the ADR is dead. Returns True if changed."""
    text = open(path, encoding="utf-8").read()
    stripped = BANNER_RE.sub("", text)
    banner = _banner_text(fm, base_by_id)
    if banner:
        m = FM_RE.match(stripped)
        pos = m.end() if m else 0
        new = stripped[:pos] + "\n" + banner + stripped[pos:]
    else:
        new = stripped
    if new != text:
        open(path, "w", encoding="utf-8").write(new)
        return True
    return False


def main():
    adr_dir = sys.argv[1] if len(sys.argv) > 1 else "docs/adr"
    rows = []
    for f in sorted(glob.glob(os.path.join(adr_dir, "*.md"))):
        b = os.path.basename(f).lower()
        if b.startswith("readme") or "template" in b:   # indexes and templates are not ADRs
            continue
        m = FM_RE.match(open(f, encoding="utf-8").read())
        if not m:
            continue
        fm = yaml.safe_load(m.group(1)) or {}
        rows.append((str(fm.get("id", "")), fm, os.path.basename(f), f))
    rows.sort(key=lambda r: r[0])
    base_by_id = {_z(fid): base for fid, fm, base, f in rows}

    # 1) inject or refresh the body banner on dead ADRs — the first thing a reader sees
    banned = 0
    for fid, fm, base, f in rows:
        if inject_banner(f, fm, base_by_id):
            banned += 1

    # 2) write the decision-log index
    out = ["# 决策记录(ADR)索引", "",
           "> ★自动生成★(`project/documents/ops/gen-adr-index.py`),勿手编。新决策从 `adr-template.md` 起。", "",
           "| # | 决策 | 状态 | 日期 | Deciders | 演化 |",
           "|---|---|---|---|---|---|"]
    for fid, fm, base, f in rows:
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
    print(f"✓ 写出 {target}({len(rows)} 份 ADR;刷新 {banned} 条状态横幅)")


if __name__ == "__main__":
    main()
