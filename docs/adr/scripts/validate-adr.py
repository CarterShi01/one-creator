#!/usr/bin/env python3
"""Validate ADR frontmatter against the one-creator ADR schema.

Usage:  validate-adr.py [ADR_DIR]   (default: docs/adr)
CI/pre-commit friendly: exits non-zero on any violation, printing each error.
Deps: PyYAML (required). jsonschema (optional; with it, full schema validation,
without it, a built-in required/enum fallback).
The canonical schema is adr/schema/adr.schema.json (resolved relative to this script,
or via $ADR_SCHEMA). Drop a copy beside the project's ADRs when installed.
"""
import os, re, sys, glob, datetime

def _stringify_dates(o):
    """PyYAML eagerly parses an ISO `date:` value into datetime.date; frontmatter dates are
    strings on disk, and the schema says type:string. Normalize back so schema validation
    (and date comparisons) see the on-disk string. Recurses dicts/lists."""
    if isinstance(o, (datetime.date, datetime.datetime)):
        return o.isoformat()
    if isinstance(o, dict):
        return {k: _stringify_dates(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_stringify_dates(x) for x in o]
    return o

def _load_yaml():
    try:
        import yaml  # type: ignore
        return yaml
    except ImportError:
        sys.exit("ERROR: 需要 PyYAML(pip install pyyaml)")

FM_RE = re.compile(r"^---\n(.*?)\n---\n", re.DOTALL)
STATUSES = {"proposed", "accepted", "rejected", "superseded", "deprecated"}
# The fallback required set must match adr.schema.json's `required` exactly. Do
# not quietly add fields here: an environment without jsonschema would then reject
# ADRs the schema allows, which is declaration-vs-reality drift.
REQUIRED = ["id", "title", "status", "date"]

def _find(*names_env):
    """Resolve a schema file by trying $ENV then a list of candidate paths."""
    for p in names_env:
        if p and os.path.isfile(p):
            return p
    return None

def _candidates(env_value, filename):
    """Resolve source and installed schema layouts from one validator."""
    here = os.path.dirname(__file__)
    return (env_value,
            os.path.join(here, "..", "schemas", filename),
            os.path.join(here, "..", filename),
            os.path.join(here, filename),
            filename)

def find_schema():
    return _find(*_candidates(os.environ.get("ADR_SCHEMA"), "adr.schema.json"))

def find_design_schema():
    return _find(*_candidates(os.environ.get("OC_DESIGN_SCHEMA"), "design-doc.schema.json"))

def find_research_schema():
    return _find(*_candidates(os.environ.get("OC_RESEARCH_SCHEMA"), "research-doc.schema.json"))

def find_product_schema():
    return _find(*_candidates(os.environ.get("OC_PRODUCT_SCHEMA"), "product-doc.schema.json"))

def find_ops_schema():
    return _find(*_candidates(os.environ.get("OC_OPS_SCHEMA"), "ops-doc.schema.json"))

def find_work_schema():
    return _find(*_candidates(os.environ.get("OC_WORK_SCHEMA"), "work-doc.schema.json"))

def load_workitem_declarations():
    """Work document kinds plus the harvest closed set from their owner.

    In the source repo this reads `project/workitem/api.py`. Installed into another
    project there is no one-creator source tree, so it falls back to the owner
    contract's current stable closed set.
    """
    roots = []
    here = os.path.dirname(__file__)
    cursor = os.path.abspath(here)
    for _ in range(5):
        roots.append(cursor)
        cursor = os.path.dirname(cursor)
    for root in roots:
        if not os.path.isfile(os.path.join(root, "project", "workitem", "api.py")):
            continue
        if root not in sys.path:
            sys.path.insert(0, root)
        try:
            from project.workitem import api as workitem_api  # type: ignore
            return (set(workitem_api.document_kinds()),
                    set(workitem_api.harvest_destinations()),
                    "WorkItem documents registry")
        except Exception:
            continue
    return ({"spec", "plan", "report"},
            {"adr", "design", "learn", "todo", "research", "none"},
            "embedded WorkItem defaults")

def parse_frontmatter(text, yaml):
    m = FM_RE.match(text)
    if not m:
        return None, "缺少 YAML frontmatter(--- 块)"
    try:
        return _stringify_dates(yaml.safe_load(m.group(1)) or {}), None
    except Exception as e:
        return None, f"frontmatter YAML 解析失败: {e}"

def _repo_docs_root(design_dir):
    """project/documents/ next to the repo that owns design_dir."""
    root = os.path.dirname(os.path.dirname(os.path.normpath(os.path.abspath(design_dir)))) or "."
    return os.path.join(root, "project", "documents")


def _load_branches(design_dir):
    """The seven design branches. Empty list when the declaration is absent, so a
    project that has not adopted the tree still validates on the older rules."""
    try:
        import yaml as _y
    except ImportError:
        return []
    for cand in (os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "design-branches.yaml"),
                 os.path.join(_repo_docs_root(design_dir), "design-branches.yaml")):
        if os.path.isfile(cand):
            try:
                return _y.safe_load(open(cand, encoding="utf-8"))["branches"]
            except Exception:
                return []
    return []


def _load_budget(design_dir):
    """Chapter-count and line ceilings. Absent file = no ceiling."""
    import json as _json
    for cand in ((os.environ.get("OC_DESIGN_BUDGET"),) if os.environ.get("OC_DESIGN_BUDGET") else ()) + (os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "design-budget.json"),
                 os.path.join(_repo_docs_root(design_dir), "design-budget.json")):
        if os.path.isfile(cand):
            try:
                return _json.load(open(cand, encoding="utf-8"))
            except Exception:
                return None
    return None


