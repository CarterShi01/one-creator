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


def _fm(path):
    with open(path, encoding="utf-8") as source:
        m = FM_RE.match(source.read())
    if not m:
        return {}
    try:
        return yaml.safe_load(m.group(1)) or {}
    except Exception:   # bad frontmatter must not crash the generator; the validator reports it
        return {}


def _load_branches():
    """The reader-oriented branches declared in docs/adr/design-branches.yaml."""
    here = os.path.dirname(os.path.abspath(__file__))
    for cand in (os.path.join(here, "..", "design-branches.yaml"),
                 os.path.join(here, "..", "..", "project", "documents", "design-branches.yaml")):
        if os.path.isfile(cand):
            return yaml.safe_load(open(cand, encoding="utf-8"))["branches"]
    sys.exit("ERROR: 找不到 design-branches.yaml(设计分区声明源)")


def _row(rel, fm, indent=False):
    title = fm.get("summary") or fm.get("title") or rel
    pad = "&nbsp;&nbsp;↳ " if indent else ""
    return f"| {pad}[`{rel}`]({rel}) | {title} |"


def gen_design(design_dir):
    """Project the tree: one section per declared design section, canon first, details indented.

    Grouping comes from the directory a chapter lives in, not from a field it
    declares about itself — a chapter cannot claim to belong somewhere it is not.
    """
    branches = _load_branches()
    lines, n = [], 0
    for br in branches:
        bdir = os.path.join(design_dir, br["dir"])
        chapters = {}
        for p in sorted(glob.glob(os.path.join(bdir, "*.md"))):
            b = os.path.basename(p)
            if b.lower() == "readme.md" or "template" in b.lower():
                continue
            chapters[b] = _fm(p)
        lines.append(f"### {br['dir']}/ — {br['question']}")
        lines.append("")
        if not chapters:
            lines += ["> 待建。", ""]
            continue
        lines += ["| 文件 | 摘要 |", "|---|---|"]
        canon = [b for b, fm in chapters.items() if fm.get("canon")]
        rest = sorted(b for b in chapters if b not in canon)
        for b in sorted(canon):
            lines.append(_row(f"{br['dir']}/{b}", chapters[b]))
        for b in rest:
            lines.append(_row(f"{br['dir']}/{b}", chapters[b], indent=True))
        lines.append("")
        n += len(chapters)
    # chapters still sitting flat in the root have not been filed into a branch yet
    loose = [os.path.basename(p) for p in sorted(glob.glob(os.path.join(design_dir, "*.md")))
             if os.path.basename(p).lower() != "readme.md"
             and "template" not in os.path.basename(p).lower()
             and os.path.basename(p) != "glossary.md"]
    if loose:
        lines += [f"### 未归枝({len(loose)} 篇,待消化)", "",
                  "> 这些章节还没有进入任何设计分区。它们不是现状的一部分,只是尚未重写完。", "",
                  "| 文件 | 摘要 |", "|---|---|"]
        for b in loose:
            lines.append(_row(b, _fm(os.path.join(design_dir, b))))
        lines.append("")
        n += len(loose)
    return "\n".join(lines).rstrip(), n


def gen_ops(docs_dir):
    runbooks, refs = [], []
    for p in sorted(glob.glob(os.path.join(docs_dir, "*.md"))):
        b = os.path.basename(p)
        if b.lower() == "readme.md" or "template" in b.lower():
            continue
        fm = _fm(p)
        if fm.get("status") != "current":
            continue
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
        print(f"✓ 写出 {os.path.join(design_dir,'README.md')} 章节表({n} 篇,按设计分区分组)")


if __name__ == "__main__":
    main()
