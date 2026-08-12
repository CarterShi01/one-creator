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
    """Schema lookup order. The source layout moved into `context/`; the installed
    layout is unchanged.

    1. explicit environment variable
    2. `../core/<file>`   —— source layout: script in ops/, declaration in core/
    3. `../schema/<file>` —— older source layout, kept for compatibility
    4. `../<file>`        —— installed layout <ADR>/scripts/ + <ADR>/<file>;
                              projects do not rename, so do not touch this one
    5. same directory / bare filename
    """
    here = os.path.dirname(__file__)
    return (env_value,
            os.path.join(here, "..", "core", filename),
            os.path.join(here, "..", "schema", filename),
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

def load_context_declarations():
    """Work document kinds plus the harvest closed set.

    In the source repo this derives from `context.api`'s derived view. Installed
    into another project there is no one-creator source tree, so it falls back to
    the protocol's current stable closed set.
    """
    roots = []
    here = os.path.dirname(__file__)
    cursor = os.path.abspath(here)
    for _ in range(5):
        roots.append(cursor)
        cursor = os.path.dirname(cursor)
    for root in roots:
        if not os.path.isfile(os.path.join(root, "context", "api.py")):
            continue
        if root not in sys.path:
            sys.path.insert(0, root)
        try:
            from context import api as context_api  # type: ignore
            return set(context_api.doc_ids(tier=1)), set(context_api.harvest_destinations()), "Context derived view"
        except Exception:
            continue
    return {"spec", "plan", "report"}, {"adr", "design", "learn", "todo", "research", "none"}, "embedded context defaults"

def parse_frontmatter(text, yaml):
    m = FM_RE.match(text)
    if not m:
        return None, "缺少 YAML frontmatter(--- 块)"
    try:
        return _stringify_dates(yaml.safe_load(m.group(1)) or {}), None
    except Exception as e:
        return None, f"frontmatter YAML 解析失败: {e}"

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
    for fid, (f, fm) in metas.items():
        sb_raw = fm.get("superseded_by")
        sb = _z(sb_raw) if sb_raw not in (None, "", "null") else None
        # superseded_by set without flipping the status would read as live
        if sb and fm.get("status") not in ("superseded", "deprecated"):
            errors.append(f"{f}: superseded_by={sb_raw} 但 status='{fm.get('status')}'(应改 status: superseded)")
        # the target must exist; no back-reference required
        if sb and sb not in metas:
            errors.append(f"{f}: superseded_by 指向不存在的 ADR {sb_raw}")
        for x in [_z(y) for y in _as_list(fm.get("supersedes"))]:
            if x not in metas:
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
        p = os.path.join(design_dir, f"{stem}.md")
        if not os.path.isfile(p):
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
            elif fid not in dadrs:
                warnings.append(f"{f}: design_refs 含 '{stem}',但 {stem}.md 的 adrs 未回指 {fid} "
                                f"——建议 accept 同 PR 更新该章节并登记 provenance(非阻塞;CI 只守形)")
    # reverse: each design chapter's frontmatter matches the design-doc schema and
    # every id in its adrs is a real ADR, catching provenance typos. A design doc is
    # the integral (current state), an ADR the diff; one standard governs both.
    canon_holders = {}   # domain -> [(file, status)]  canon claims, checked for uniqueness after the loop
    canon_refs = []      # [(file, domain)]  canon_ref claims, checked for existence after the loop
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
        for p in sorted(glob.glob(os.path.join(design_dir, "*.md"))):
            if "template" in os.path.basename(p).lower():   # a chapter template is not a chapter
                continue
            dtext = open(p, encoding="utf-8").read()
            dfm, derr = parse_frontmatter(dtext, yaml)
            if derr:
                errors.append(f"{p}: 设计文档缺 frontmatter({derr})——design-doc 必须声明 doc/title")
                continue
            if not isinstance(dfm, dict):
                continue
            if d_validator:
                for e in sorted(d_validator.iter_errors(dfm), key=str):
                    errors.append(f"{p}: design schema: {e.message}")
            else:  # built-in fallback, no jsonschema
                if dfm.get("doc") not in ("design", "design-index"):
                    errors.append(f"{p}: 缺/非法 doc(应 design | design-index)")
                if not str(dfm.get("title", "")).strip():
                    errors.append(f"{p}: 缺必填字段 'title'")
            for a in _as_list(dfm.get("adrs")):
                if _z(a) not in metas:
                    errors.append(f"{p}: adrs 引用了不存在的 ADR {a}(provenance 笔误?)")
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
            _ANCHOR_RE = re.compile(
                r"(?:^|[\s(（`|,、:=])"
                r"((?:team|brain-mcp|docs|infra|external|workflows|context|goal|project|task"
                r"|idp-standards|e2e|founder-ambient)"
                r"/[A-Za-z0-9_./-]+\.[a-z]{2,5})")
            _SKIP_LINE = re.compile(r"已退役|已删|曾名|不存在|原 `|原名|→|~~|取代|NNNN")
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
                warnings.append(f"{p}: {len(set(_dead))} 个路径锚点指向不存在的文件(锚点搬家/失效?):"
                                f"{' · '.join(uniq)}{' …' if len(set(_dead)) > 6 else ''}"
                                f"(现场核对后刷新;非阻塞,warn 起步)")
    # canon uniqueness: exactly one status:current holder per domain
    for domain, holders in canon_holders.items():
        current = [f for f, s in holders if s == "current"]
        if len(current) > 1:
            errors.append(f"canon 域 '{domain}' 有 {len(current)} 篇 status:current 争夺 canonical:{current}"
                          f"(ADR 0057:每域恰好一篇;其余降 canon_ref 附属)")
    # canon_ref existence: the referenced domain must have a canonical holder
    for f, domain in canon_refs:
        if domain not in canon_holders:
            errors.append(f"{f}: canon_ref='{domain}' 指向的域无任何 canonical(该域没有一篇持 canon:{domain})")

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
                if _z(a) not in metas:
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
                    if _z(a) not in metas:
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
    #  2. the doc must be registered in the Context derived view at tier 1 with
    #     form: doc — birth control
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
        # the harvest closed set derives from the Context derived view, not a registry file
        W_REPORT_KINDS = {"qa", "review", "handoff", "acceptance"}
        if w_schema_path:
            import json as _json
            w_schema = _json.load(open(w_schema_path, encoding="utf-8"))
            try:
                import jsonschema  # type: ignore
                w_validator = jsonschema.Draft202012Validator(w_schema)
            except ImportError:
                pass
        work_genres, W_HARVEST, context_source = load_context_declarations()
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
                                  f"(应 '<去向>: <内容>',去向 ∈ {sorted(W_HARVEST)};Context derived view 查册)")
            if wfm.get("doc") == "report" and wfm.get("report_kind") not in W_REPORT_KINDS:
                errors.append(f"{p}: report 必带合法 report_kind"
                              f"(应 {sorted(W_REPORT_KINDS)},得到 {wfm.get('report_kind')!r};ADR 0085 ⑨)")
            # birth control: the doc must be registered (tier 1 + form doc)
            if wfm.get("doc") and wfm["doc"] not in work_genres:
                errors.append(f"{p}: doc='{wfm['doc']}' 未在 {context_source} 注册为"
                              f"单期文种(tier 1 + form doc)"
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
            if not os.path.isfile(os.path.join(design_dir, f"{stem}.md")):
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