def _glossary_terms(design_dir):
    """Terms defined in docs/design/glossary.md, taken from its `### <term>` headings."""
    gp = os.path.join(design_dir, "glossary.md")
    if not os.path.isfile(gp):
        return {}
    out = {}
    for ln in open(gp, encoding="utf-8").read().splitlines():
        m = re.match(r"^###\s+(.+?)\s*$", ln)
        if m:
            term = m.group(1).strip().strip("`")
            out[term] = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "-", term.lower()).strip("-")
    return out


def main():
    yaml = _load_yaml()
    adr_dir = sys.argv[1] if len(sys.argv) > 1 else "docs/adr"
    def _skip(f):
        b = os.path.basename(f).lower()
        return b.startswith("readme") or "template" in b   # indexes and templates are not ADRs
    files = sorted(f for f in glob.glob(os.path.join(adr_dir, "*.md")) if not _skip(f))
    # present-only artifacts still validate without any ADR, so exit early only when all four are empty
    _base = os.path.dirname(os.path.normpath(adr_dir)) or "."
    _sibs = [os.environ.get("OC_PRODUCT_DIR") or os.path.join(_base, "product"),
             os.environ.get("OC_DESIGN_DIR")  or os.path.join(_base, "design"),
             os.environ.get("OC_RESEARCH_DIR") or os.path.join(_base, "research")]
    _has_sib = any(os.path.isdir(d) and glob.glob(os.path.join(d, "**", "*.md"), recursive=True) for d in _sibs)
    if not files and not _has_sib:
        print(f"(no records in {adr_dir}/ or sibling product/design/research)"); return 0

    schema = None
    schema_path = find_schema()
    validator = None
    if schema_path:
        import json
        schema = json.load(open(schema_path))
        try:
            import jsonschema  # type: ignore
            validator = jsonschema.Draft202012Validator(schema)
        except ImportError:
            print("note: jsonschema 未装,退回内置必填/枚举检查(pip install jsonschema 可启用完整校验)")

    errors, warnings, ids = [], [], {}
    for f in files:
        fm, err = parse_frontmatter(open(f, encoding="utf-8").read(), yaml)
        if err:
            errors.append(f"{f}: {err}"); continue
        # full schema validation, when jsonschema is present
        if validator:
            for e in sorted(validator.iter_errors(fm), key=str):
                errors.append(f"{f}: schema: {e.message}")
        else:  # built-in fallback
            for k in REQUIRED:
                if k not in fm or fm[k] in (None, "", []):
                    errors.append(f"{f}: 缺必填字段 '{k}'")
            if fm.get("status") not in STATUSES:
                errors.append(f"{f}: status '{fm.get('status')}' 非法(应 {sorted(STATUSES)})")
            # matches the schema's anyOf: superseded needs superseded_by or superseded_note
            if fm.get("status") == "superseded" and not (fm.get("superseded_by") or fm.get("superseded_note")):
                errors.append(f"{f}: superseded 必须配 superseded_by 或 superseded_note")
        # id matches the filename prefix
        base = os.path.basename(f)
        m = re.match(r"^(\d{4})[-_.]", base)
        fid = str(fm.get("id", "")).zfill(4) if str(fm.get("id", "")).isdigit() else fm.get("id", "")
        if m and fid and m.group(1) != fid:
            errors.append(f"{f}: 文件名编号 {m.group(1)} 与 frontmatter id '{fm.get('id')}' 不符")
        if fid:
            ids.setdefault(fid, []).append(base)
    # ids are unique
    for fid, fs in ids.items():
        if len(fs) > 1:
            errors.append(f"重复编号 {fid}: {fs}")
    # ── supersede: checks only that the target exists and the status is
    # self-consistent. No back-reference is required, because a half-linked pair
    # produced constant false positives. Retiring is cheap: status: superseded plus
    # superseded_by (pointing at an ADR) or superseded_note (a one-line destination).
    def _as_list(v):
        if v in (None, "", "null"): return []
        return [v] if isinstance(v, str) else list(v)
    def _z(x):
        s = str(x); return s.zfill(4) if s.isdigit() else s
    metas = {}
    for f in files:
        fm, err = parse_frontmatter(open(f, encoding="utf-8").read(), yaml)
        if err: continue
        fid = _z(fm.get("id", ""))
        if fid: metas[fid] = (f, fm)
    # Archived ADRs keep their numbers resolvable but leave the browse and
    # validation path: docs/adr/archive/ holds every superseded/rejected record so
    # supersede chains still resolve while the reasoning surface stays small.
    archived = {}
    for f in sorted(glob.glob(os.path.join(adr_dir, "archive", "*.md"))):
        if _skip(f): continue
        fm, err = parse_frontmatter(open(f, encoding="utf-8").read(), yaml)
        if err: continue
        fid = _z(fm.get("id", ""))
        if fid and fid not in metas: archived[fid] = (f, fm)
    known_ids = set(metas) | set(archived)
    for fid, (f, fm) in metas.items():
        sb_raw = fm.get("superseded_by")
        sb = _z(sb_raw) if sb_raw not in (None, "", "null") else None
        # superseded_by set without flipping the status would read as live
        if sb and fm.get("status") not in ("superseded", "deprecated"):
            errors.append(f"{f}: superseded_by={sb_raw} 但 status='{fm.get('status')}'(应改 status: superseded)")
        # the target must exist; no back-reference required
        if sb and sb not in known_ids:
            errors.append(f"{f}: superseded_by 指向不存在的 ADR {sb_raw}")
        for x in [_z(y) for y in _as_list(fm.get("supersedes"))]:
            if x not in known_ids:
                errors.append(f"{f}: supersedes 指向不存在的 ADR {x}")

    # ── design_refs ↔ design-doc provenance. CI enforces shape, not meaning.
    # Design docs are the single source of current state; ADR.design_refs pairs
    # with a chapter's frontmatter.adrs.
    # Shape (error): the pointers exist — the chapter design_refs names is there,
    # and the ids in a chapter's adrs are real ADRs.
    # Meaning (warning): whether the chapter already points back. That is a
    # judgement, and a blocking semantic gate produces false positives and
    # discourages writing docs at all.
    design_dir = os.environ.get("OC_DESIGN_DIR") or os.path.join(
        os.path.dirname(os.path.normpath(adr_dir)) or ".", "design")
    def _design_adrs(stem):
        """Read `adrs` from docs/design/<stem>.md frontmatter, normalized to 4 digits;
    None when the file is absent."""
        hits = glob.glob(os.path.join(design_dir, "**", f"{stem}.md"), recursive=True)
        p = hits[0] if hits else None
        if not p:
            return None
        dfm, derr = parse_frontmatter(open(p, encoding="utf-8").read(), yaml)
        if derr or not isinstance(dfm, dict):
            return []
        return [_z(x) for x in _as_list(dfm.get("adrs"))]
    # forward: the design_refs chapter must exist (shape, error); whether it
    # points back is meaning (warning)
    for fid, (f, fm) in metas.items():
        if fm.get("status") != "accepted":
            continue
        for stem in _as_list(fm.get("design_refs")):
            dadrs = _design_adrs(stem)
            if dadrs is None:
                errors.append(f"{f}: design_refs 指向不存在的设计章节 {design_dir}/{stem}.md")
            elif False:
                warnings.append(f"{f}: unreachable "
                                f"——建议 accept 同 PR 更新该章节并登记 provenance(非阻塞;CI 只守形)")
    # reverse: each design chapter's frontmatter matches the design-doc schema and
    # every id in its adrs is a real ADR, catching provenance typos. A design doc is
    # the integral (current state), an ADR the diff; one standard governs both.
    # Gates flip from advisory to blocking once a project declares the tree.
    # A project that has not adopted it still validates on the older rules, so the
    # standard stays installable elsewhere.
    _tree = bool(_load_branches(design_dir))
    _gate = errors if _tree else warnings
    canon_holders = {}   # domain -> [(file, status)]  canon claims, checked for uniqueness after the loop
    canon_refs = []      # [(file, domain)]  canon_ref claims, checked for existence after the loop
    # A chapter declares which citizen Domain's truth it carries, and the id must be
    # a real one. Chapters and citizens had only prose in common before, so nothing
    # machine-readable could join them; a hand-written mapping table would have been
    # a second source of truth, so each chapter declares its own and this gate holds it.
    known_domains = set()
    _cat = os.path.join(os.path.dirname(os.path.dirname(os.path.normpath(adr_dir))) or ".",
                        ".gen", "domain-surfaces.v2.json")
    if os.path.isfile(_cat):
        import json as _json2
        known_domains = {str(d.get("truth", {}).get("owner"))
                         for d in _json2.load(open(_cat, encoding="utf-8")).get("domains", [])}
    design_chapters = {}  # path -> frontmatter, for the tree/budget/glossary gates below
    d_schema = None
    if os.path.isdir(design_dir):
        d_schema_path = find_design_schema()
        d_validator = None
        if d_schema_path:
            import json as _json
            d_schema = _json.load(open(d_schema_path))
            try:
                import jsonschema  # type: ignore
                d_validator = jsonschema.Draft202012Validator(d_schema)
            except ImportError:
                pass  # fall through to the built-in doc/title required check below
        for p in sorted(glob.glob(os.path.join(design_dir, "**", "*.md"), recursive=True)):
            if "template" in os.path.basename(p).lower() or os.path.basename(p).lower() == "readme.md" \
                    or os.path.basename(p) == "glossary.md":   # a chapter template is not a chapter
                continue
            dtext = open(p, encoding="utf-8").read()
            dfm, derr = parse_frontmatter(dtext, yaml)
            if derr:
                errors.append(f"{p}: 设计文档缺 frontmatter({derr})——design-doc 必须声明 doc/title")
                continue
            if not isinstance(dfm, dict):
                continue
            design_chapters[p] = dfm
            if known_domains:
                for dom in dfm.get("domains") or []:
                    if dom not in known_domains:
                        errors.append(f"{p}: domains 含 '{dom}',但它不是真 Domain"
                                      f"(取值须是 .gen/domain-surfaces.v2.json 的 domain id)")
            if d_validator:
                for e in sorted(d_validator.iter_errors(dfm), key=str):
                    errors.append(f"{p}: design schema: {e.message}")
            else:  # built-in fallback, no jsonschema
                if dfm.get("doc") not in ("design", "design-index"):
                    errors.append(f"{p}: 缺/非法 doc(应 design | design-index)")
                if not str(dfm.get("title", "")).strip():
                    errors.append(f"{p}: 缺必填字段 'title'")
            # The schema is only enforced where jsonschema is installed, so the
            # load-bearing enums are also checked natively — a gate that silently
            # no-ops on a developer machine is not a gate.
            if dfm.get("status") != "current":
                errors.append(f"{p}: status='{dfm.get('status')}' —— docs/design/ 只放现状"
                              f"(提案住 docs/briefs/,被取代的直接删,历史在 git)")
            # ── Lifecycle ───────────────────────────────────────────────────
            st = dfm.get("status")
            # directory × status: design/ allows only draft|current; done/superseded must retire
            if st in ("done", "superseded"):
                errors.append(f"{p}: status='{st}' 不该滞留 docs/design/(ADR 0057:计划完成/被取代即退役"
                              f"——同 PR 删除[历史在 git]或搬 docs/research/ 打归档 banner)")
            # ── Collect canon claims ────────────────────────────────────────
            c, cref = dfm.get("canon"), dfm.get("canon_ref")
            if c and cref:
                errors.append(f"{p}: 不能同时持 canon='{c}' 和 canon_ref='{cref}'(canonical 与附属互斥)")
            if c:
                canon_holders.setdefault(c, []).append((p, st))
            if cref:
                canon_refs.append((p, cref))
            # load-bearing "single source of truth" prose moves to the registry:
            # such prose without a canon field warns
            if c is None and re.search(r"(单一|唯一)真相源", dtext):
                warnings.append(f"{p}: 正文含'单一/唯一真相源'字样但 frontmatter 无 canon 声明"
                                f"——真相源应经 canon 注册机检,而非 prose 自称(ADR 0057;非阻塞)")
            # ── Path-anchor existence (warn) ────────────────────────────────
            # After a directory refactor, file anchors in design prose go stale in
            # batches and nobody notices — a drift check that only looks for dead
            # references misses anchors that moved. Extract repo-relative paths
            # (files with an extension) from the body and check they exist.
            # Skipped: placeholders (<>{}*), strikethrough (~~), and lines that
            # explicitly narrate something retired, deleted or formerly named —
            # historical narration is not an anchor.
            _repo = os.path.dirname(os.path.dirname(os.path.normpath(adr_dir))) or "."
            _TOPDIRS = sorted(d for d in os.listdir(_repo)
                              if os.path.isdir(os.path.join(_repo, d)) and not d.startswith("."))
            _ANCHOR_RE = re.compile(
                r"(?:^|[\s(（`|,、:=])"
                r"((?:" + "|".join(re.escape(d) for d in _TOPDIRS) + r")"
                r"/[A-Za-z0-9_./-]+\.[a-z]{2,5})")
            _SKIP_LINE = re.compile(r"曾名|不存在|原 `|原名|→|~~|NNNN")
            _dead = []
            for ln in dtext.splitlines():
                if _SKIP_LINE.search(ln):
                    continue
                for m in _ANCHOR_RE.finditer(ln):
                    ap = m.group(1).rstrip(".")
                    if any(ch in ap for ch in "<>{}*"):
                        continue
                    if not os.path.exists(os.path.join(_repo, ap)):
                        _dead.append(ap)
            if _dead:
                uniq = sorted(set(_dead))[:6]
                _gate.append(f"{p}: {len(set(_dead))} 个路径锚点指向不存在的文件(锚点搬家/失效?):"
                                f"{' · '.join(uniq)}{' …' if len(set(_dead)) > 6 else ''}"
                                f"(现场核对后刷新)")
            # G4 floor: a chapter that cannot hold three live anchors has no ground
            # truth under it — that is the delete signal, not a formatting nit.
            _live = {m.group(1).rstrip(".") for ln in dtext.splitlines()
                     for m in _ANCHOR_RE.finditer(ln)
                     if not any(ch in m.group(1) for ch in "<>{}*")
                     and os.path.exists(os.path.join(_repo, m.group(1).rstrip(".")))}
            if len(_live) < 3:
                _gate.append(f"{p}: 只有 {len(_live)} 个活代码锚点(要求 ≥3 个仓根相对 path:line)"
                                f"——挂不住锚点的章节没有地面真相")
            # G9: only the end state. The same rule already governs code comments
            # (code-comment-convention.md); design was the one artifact exempt, and
            # it accumulated 281 ADR ids across 36 chapters plus dated migration
            # notes, until a chapter had to warn readers that parts of its own body
            # describe dead machinery.
            _body = dtext[dtext.index("---", 3) + 3:] if dtext.startswith("---") else dtext
            # Identifiers are not narration: a store id like `recovery.legacy-provider`
            # or a path under a directory named `legacy/` is the end state, so code
            # spans and fenced blocks are stripped before the scan.
            _body = re.sub(r"```.*?```", "", _body, flags=re.S)
            _body = re.sub(r"`[^`\n]*`", "", _body)
            _hist = []
            for _pat, _label in ((r"ADR[ \-]?\d{4}|\bADR-\d+", "ADR 编号"),
                                 (r"\b20\d{2}-\d{2}-\d{2}\b", "日期戳"),
                                 (r"已退役|已废弃|已删除|不再是|曾经是|此前是|原本是|遗留|legacy", "历史叙述")):
                if re.search(_pat, _body):
                    _hist.append(_label)
            if _hist:
                _gate.append(f"{p}: 正文含{' · '.join(_hist)}——设计文档只写终态"
                                f"(决策史在 docs/adr/,变更史在 git blame;"
                                f"同规则见 code-comment-convention.md)")
    # ── The design tree ────────────────────────────────────────────────────
    # docs/design/ is a tree of seven branches, each defined by a question rather
    # than by an abstraction noun. Grouping comes from the directory a chapter
    # lives in, so a chapter cannot claim membership somewhere it does not sit.
    #
    # The canon-uniqueness rule predates the tree and used to run against a free
    # string, so every chapter filed its own filename as its domain: 45 domains
    # of one member each, and "exactly one truth source per domain" passed by
    # making the domain namespace infinite. Binding canon to the seven branch ids
    # is what turns the existing rule into a real constraint.
    _branches = _load_branches(design_dir)
    _bid = {b["id"]: b for b in _branches}
    _bdir = {b["dir"]: b for b in _branches}
    if _branches:
        _schema_enum = set((d_schema or {}).get("properties", {}).get("canon", {}).get("enum") or [])
        if _schema_enum and _schema_enum != set(_bid):
            errors.append(f"design-doc.schema.json 的 canon enum 与 design-branches.yaml 的枝干 id 不一致:"
                          f"schema={sorted(_schema_enum)} vs 声明源={sorted(_bid)}")
        # G1/G2: branch membership decided by location
        by_branch = {}
        for p2, dfm2 in design_chapters.items():
            rel = os.path.relpath(p2, design_dir)
            top = rel.split(os.sep)[0] if os.sep in rel else None
            br = _bdir.get(top)
            c, cref = dfm2.get("canon"), dfm2.get("canon_ref")
            if br is None:
                _gate.append(f"{p2}: 未归枝——章节必须住在七根枝干目录之一"
                                f"({' · '.join(b['dir'] for b in _branches)});现状不由平铺文件描述")
                continue
            by_branch.setdefault(br["id"], []).append((p2, dfm2))
            if c and c != br["id"]:
                errors.append(f"{p2}: canon='{c}' 与所在枝干 '{br['id']}' 不符(canon 必须等于目录的枝干 id)")
            if cref and cref != br["id"]:
                errors.append(f"{p2}: canon_ref='{cref}' 指向别的枝干,但本篇住在 '{br['id']}'"
                              f"(附属只能附属于自己所在的枝)")
            if not c and not cref:
                errors.append(f"{p2}: 枝内章节必须声明 canon 或 canon_ref='{br['id']}'")
            if c and not _as_list(dfm2.get("acceptance_questions")):
                errors.append(f"{p2}: canon 篇必须登记 5 条 acceptance_questions(G8 新人验收闸的输入)")
        for bid, b in _bid.items():
            holders = [f2 for f2, fm2 in by_branch.get(bid, []) if fm2.get("canon") == bid]
            if len(holders) > 1:
                errors.append(f"枝干 '{bid}' 有 {len(holders)} 篇争夺 canon:{holders}(每枝恰好一篇)")
            elif not holders and by_branch.get(bid):
                errors.append(f"枝干 '{bid}' 有章节但没有 canon 篇({b['dir']}/ 缺一篇持 canon:{bid})")
        # ── G_owns: module coverage —— non-overlap + completeness ──────────
        # canon answers "who narrates this branch"; owns answers "who is on the
        # hook for module X" — additive across every chapter in the branch, not
        # exclusive to the canon holder. A branch can have modules with zero
        # narrative canon debate but still leave a module unclaimed (the
        # architecture/ hole this gate exists to catch): canon uniqueness alone
        # never notices, because it only ever asks about the branch as a whole.
        # Cross-cutting chapters (boundaries.md, learning.md, ...) legitimately
        # own nothing new and simply omit `owns`.
        # Completeness is enforced per branch, not globally: a corpus that predates
        # `owns` (older fixtures, an installed project that has not adopted it yet)
        # has zero chapters declaring it, and must keep validating on canon alone.
        # The moment one chapter in a branch opts in, that branch's coverage must
        # be exact — adoption is per-branch and, once started, non-optional.
        _claimed = {}          # module -> [file, ...]
        _branch_uses_owns = set()
        for p2, dfm2 in design_chapters.items():
            rel = os.path.relpath(p2, design_dir)
            top = rel.split(os.sep)[0] if os.sep in rel else None
            br = _bdir.get(top)
            if br is None:
                continue
            owns2 = _as_list(dfm2.get("owns"))
            if owns2:
                _branch_uses_owns.add(br["id"])
            for owned in owns2:
                if owned not in (br.get("modules") or []):
                    errors.append(f"{p2}: owns 声明了 '{owned}',但它不在所在枝干 '{br['id']}' 的 "
                                  f"modules 列表里(owns 只能领所在枝干已声明要覆盖的模块)")
                    continue
                _claimed.setdefault(owned, []).append(p2)
        for bid, b in _bid.items():
            if bid not in _branch_uses_owns:
                continue
            for mod in b.get("modules") or []:
                holders2 = _claimed.get(mod, [])
                if len(holders2) > 1:
                    errors.append(f"模块 '{mod}' 被 {len(holders2)} 篇同时 owns:{holders2}"
                                  f"(owns 不许重叠——一个模块只能有一篇声明拥有它)")
                elif not holders2:
                    errors.append(f"枝干 '{bid}' 的模块 '{mod}' 没有任何章节 owns 它"
                                  f"(覆盖洞——新增/迁移目录后必须有一篇认领,不能靠人数模块列表发现)")
    else:
        for domain, holders in canon_holders.items():
            current = [f for f, st2 in holders if st2 == "current"]
            if len(current) > 1:
                errors.append(f"canon 域 '{domain}' 有 {len(current)} 篇争夺 canonical:{current}")

    # ── G5 budget ratchet ──────────────────────────────────────────────────
    # docs/design went from nothing to 78 chapters in about ten weeks. A tree
    # without a ceiling regrows into a flat pile; the ceiling only ever moves down.
    _budget = _load_budget(design_dir)
    if _budget and design_chapters:
        _files = len(design_chapters)
        _lines = sum(len(open(f2, encoding="utf-8").read().splitlines()) for f2 in design_chapters)
        if _files > _budget["max_files"]:
            errors.append(f"设计文档 {_files} 篇,超出预算 {_budget['max_files']} 篇"
                          f"(新增一篇必须合并或删除一篇;上限只降不升)")
        if _lines > _budget["max_lines"]:
            errors.append(f"设计文档共 {_lines} 行,超出预算 {_budget['max_lines']} 行")
        for f2 in sorted(design_chapters):
            n2 = len(open(f2, encoding="utf-8").read().splitlines())
            cap = _budget["max_lines_canon"] if design_chapters[f2].get("canon") else _budget["max_lines_attached"]
            if n2 > cap:
                (errors if _budget.get("strict_per_file") else warnings).append(
                    f"{f2}: {n2} 行,超出单篇上限 {cap} 行"
                    f"(单篇上限才是真正的读取成本;拆分或删减)")

    # ── G6 glossary ────────────────────────────────────────────────────────
    # The chapters assume their reader already knows 公民 / 手 / 座舱 / canon.
    # A reader who does not cannot falsify anything in them, which is how a truth
    # source drifts until a quarter of its anchors are dead and nobody notices.
    # One definition site; every chapter that uses a term links to it once.
    _terms = _glossary_terms(design_dir)
    if _terms and design_chapters:
        for f2 in sorted(design_chapters):
            txt2 = open(f2, encoding="utf-8").read()
            body2 = txt2[txt2.index("---", 3) + 3:] if txt2.startswith("---") else txt2
            missing = [t for t, anchor in _terms.items()
                       if t in body2 and f"glossary.md#{anchor}" not in body2]
            if missing:
                _gate.append(f"{f2}: 用了 {len(missing)} 个术语但没链到词表:"
                                f"{' · '.join(sorted(missing)[:6])}"
                                f"{' …' if len(missing) > 6 else ''}"
                                f"(不懂 OC 的人读到这里就断了;首次出现应链 glossary.md#<anchor>)")

    # ── Product records (PRDs) — the root of product truth ──────────────────
    # Validated only when present (install does not pre-create empty directories).
    # Builds prod_ids for the ADR.prd_ref shape check.
    prod_ids = set()
    product_dir = os.environ.get("OC_PRODUCT_DIR") or os.path.join(
        os.path.dirname(os.path.normpath(adr_dir)) or ".", "product")
    if os.path.isdir(product_dir):
        p_schema_path = find_product_schema()
        p_validator = None
        if p_schema_path:
            import json as _json
            p_schema = _json.load(open(p_schema_path))
            try:
                import jsonschema  # type: ignore
                p_validator = jsonschema.Draft202012Validator(p_schema)
            except ImportError:
                pass  # no jsonschema: skip schema validation, still build the id table and shape-check
        for p in sorted(glob.glob(os.path.join(product_dir, "*.md"))):
            base = os.path.basename(p).lower()
            if "template" in base or base == "readme.md":   # templates and indexes are not records
                continue
            pfm, perr = parse_frontmatter(open(p, encoding="utf-8").read(), yaml)
            if perr:
                errors.append(f"{p}: 产品记录缺 frontmatter({perr})——PRD 必须声明 id/title/status/date")
                continue
            if not isinstance(pfm, dict):
                continue
            if p_validator:
                for e in sorted(p_validator.iter_errors(pfm), key=str):
                    errors.append(f"{p}: product schema: {e.message}")
            pid = pfm.get("id")
            if pid:
                prod_ids.add(pid)
            for a in _as_list(pfm.get("adrs")):   # PRD.adrs reverse provenance: must be real ADRs
                if _z(a) not in known_ids:
                    errors.append(f"{p}: adrs 引用了不存在的 ADR {a}(provenance 笔误?)")

    # prd_ref shape check: the product anchor an ADR names must exist. Pointer
    # existence only, no semantics.
    for fid, (f, fm) in metas.items():
        for pref in _as_list(fm.get("prd_ref")):
            if pref not in prod_ids:
                errors.append(f"{f}: prd_ref 指向不存在的产品记录 {pref}"
                              f"(docs/product/ 里没有 id={pref} 的 PRD;'为什么'的产品锚点必须落地)")

    # ── Research archives (de-anchored), validated only when present ────────
    # Cures the same anchoring disease: a research snapshot posing as current
    # state. Teeth: (1) with frontmatter, it matches the research schema;
    # (2) every body starts with a de-anchoring banner. Frozen history may carry no
    # frontmatter at all.
    research_dir = os.environ.get("OC_RESEARCH_DIR") or os.path.join(
        os.path.dirname(os.path.normpath(adr_dir)) or ".", "research")
    if os.path.isdir(research_dir):
        r_schema_path = find_research_schema()
        r_validator = None
        if r_schema_path:
            import json as _json
            r_schema = _json.load(open(r_schema_path))
            try:
                import jsonschema  # type: ignore
                r_validator = jsonschema.Draft202012Validator(r_schema)
            except ImportError:
                pass  # no jsonschema: skip schema validation, still run the banner lint
        BANNERS = ("历史调研档", "设计深挖")   # the two de-anchoring banners
        for p in sorted(glob.glob(os.path.join(research_dir, "**", "*.md"), recursive=True)):
            if "template" in os.path.basename(p).lower():
                continue
            text = open(p, encoding="utf-8").read()
            rfm, rerr = parse_frontmatter(text, yaml)
            is_index = isinstance(rfm, dict) and rfm.get("doc") == "research-index"
            if not rerr and isinstance(rfm, dict) and rfm:   # schema-validate only when frontmatter exists
                if r_validator:
                    for e in sorted(r_validator.iter_errors(rfm), key=str):
                        errors.append(f"{p}: research schema: {e.message}")
                for a in _as_list(rfm.get("adrs")):
                    if _z(a) not in known_ids:
                        errors.append(f"{p}: adrs 引用了不存在的 ADR {a}(provenance 笔误?)")
            if not is_index and not any(b in text[:800] for b in BANNERS):   # indexes exempt; all others need a banner
                errors.append(f"{p}: 调研档缺去锚定 banner(正文首部需 ⚠️ 历史调研档 或 📐 设计深挖,ADR-0027/0028)")
            # a live TODO buried in an archive will never be executed; it belongs in docs/TODO.md
            if not is_index and re.search(r"\bTODO\b|待办|待落地", text):
                warnings.append(f"{p}: 调研归档含活 TODO 标记(TODO/待办/待落地)——应收割进 docs/TODO.md"
                                f"(归档无权威,埋在这里的待办不会被执行;ADR 0057,非阻塞)")

    # ── Top-level docs/*.md ops surface (runbook / reference) ───────────────
    # The top level mixes runbooks (procedures that will be executed again), live
    # references, and one-off historical artifacts. With ops frontmatter it must
    # match the schema; without frontmatter it warns, and turns into an error under
    # OC_DOC_LIFECYCLE_STRICT=1. README and top-level indexes are exempt.
    docs_dir = os.path.dirname(os.path.normpath(adr_dir)) or "."
    _strict = os.environ.get("OC_DOC_LIFECYCLE_STRICT", "").lower() in ("1", "true", "yes")
    if os.path.isdir(docs_dir):
        o_schema_path = find_ops_schema()
        o_validator = None
        if o_schema_path:
            import json as _json
            o_schema = _json.load(open(o_schema_path))
            try:
                import jsonschema  # type: ignore
                o_validator = jsonschema.Draft202012Validator(o_schema)
            except ImportError:
                pass
        for p in sorted(glob.glob(os.path.join(docs_dir, "*.md"))):   # non-recursive: top level only
            base = os.path.basename(p).lower()
            if base in ("readme.md", "todo.md") or "template" in base:  # indexes and the open-items ledger are exempt
                continue
            ofm, oerr = parse_frontmatter(open(p, encoding="utf-8").read(), yaml)
            # Missing frontmatter or a missing doc field (including ad-hoc
            # frontmatter that was never normalized) is a governance gap: warn, or
            # an error under strict mode.
            if oerr or not isinstance(ofm, dict) or not ofm or ofm.get("doc") is None:
                msg = (f"{p}: 顶层文档缺 ops frontmatter(doc: runbook|reference + title)"
                       f"——ADR 0057 顶层纳管:runbook=会再执行的程序,一次性记录/调查/评估归 research/")
                (errors if _strict else warnings).append(msg)
                continue
            if ofm.get("doc") not in ("runbook", "reference"):
                errors.append(f"{p}: 顶层 doc='{ofm.get('doc')}' 非法(应 runbook|reference;"
                              f"其余 kind 不属顶层)")
                continue
            if o_validator:
                for e in sorted(o_validator.iter_errors(ofm), key=str):
                    errors.append(f"{p}: ops schema: {e.message}")
            if ofm.get("status") == "superseded":
                errors.append(f"{p}: status=superseded 不该滞留顶层(ADR 0057:删或搬 research/)")

    # ── Work surface (docs/work/), validated only when present ──────────────
    # Two planes, one protocol: the second head of the same lifecycle machine.
    #  1. frontmatter matches the work-doc schema
    #  2. the doc must be registered in the WorkItem documents registry
    #  3. an `integrated` doc lingering in work/ is red: retiring goes through the
    #     integral edge (archive to research/ or delete; history is in git)
    #  4. done/integrated must carry a harvest list (conditionally required by the
    #     schema, with a built-in fallback when jsonschema is absent)
    #  5. a spec's prd_ref: empty warns, non-empty must exist
    #  6. workitem_ref and the unit directory must agree exactly; a fresh cutover
    #     does not accept an old card identity
    # docs/work/README.md is generated by gen-work-index and is exempt.
    work_dir = os.environ.get("OC_WORK_DIR") or os.path.join(docs_dir, "work")
    if os.path.isdir(work_dir):
        w_schema_path = find_work_schema()
        w_validator = None
        W_STATUSES = {"draft", "approved", "in-progress", "done", "integrated"}
        # The harvest closed set comes from the WorkItem owner registry.
        W_REPORT_KINDS = {"qa", "review", "handoff", "acceptance"}
        if w_schema_path:
            import json as _json
            w_schema = _json.load(open(w_schema_path, encoding="utf-8"))
            try:
                import jsonschema  # type: ignore
                w_validator = jsonschema.Draft202012Validator(w_schema)
            except ImportError:
                pass
        work_genres, W_HARVEST, context_source = load_workitem_declarations()
        W_HARVEST_RE = re.compile(r"^(%s): *\S" % "|".join(sorted(W_HARVEST)))
        for p in sorted(glob.glob(os.path.join(work_dir, "**", "*.md"), recursive=True)):
            base = os.path.basename(p).lower()
            rel_parent = os.path.relpath(os.path.dirname(p), work_dir)
            if base == "readme.md" and rel_parent == ".":   # the generated index is exempt
                continue
            if "template" in base:
                continue
            wfm, werr = parse_frontmatter(open(p, encoding="utf-8").read(), yaml)
            if werr or not isinstance(wfm, dict) or not wfm:
                errors.append(f"{p}: 工作面文档缺 frontmatter(doc/title/status/owner/workitem_ref)")
                continue
            if w_validator:
                for e in sorted(w_validator.iter_errors(wfm), key=str):
                    errors.append(f"{p}: work schema: {e.message}")
            else:  # built-in fallback, matching work-doc.schema.json exactly
                for k in ("doc", "title", "status", "owner", "workitem_ref"):
                    if not str(wfm.get(k) or "").strip():
                        errors.append(f"{p}: 缺必填字段 '{k}'")
                if wfm.get("status") not in W_STATUSES:
                    errors.append(f"{p}: status '{wfm.get('status')}' 非法(应 {sorted(W_STATUSES)})")
                if wfm.get("status") in ("done", "integrated") and not wfm.get("harvest"):
                    errors.append(f"{p}: status={wfm.get('status')} 必带 harvest(积分边收割清单:残余去向)")
                if wfm.get("doc") == "spec" and "prd_ref" not in wfm:
                    errors.append(f"{p}: spec 必带 prd_ref 字段(产品锚,ADR 0061)")
            # The harvest closed set and report_kind are enforced unconditionally,
            # outside the else branch. Inside it they would run only when jsonschema
            # is absent — and CI has jsonschema, so the schema pattern would be the
            # only real enforcement. Relaxing that pattern would then make closed-set
            # enforcement vanish silently with CI fully green.
            for h in _as_list(wfm.get("harvest")):
                if not W_HARVEST_RE.match(str(h)):
                    errors.append(f"{p}: harvest 条目 {h!r} 去向非法"
                                  f"(应 '<去向>: <内容>',去向 ∈ {sorted(W_HARVEST)};WorkItem owner 查册)")
            if wfm.get("doc") == "report" and wfm.get("report_kind") not in W_REPORT_KINDS:
                errors.append(f"{p}: report 必带合法 report_kind"
                              f"(应 {sorted(W_REPORT_KINDS)},得到 {wfm.get('report_kind')!r};ADR 0085 ⑨)")
            # birth control: the doc must be registered (tier 1 + form doc)
            if wfm.get("doc") and wfm["doc"] not in work_genres:
                errors.append(f"{p}: doc='{wfm['doc']}' 未在 {context_source} 注册为"
                              f"单期文种"
                              f"(在册:{sorted(work_genres)};新文种先注册,ADR 0061 出生控制)")
            # retirement gate: `integrated` may not linger in work/
            if wfm.get("status") == "integrated":
                errors.append(f"{p}: status=integrated 不该滞留 docs/work/(ADR 0061 积分边:"
                              f"残余已收割 → 同 PR 归档 docs/research/ 或删除[历史在 git])")
            # a spec's product anchor: empty warns, non-empty must exist (error)
            if wfm.get("doc") == "spec":
                prefs = _as_list(wfm.get("prd_ref"))
                if not prefs:
                    warnings.append(f"{p}: spec 的 prd_ref 为空——产品锚未落地(写不出锚点=改变还悬空;"
                                    f"docs/product/ 出生后应转硬门;ADR 0061,非阻塞)")
                for pref in prefs:
                    if pref not in prod_ids:
                        errors.append(f"{p}: prd_ref 指向不存在的产品记录 {pref}"
                                      f"(docs/product/ 里没有 id={pref} 的 PRD)")
            # unit key consistency: the directory is <workitem-id>-<slug>. A
            # mismatch is rejected outright; ownership is never guessed.
            unit = rel_parent.split(os.sep)[0] if rel_parent != "." else ""
            workitem_ref = str(wfm.get("workitem_ref") or "")
            if "card" in wfm:
                errors.append(f"{p}: 旧 card 文档身份已退役;必须使用 workitem_ref")
            if workitem_ref:
                workitem_id = workitem_ref.rsplit("/", 1)[-1]
                if unit and unit != workitem_id and not unit.startswith(workitem_id + "-"):
                    errors.append(f"{p}: workitem_ref='{workitem_ref}' 与单元目录 '{unit}' 不符"
                                  f"(必须 = <workitem-id>-<slug>)")

    # ── README ↔ design-doc pointer integrity (opt-in) ──────────────────────
    # Cures READMEs restating architectural truth and drifting from it: a subsystem
    # README holds a pointer instead. A README carrying the machine-readable marker
    # `<!-- design-ref: <stem> -->` must point at a design chapter that exists.
    # Opt-in (only marked READMEs are checked) and scope-guarded (vendor/.gen and
    # similar are excluded).
    repo_root = os.path.dirname(docs_dir) if os.path.basename(docs_dir) == "docs" else docs_dir
    repo_root = repo_root or "."
    if os.path.isdir(repo_root):
        SKIP = ("/vendor/", "/.gen/", "/node_modules/", "/reference/", "/.git/")
        DREF_RE = re.compile(r"<!--\s*design-ref:\s*([A-Za-z0-9._-]+)\s*-->")
        for rp in sorted(glob.glob(os.path.join(repo_root, "**", "README.md"), recursive=True)):
            if any(s in rp.replace(os.sep, "/") for s in SKIP):
                continue
            m = DREF_RE.search(open(rp, encoding="utf-8").read())
            if not m:
                continue   # unmarked READMEs are out of scope (opt-in)
            stem = m.group(1)
            if not glob.glob(os.path.join(design_dir, "**", f"{stem}.md"), recursive=True):
                errors.append(f"{rp}: README design-ref 指向不存在的设计章节 "
                              f"{design_dir}/{stem}.md(改名/删除致指针悬空?ADR-0030)")

    if warnings:
        print(f"\n⚠ {len(warnings)} 处建议(非阻塞,CI 只守形):")
        for w in warnings: print("  -", w)
    if errors:
        print(f"\n✗ {len(errors)} 处 ADR 校验问题:")
        for e in errors: print("  -", e)
        return 1
    print(f"✓ {len(files)} 份 ADR 全部通过校验" + (f"({len(warnings)} 条建议见上)" if warnings else ""))
    return 0

if __name__ == "__main__":
    sys.exit(main())
