#!/usr/bin/env python3
"""Generate the design-chapter index (docs/design/README.md) or the top-level ops index
(docs/README.md) from frontmatter.

The index is a PROJECTION of frontmatter (title/summary/status/canon/canon_ref), regenerated
between AUTO markers; hand-written intro outside the markers is preserved. CI diffs the output,
so "not in the index" becomes physically impossible (the index can't lag reality) and an
orphaned canonical can't happen.

Usage:
  gen-design-index.py [DESIGN_DIR]        # default docs/design → its README.md chapter table
  gen-design-index.py --ops [DOCS_DIR]    # default docs → top-level README.md runbook/reference table
Deps: PyYAML.
"""
import os, re, sys, glob

try:
    import yaml
except ImportError:
    sys.exit("ERROR: 需要 PyYAML(pip install pyyaml)")

FM_RE = re.compile(r"^---\n(.*?)\n---\n", re.DOTALL)
START = "<!-- DOC-INDEX:START (auto, gen-design-index.py) -->"
END = "<!-- DOC-INDEX:END -->"
BLOCK_RE = re.compile(re.escape(START) + r".*?" + re.escape(END), re.DOTALL)
STATUS_TAG = {"draft": "🟡draft", "current": "", "done": "⚠️done(应退役)",
              "superseded": "↩️superseded(应退役)"}


def _fm(path):
    m = FM_RE.match(open(path, encoding="utf-8").read())
    if not m:
        return {}
    try:
        return yaml.safe_load(m.group(1)) or {}
    except Exception:   # bad frontmatter must not crash the generator; the validator reports it
        return {}


def _row(base, fm, indent=False):
    title = fm.get("summary") or fm.get("title") or base
    st = STATUS_TAG.get(fm.get("status"), "")
    adrs = " · ".join(fm.get("adrs", []) or [])
    pad = "&nbsp;&nbsp;↳ " if indent else ""
    return f"| {pad}[`{base}`]({base}) | {title}{(' — ' + st) if st else ''} | {adrs} |"


def gen_design(design_dir):
    files = {}
    for p in sorted(glob.glob(os.path.join(design_dir, "*.md"))):
        b = os.path.basename(p)
        if b.lower() == "readme.md" or "template" in b.lower():
            continue
        files[b] = _fm(p)
    # grouping: a canonical holder is the main row with its canon_ref attachments
    # indented beneath; docs with no canon affiliation are listed on their own
    canon_by_domain = {fm["canon"]: b for b, fm in files.items() if fm.get("canon")}
    attendants = {}   # domain -> [base]
    unfiled = []
    for b, fm in files.items():
        if fm.get("canon"):
            continue
        dom = fm.get("canon_ref")
        if dom and dom in canon_by_domain:
            attendants.setdefault(dom, []).append(b)
        else:
            unfiled.append(b)
    lines = ["| 文件 | 摘要 | ADR |", "|---|---|---|"]
    for dom in sorted(canon_by_domain):
        cb = canon_by_domain[dom]
        lines.append(_row(cb, files[cb]))                      # canonical main row
        for att in sorted(attendants.get(dom, [])):
            lines.append(_row(att, files[att], indent=True))   # indented attachment
    for b in sorted(unfiled):
        lines.append(_row(b, files[b]))
    n = len(files)
    return "\n".join(lines), n


def gen_ops(docs_dir):
    runbooks, refs = [], []
    for p in sorted(glob.glob(os.path.join(docs_dir, "*.md"))):
        b = os.path.basename(p)
        if b.lower() == "readme.md" or "template" in b.lower():
            continue
        fm = _fm(p)
        kind = fm.get("doc")
        if kind == "runbook":
            runbooks.append((b, fm))
        elif kind == "reference":
            refs.append((b, fm))
        # top-level docs with no ops frontmatter are not yet governed and stay out
        # of the index; the validator already warns about them
    out = []
    if runbooks:
        out += ["### Runbook(会再执行的操作程序)", "", "| 文件 | 摘要 |", "|---|---|"]
        out += [f"| [`{b}`]({b}) | {fm.get('summary') or fm.get('title') or b} |" for b, fm in runbooks]
        out.append("")
    if refs:
        out += ["### Reference(活参考:心智模型 / 机制考证)", "", "| 文件 | 摘要 |", "|---|---|"]
        out += [f"| [`{b}`]({b}) | {fm.get('summary') or fm.get('title') or b} |" for b, fm in refs]
    return "\n".join(out), len(runbooks) + len(refs)


def _splice(readme_path, block, header_if_new):
    """Replace between AUTO markers; create the file/section if markers absent."""
    wrapped = f"{START}\n{block}\n{END}"
    if os.path.isfile(readme_path):
        text = open(readme_path, encoding="utf-8").read()
        if BLOCK_RE.search(text):
            new = BLOCK_RE.sub(lambda _: wrapped, text)
        else:
            new = text.rstrip() + "\n\n" + header_if_new + "\n\n" + wrapped + "\n"
    else:
        new = header_if_new + "\n\n" + wrapped + "\n"
    open(readme_path, "w", encoding="utf-8").write(new)


def main():
    args = sys.argv[1:]
    if args and args[0] == "--ops":
        docs_dir = args[1] if len(args) > 1 else "docs"
        block, n = gen_ops(docs_dir)
        _splice(os.path.join(docs_dir, "README.md"), block,
                "# OC 顶层文档(runbook / reference)\n\n"
                "> ★索引自动生成★(`gen-design-index.py --ops`);现状真相在 `docs/design/`。")
        print(f"✓ 写出 {os.path.join(docs_dir,'README.md')}(顶层 {n} 篇 runbook/reference)")
    else:
        design_dir = args[0] if args else "docs/design"
        block, n = gen_design(design_dir)
        _splice(os.path.join(design_dir, "README.md"), block,
                "## 章节(chapters,自动生成)")
        print(f"✓ 写出 {os.path.join(design_dir,'README.md')} 章节表({n} 篇设计文档,按 canon 域分组)")


if __name__ == "__main__":
    main()
