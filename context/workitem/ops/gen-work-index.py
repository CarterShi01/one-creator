#!/usr/bin/env python3
"""Generate the work-plane index (docs/work/README.md) from unit-dir frontmatter.

The index is a PROJECTION of each work unit's docs (doc/status/owner/summary), regenerated
between AUTO markers; hand-written intro outside the markers is preserved. CI diffs the output
(same discipline as gen-design-index / gen-adr-index).

Local flags this generator can see (Hermes-independent):
  - a unit with no spec.md (a work unit must say what is to be done)
  - a document with status:integrated (the validator also goes red; flagged here
    for visibility)
  - workitem_ref not matching the directory-name prefix
Hermes Card/DAG state is not the authority for work documents, so this script
covers only what is decidable inside the project.

Usage:  gen-work-index.py [WORK_DIR]     # default docs/work; a missing dir is a no-op
Deps: PyYAML.
"""
import os, re, sys, glob

try:
    import yaml
except ImportError:
    sys.exit("ERROR: 需要 PyYAML(pip install pyyaml)")

FM_RE = re.compile(r"^---\n(.*?)\n---\n", re.DOTALL)
START = "<!-- WORK-INDEX:START (auto, gen-work-index.py) -->"
END = "<!-- WORK-INDEX:END -->"
BLOCK_RE = re.compile(re.escape(START) + r".*?" + re.escape(END), re.DOTALL)
ST_TAG = {"draft": "🟡", "approved": "🟢", "in-progress": "🔵", "done": "🟣待积分",
          "integrated": "🔴integrated(应退役)"}

HEADER = """# 工作面索引(docs/work/)

> 工作面 = 「一次改变的状态」(流量;知识面 = 系统的状态,在 ../design 等)。
> 最小粒度 = Project × WorkItem:`docs/work/<workitem-id>-<slug>/`(ADR 0081)。
> 共享 Context 在 `context/`,角色产出在 `outputs/`/`reports/`,正式交付引用在 `artifact-index.yaml`。
> 生命周期 draft→approved→in-progress→done→integrated;done 后经积分边收割残余
> (决策→ADR · 现状→design · 教训→/learn · TODO→docs/TODO.md)再退役(归档/删,历史在 git)。
> ★本表自动生成(`gen-work-index.py`,勿手编);改 frontmatter 后重跑,CI 守 diff。

"""


def _fm(path):
    m = FM_RE.match(open(path, encoding="utf-8").read())
    if not m:
        return {}
    try:
        return yaml.safe_load(m.group(1)) or {}
    except Exception:   # bad frontmatter must not crash the generator; the validator reports it
        return {}


def gen(work_dir):
    rows = []
    for unit_path in sorted(p for p in glob.glob(os.path.join(work_dir, "*")) if os.path.isdir(p)):
        unit = os.path.basename(unit_path)
        docs = {}
        for p in sorted(glob.glob(os.path.join(unit_path, "**", "*.md"), recursive=True)):
            b = os.path.relpath(p, unit_path).replace(os.sep, "/")
            if "template" in b.lower():
                continue
            docs[b] = _fm(p)
        if not docs:
            rows.append(f"| [`{unit}/`]({unit}/) | *(空目录)* | | ⚠️ 无任何文档 |")
            continue
        # unit title/summary: prefer the spec's summary/title
        spec = docs.get("context/spec.md") or docs.get("spec.md", {})
        title = spec.get("summary") or spec.get("title") or \
            next((fm.get("summary") or fm.get("title") for fm in docs.values()
                  if fm.get("summary") or fm.get("title")), unit)
        chips = " · ".join(
            f"{b[:-3]}:{ST_TAG.get(fm.get('status'), fm.get('status') or '?')}"
            for b, fm in docs.items())
        owners = " ".join(sorted({str(fm.get("owner")) for fm in docs.values() if fm.get("owner")}))
        flags = []
        if "context/spec.md" not in docs and "spec.md" not in docs:
            flags.append("⚠️ 缺 spec.md")
        if any(fm.get("status") == "integrated" for fm in docs.values()):
            flags.append("🔴 integrated 滞留(应退役)")
        refs = {str(fm.get("workitem_ref")) for fm in docs.values() if fm.get("workitem_ref")}
        workitem_ids = {ref.rsplit("/", 1)[-1] for ref in refs}
        if any(unit != wid and not unit.startswith(wid + "-") for wid in workitem_ids):
            flags.append("⚠️ workitem_ref↔目录名不符")
        if any(fm.get("card") and not fm.get("workitem_ref") for fm in docs.values()):
            flags.append("⚠️ legacy card")
        rows.append(f"| [`{unit}/`]({unit}/) | {title} | {chips} | {owners} {' '.join(flags)} |")

    if not rows:
        table = "*(暂无活跃工作单元)*"
    else:
        table = "\n".join(["| 单元 | 摘要 | 文档状态 | owner / 标记 |", "|---|---|---|---|"] + rows)
    return START + "\n" + table + "\n" + END


def main():
    work_dir = sys.argv[1] if len(sys.argv) > 1 else "docs/work"
    if not os.path.isdir(work_dir):
        print(f"(no {work_dir}/ — 工作面未出生,跳过;不预铺空目录)")
        return 0
    block = gen(work_dir)
    readme = os.path.join(work_dir, "README.md")
    if os.path.isfile(readme):
        old = open(readme, encoding="utf-8").read()
        new = BLOCK_RE.sub(lambda _: block, old) if BLOCK_RE.search(old) else old.rstrip() + "\n\n" + block + "\n"
    else:
        new = HEADER + block + "\n"
    if not os.path.isfile(readme) or new != old:
        open(readme, "w", encoding="utf-8").write(new)
        print(f"✓ 写出 {readme}")
    else:
        print(f"✓ {readme} 无变化(幂等)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
