#!/usr/bin/env python3
"""Validate ADR frontmatter against the one-creator ADR schema.

Usage:  validate-adr.py [ADR_DIR]   (default: docs/adr)
CI/pre-commit friendly: exits non-zero on any violation, prints每条错误.
Deps: PyYAML(必需). jsonschema(可选,有则做完整 schema 校验;无则退回内置必填/枚举检查)。
The canonical schema is adr/schema/adr.schema.json (resolved relative to this script,
or via $ADR_SCHEMA). Drop a copy beside the project's ADRs when installed.
"""
import os, re, sys, glob, datetime

def _stringify_dates(o):
    """PyYAML eagerly parses `date: 2026-06-11` into datetime.date; frontmatter dates are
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
# 内置回退必填 = 与 adr.schema.json 的 required 严格一致(ADR-0023 轻量化:只剩这四个;
# 别在这里偷偷加 deciders —— 否则无 jsonschema 的环境会拒掉 schema 允许的轻量 ADR=声明↔现实漂移)。
REQUIRED = ["id", "title", "status", "date"]

def _find(*names_env):
    """Resolve a schema file by trying $ENV then a list of candidate paths."""
    for p in names_env:
        if p and os.path.isfile(p):
            return p
    return None

def _candidates(env_value, filename):
    """Schema/registry lookup order (ADR 0080 C2:源布局搬进 context/,安装布局一字不改)。

    1. 环境变量显式指定
    2. `../core/<file>`   —— **源布局**:脚本在 context/context-ops/,声明在 context/core/
    3. `../schema/<file>` —— 旧源布局(idp-standards/records/scripts+schema),留着不删=迁移期兼容
    4. `../<file>`        —— **安装布局** <ADR>/scripts/ + <ADR>/<file>(项目侧不改名,别动这条)
    5. 同目录 / 裸文件名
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

def find_registry():
    """Context 注册表(ADR 0086 合并表)。返回 (path, is_legacy)。

    旧名 `genres.yaml` 留作**迁移期 fallback** —— 已装出去的项目还没重跑 install,
    找到它时打 warning(不阻塞),否则下游会一直停在旧名而没人知道。
    """
    path = _find(*_candidates(os.environ.get("OC_CONTEXT_REGISTRY"), "context-registry.yaml"))
    if path:
        return path, False
    return _find(*_candidates(os.environ.get("OC_GENRES"), "genres.yaml")), True


def load_registry(path, is_legacy, yaml):
    """注册表 → {work_docs, harvest}。两种布局都要通(源 ../core/ 与安装 ../)。

    ★ `plane == "work"` ≡ `tier == 1 and form == "doc"` —— 两面一协议可从 tier+form
      无损复原(ADR 0086),所以 `plane` 字段可以死。
    """
    doc = yaml.safe_load(open(path, encoding="utf-8")) or {}
    if is_legacy:      # 旧表:只有 plane,推不出 harvest 闭集 → 退回与 0085 ⑨ 一致的硬编码
        return ({g["genre"] for g in doc.get("genres", [])
                 if isinstance(g, dict) and g.get("plane") == "work"},
                {"adr", "design", "learn", "todo", "research", "none"})
    entries = [e for e in doc.get("entries", []) if isinstance(e, dict)]
    work_docs = {e["id"] for e in entries
                 if e.get("tier") == 1 and e.get("form") == "doc" and e.get("id")}
    harvest = ({e["harvest"] for e in entries if e.get("harvest")} |
               {s["token"] for s in doc.get("harvest_specials", [])
                if isinstance(s, dict) and s.get("token")})
    return work_docs, harvest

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
        return b.startswith("readme") or "template" in b   # 索引/模板不是 ADR
    files = sorted(f for f in glob.glob(os.path.join(adr_dir, "*.md")) if not _skip(f))
    # present-only 工件(product/design/research)即使没有 ADR 也要校验 → 只在四类全空时才早退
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
        # 完整 schema 校验(有 jsonschema 时)
        if validator:
            for e in sorted(validator.iter_errors(fm), key=str):
                errors.append(f"{f}: schema: {e.message}")
        else:  # 内置回退
            for k in REQUIRED:
                if k not in fm or fm[k] in (None, "", []):
                    errors.append(f"{f}: 缺必填字段 '{k}'")
            if fm.get("status") not in STATUSES:
                errors.append(f"{f}: status '{fm.get('status')}' 非法(应 {sorted(STATUSES)})")
            # 与 schema 的 anyOf 一致:superseded 配 superseded_by 或 superseded_note(ADR-0023 退役廉价化)
            if fm.get("status") == "superseded" and not (fm.get("superseded_by") or fm.get("superseded_note")):
                errors.append(f"{f}: superseded 必须配 superseded_by 或 superseded_note")
        # id 与文件名前缀一致
        base = os.path.basename(f)
        m = re.match(r"^(\d{4})[-_.]", base)
        fid = str(fm.get("id", "")).zfill(4) if str(fm.get("id", "")).isdigit() else fm.get("id", "")
        if m and fid and m.group(1) != fid:
            errors.append(f"{f}: 文件名编号 {m.group(1)} 与 frontmatter id '{fm.get('id')}' 不符")
        if fid:
            ids.setdefault(fid, []).append(base)
    # 编号唯一
    for fid, fs in ids.items():
        if len(fs) > 1:
            errors.append(f"重复编号 {fid}: {fs}")
    # ── supersede:轻量(ADR-0023)。只查"指向存在 + 状态自洽",**不再要求双向回指**
    # (半链总误报已去掉=你说的'总出错'的根)。退役改廉价:status: superseded +
    # superseded_by(指向 ADR)或 superseded_note(一行去向,见 schema anyOf)。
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
        # 设了 superseded_by 却没翻状态 = 会被当 live(便宜且防带偏,留)
        if sb and fm.get("status") not in ("superseded", "deprecated"):
            errors.append(f"{f}: superseded_by={sb_raw} 但 status='{fm.get('status')}'(应改 status: superseded)")
        # 指向必须存在(便宜),但不再要求对方回指
        if sb and sb not in metas:
            errors.append(f"{f}: superseded_by 指向不存在的 ADR {sb_raw}")
        for x in [_z(y) for y in _as_list(fm.get("supersedes"))]:
            if x not in metas:
                errors.append(f"{f}: supersedes 指向不存在的 ADR {x}")

    # ── design_refs ↔ 设计文档 provenance(ADR-0022;CI 只守形,不守义 —— idp-standards-layer §4.2/D4)──
    # 设计文档 = 当前状态唯一真相源(docs/design/);ADR.design_refs ⟷ 章节 frontmatter.adrs。
    # 形检(error,保留):指针存在性(design_refs 指向的章节在;章节 adrs 引的是真 ADR)。
    # 语义耦合(降为 warning):"章节是否已回指本 ADR" = 判断,不做阻塞硬门(语义门必假阳性、劝退写文档)。
    design_dir = os.environ.get("OC_DESIGN_DIR") or os.path.join(
        os.path.dirname(os.path.normpath(adr_dir)) or ".", "design")
    def _design_adrs(stem):
        """读 docs/design/<stem>.md frontmatter 的 adrs(规范化 4 位);文件不存在→None。"""
        p = os.path.join(design_dir, f"{stem}.md")
        if not os.path.isfile(p):
            return None
        dfm, derr = parse_frontmatter(open(p, encoding="utf-8").read(), yaml)
        if derr or not isinstance(dfm, dict):
            return []
        return [_z(x) for x in _as_list(dfm.get("adrs"))]
    # 正向:design_refs 章节必存在(形,error);章节是否回指本 ADR(义,warning)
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
    # 反向:每个设计章节 frontmatter 合 design-doc schema + adrs 里的 id 必须是真 ADR(防 provenance 笔误)
    # 设计文档 = integral(当前状态真相源),与 ADR(diff)成对、同一标准管(ADR-0026)。
    canon_holders = {}   # domain -> [(file, status)]  收集 canon 声明,循环后查唯一性(ADR 0057)
    canon_refs = []      # [(file, domain)]  canon_ref 声明,循环后查存在性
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
                pass  # 退回下方内置 doc/title 必填检查
        for p in sorted(glob.glob(os.path.join(design_dir, "*.md"))):
            if "template" in os.path.basename(p).lower():   # 章节模板不是真章节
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
            else:  # 内置回退(无 jsonschema)
                if dfm.get("doc") not in ("design", "design-index"):
                    errors.append(f"{p}: 缺/非法 doc(应 design | design-index)")
                if not str(dfm.get("title", "")).strip():
                    errors.append(f"{p}: 缺必填字段 'title'")
            for a in _as_list(dfm.get("adrs")):
                if _z(a) not in metas:
                    errors.append(f"{p}: adrs 引用了不存在的 ADR {a}(provenance 笔误?)")
            # ── 生命周期(ADR 0057 §10.2)──────────────────────────────────────
            st = dfm.get("status")
            # 目录×status 矩阵:design/ 只许 draft|current;done/superseded 应退役(删或搬 research/)
            if st in ("done", "superseded"):
                errors.append(f"{p}: status='{st}' 不该滞留 docs/design/(ADR 0057:计划完成/被取代即退役"
                              f"——同 PR 删除[历史在 git]或搬 docs/research/ 打归档 banner)")
            # ── canon 收集(ADR 0057 §10.3)────────────────────────────────────
            c, cref = dfm.get("canon"), dfm.get("canon_ref")
            if c and cref:
                errors.append(f"{p}: 不能同时持 canon='{c}' 和 canon_ref='{cref}'(canonical 与附属互斥)")
            if c:
                canon_holders.setdefault(c, []).append((p, st))
            if cref:
                canon_refs.append((p, cref))
            # "单一真相源"字样承重转注册表:含此字样但无 canon 字段 → warn(引导迁移)
            if c is None and re.search(r"(单一|唯一)真相源", dtext):
                warnings.append(f"{p}: 正文含'单一/唯一真相源'字样但 frontmatter 无 canon 声明"
                                f"——真相源应经 canon 注册机检,而非 prose 自称(ADR 0057;非阻塞)")
            # ── 路径锚点存在性(2026-07-04 全量审计机制化;warn 起步)────────────
            # 治的病:目录重构后 design 正文的 file 锚点成批失效但没人发现(check_doc_drift 只查
            # "引用死人",不查"锚点搬家")。抽正文 repo 相对路径(带扩展名的文件),校验存在。
            # 跳过:占位符(<>{}*)、删除线(~~)、明示已退役/已删/原名的行(历史叙述不是锚点)。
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
    # canon 唯一性:每个域恰好一篇 status:current 持有者
    for domain, holders in canon_holders.items():
        current = [f for f, s in holders if s == "current"]
        if len(current) > 1:
            errors.append(f"canon 域 '{domain}' 有 {len(current)} 篇 status:current 争夺 canonical:{current}"
                          f"(ADR 0057:每域恰好一篇;其余降 canon_ref 附属)")
    # canon_ref 存在性:指向的域必须有 canonical 持有者
    for f, domain in canon_refs:
        if domain not in canon_holders:
            errors.append(f"{f}: canon_ref='{domain}' 指向的域无任何 canonical(该域没有一篇持 canon:{domain})")

    # ── 产品记录(PRD,docs/product/)= 产品真相的根(idp-standards-layer §3.1)──
    # present 时才校验(install 不预铺空目录,同 research);建 prod_ids 供 ADR.prd_ref 形检。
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
                pass  # 无 jsonschema:跳过 schema,仍建 id 表 + 形检
        for p in sorted(glob.glob(os.path.join(product_dir, "*.md"))):
            base = os.path.basename(p).lower()
            if "template" in base or base == "readme.md":   # 模板/索引不是真记录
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
            for a in _as_list(pfm.get("adrs")):   # PRD.adrs 反向 provenance:必是真 ADR
                if _z(a) not in metas:
                    errors.append(f"{p}: adrs 引用了不存在的 ADR {a}(provenance 笔误?)")

    # prd_ref 形检:ADR 声明的产品锚点必须存在(指针存在性,不校验语义;idp-standards-layer §4.2/§3.1)
    for fid, (f, fm) in metas.items():
        for pref in _as_list(fm.get("prd_ref")):
            if pref not in prod_ids:
                errors.append(f"{f}: prd_ref 指向不存在的产品记录 {pref}"
                              f"(docs/product/ 里没有 id={pref} 的 PRD;'为什么'的产品锚点必须落地)")

    # ── 调研档(de-anchored archive)= 第三个被校验的工件类型(ADR-0028,present 时才校验)──
    # 治和 ADR-0023 同款锚定病:调研快照冒充现状。teeth = ① 带 frontmatter 则合 research schema
    # ② 每篇正文首部必带去锚定 banner(⚠️ 历史调研档 / 📐 设计深挖)。调研档可不带 frontmatter(冻结历史)。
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
                pass  # 无 jsonschema:跳过 schema,仍跑 banner-lint
        BANNERS = ("历史调研档", "设计深挖")   # 两种去锚定 banner(ADR-0027)
        for p in sorted(glob.glob(os.path.join(research_dir, "**", "*.md"), recursive=True)):
            if "template" in os.path.basename(p).lower():
                continue
            text = open(p, encoding="utf-8").read()
            rfm, rerr = parse_frontmatter(text, yaml)
            is_index = isinstance(rfm, dict) and rfm.get("doc") == "research-index"
            if not rerr and isinstance(rfm, dict) and rfm:   # 有 frontmatter 才按 schema 校验
                if r_validator:
                    for e in sorted(r_validator.iter_errors(rfm), key=str):
                        errors.append(f"{p}: research schema: {e.message}")
                for a in _as_list(rfm.get("adrs")):
                    if _z(a) not in metas:
                        errors.append(f"{p}: adrs 引用了不存在的 ADR {a}(provenance 笔误?)")
            if not is_index and not any(b in text[:800] for b in BANNERS):   # 索引豁免;其余必带 banner
                errors.append(f"{p}: 调研档缺去锚定 banner(正文首部需 ⚠️ 历史调研档 或 📐 设计深挖,ADR-0027/0028)")
            # 活 TODO 收割补丁(ADR 0057 §10.5):归档里埋着的待办永不会被执行 → 该搬 docs/TODO.md
            if not is_index and re.search(r"\bTODO\b|待办|待落地", text):
                warnings.append(f"{p}: 调研归档含活 TODO 标记(TODO/待办/待落地)——应收割进 docs/TODO.md"
                                f"(归档无权威,埋在这里的待办不会被执行;ADR 0057,非阻塞)")

    # ── 顶层 docs/*.md 运维面(runbook / reference,ADR 0057 §10.1)──────────────
    # 顶层散着 runbook(会再执行的操作程序)+ reference(活参考)+ 历史遗留一次性产物。
    # P1:有 ops frontmatter 则合 schema;无 frontmatter → warn(P3.2 补齐后,P3.5 经
    # OC_DOC_LIFECYCLE_STRICT=1 转 error)。README/顶层索引豁免。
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
        for p in sorted(glob.glob(os.path.join(docs_dir, "*.md"))):   # 非递归=只顶层,不碰 design/adr/…
            base = os.path.basename(p).lower()
            if base in ("readme.md", "todo.md") or "template" in base:  # 索引/开放事项台账豁免
                continue
            ofm, oerr = parse_frontmatter(open(p, encoding="utf-8").read(), yaml)
            # 缺 frontmatter 或缺 doc 字段(含 ad-hoc frontmatter 但没规范化)→ 纳管缺口:
            # P1 warn / P3.5 strict error。P3.2 补齐后清零。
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

    # ── 工作面(docs/work/,ADR 0061 ②④)—— present 时才校验 ─────────────
    # 两面一协议:同一台生命周期机器的第二个刀头(知识面 6 文种与 0057 规则零改动,0061 硬边界)。
    # 规则:①frontmatter 合 work-doc schema ②doc 必须在 context-registry.yaml 注册且 tier1+form:doc(出生控制)
    # ③integrated 滞留即红(退役必经积分边:归档 research/ 或删,历史在 git)
    # ④done/integrated 必带 harvest 收割清单(schema 条件必填;无 jsonschema 时内置回退)
    # ⑤spec 的 prd_ref:空 → warn 引导(product/ 出生前不硬门,D4 只守形);非空 → 条目必须存在
    # ⑥workitem_ref ↔ 单元目录名前缀不一致 → warn；旧 card 只读兼容并告警。
    # docs/work/README.md = gen-work-index 生成物,豁免。
    work_dir = os.environ.get("OC_WORK_DIR") or os.path.join(docs_dir, "work")
    if os.path.isdir(work_dir):
        w_schema_path = find_work_schema()
        w_validator = None
        W_STATUSES = {"draft", "approved", "in-progress", "done", "integrated"}
        # ★ADR 0086:harvest 去向闭集**从注册表派生**,不再硬编码(此前 schema / 本脚本 /
        #   workitem_service 三处各持一份,漏改一处就静默漂移 —— 实际发生过)。
        W_REPORT_KINDS = {"qa", "review", "handoff", "acceptance"}
        if w_schema_path:
            import json as _json
            w_schema = _json.load(open(w_schema_path, encoding="utf-8"))
            try:
                import jsonschema  # type: ignore
                w_validator = jsonschema.Draft202012Validator(w_schema)
            except ImportError:
                pass
        # 注册表:work 面 doc 合法值 + harvest 闭集的单源(schema 不硬编码枚举防双源漂移)
        work_genres = None
        W_HARVEST = {"adr", "design", "learn", "todo", "research", "none"}
        g_path, g_legacy = find_registry()
        if g_path:
            try:
                work_genres, W_HARVEST = load_registry(g_path, g_legacy, yaml)
                if g_legacy:
                    warnings.append(
                        f"{g_path}: 用的是旧名 genres.yaml —— ADR 0086 已合并为 "
                        f"context-registry.yaml。重跑 install-context.sh 即可迁移;"
                        f"迁移期兼容,不阻塞")
            except Exception as e:
                errors.append(f"{g_path}: Context 注册表解析失败({e})")
        else:
            errors.append(f"{work_dir}: 存在工作面但找不到 Context 注册表"
                          f"(源布局 context/core/context-registry.yaml / 安装布局 "
                          f"<ADR>/context-registry.yaml / $OC_CONTEXT_REGISTRY)")
        W_HARVEST_RE = re.compile(r"^(%s): *\S" % "|".join(sorted(W_HARVEST)))
        for p in sorted(glob.glob(os.path.join(work_dir, "**", "*.md"), recursive=True)):
            base = os.path.basename(p).lower()
            rel_parent = os.path.relpath(os.path.dirname(p), work_dir)
            if base == "readme.md" and rel_parent == ".":   # 生成索引豁免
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
            else:  # 内置回退(与 work-doc.schema.json 的 required/枚举/条件必填严格一致)
                for k in ("doc", "title", "status", "owner"):
                    if not str(wfm.get(k) or "").strip():
                        errors.append(f"{p}: 缺必填字段 '{k}'")
                if not str(wfm.get("workitem_ref") or "").strip() and not str(wfm.get("card") or "").strip():
                    errors.append(f"{p}: 缺必填字段 'workitem_ref'")
                if wfm.get("status") not in W_STATUSES:
                    errors.append(f"{p}: status '{wfm.get('status')}' 非法(应 {sorted(W_STATUSES)})")
                if wfm.get("status") in ("done", "integrated") and not wfm.get("harvest"):
                    errors.append(f"{p}: status={wfm.get('status')} 必带 harvest(积分边收割清单:残余去向)")
                if wfm.get("doc") == "spec" and "prd_ref" not in wfm:
                    errors.append(f"{p}: spec 必带 prd_ref 字段(产品锚,ADR 0061)")
            # ★ADR 0086:harvest 去向闭集与 report_kind **无条件执法**,不在 else 分支里。
            #   此前这两段只在「jsonschema 缺席」时跑,而 CI 装了 jsonschema —— 真正执法的
            #   是 schema 的 pattern。一旦放宽 pattern(闭集改为从注册表查册)而这里还留在
            #   else 里,闭集执法会**静默消失且 CI 全绿**。故提出来,与 schema 双保险。
            for h in _as_list(wfm.get("harvest")):
                if not W_HARVEST_RE.match(str(h)):
                    errors.append(f"{p}: harvest 条目 {h!r} 去向非法"
                                  f"(应 '<去向>: <内容>',去向 ∈ {sorted(W_HARVEST)};ADR 0086 查册)")
            if wfm.get("doc") == "report" and wfm.get("report_kind") not in W_REPORT_KINDS:
                errors.append(f"{p}: report 必带合法 report_kind"
                              f"(应 {sorted(W_REPORT_KINDS)},得到 {wfm.get('report_kind')!r};ADR 0085 ⑨)")
            # 出生控制:doc 必须在册(tier 1 + form doc)
            if work_genres is not None and wfm.get("doc") and wfm["doc"] not in work_genres:
                legacy_tasks = (wfm.get("doc") == "tasks" and wfm.get("card")
                                and not wfm.get("workitem_ref"))
                if legacy_tasks:
                    warnings.append(f"{p}: legacy tasks.md 只读兼容一个发布周期;"
                                    f"不得据此重建 Hermes DAG 或继续回填")
                else:
                    errors.append(f"{p}: doc='{wfm['doc']}' 未在 context-registry.yaml 注册为"
                                  f"单期文种(tier 1 + form doc)"
                                  f"(在册:{sorted(work_genres)};新文种先注册,ADR 0061 出生控制)")
            # 退役死门:integrated 不许滞留 work/
            if wfm.get("status") == "integrated":
                errors.append(f"{p}: status=integrated 不该滞留 docs/work/(ADR 0061 积分边:"
                              f"残余已收割 → 同 PR 归档 docs/research/ 或删除[历史在 git])")
            # spec 产品锚:空 → warn 引导;非空 → 指针存在性(error)
            if wfm.get("doc") == "spec":
                prefs = _as_list(wfm.get("prd_ref"))
                if not prefs:
                    warnings.append(f"{p}: spec 的 prd_ref 为空——产品锚未落地(写不出锚点=改变还悬空;"
                                    f"docs/product/ 出生后应转硬门;ADR 0061,非阻塞)")
                for pref in prefs:
                    if pref not in prod_ids:
                        errors.append(f"{p}: prd_ref 指向不存在的产品记录 {pref}"
                                      f"(docs/product/ 里没有 id={pref} 的 PRD)")
            # 单元键一致性:目录名 = <workitem-id>-<slug>(warn)。card 仅兼容旧单元一个发布周期。
            unit = rel_parent.split(os.sep)[0] if rel_parent != "." else ""
            workitem_ref = str(wfm.get("workitem_ref") or "")
            card = str(wfm.get("card") or "")
            if not workitem_ref and card:
                warnings.append(f"{p}: card='{card}' 是旧工作单元键——只读兼容一个发布周期;"
                                f"新文档必须使用 workitem_ref")
            if workitem_ref:
                workitem_id = workitem_ref.rsplit("/", 1)[-1]
                if unit and unit != workitem_id and not unit.startswith(workitem_id + "-"):
                    warnings.append(f"{p}: workitem_ref='{workitem_ref}' 与单元目录 '{unit}' 不符"
                                    f"(约定:目录名 = <workitem-id>-<slug>;非阻塞)")
            elif unit and card and unit != card and not unit.startswith(card + "-"):
                warnings.append(f"{p}: legacy card='{card}' 与单元目录 '{unit}' 不符"
                                f"(旧约定:目录名 = <卡号>-<slug>;非阻塞)")

    # ── README ↔ 设计文档 指针完整性(ADR-0030,opt-in)──
    # 治"README 复述架构真相 → 双源漂移":子系统 README 不复述、改持指针。带机读标记
    # `<!-- design-ref: <stem> -->` 的 README,其指向的设计章节必须存在(指针不悬空)。
    # opt-in(只查带标记的 README,不强制每个 README 都有)+ scope-guard(排除 vendor/.gen 等)。
    repo_root = os.path.dirname(os.path.dirname(os.path.normpath(adr_dir))) or "."
    if os.path.isdir(repo_root):
        SKIP = ("/vendor/", "/.gen/", "/node_modules/", "/reference/", "/.git/")
        DREF_RE = re.compile(r"<!--\s*design-ref:\s*([A-Za-z0-9._-]+)\s*-->")
        for rp in sorted(glob.glob(os.path.join(repo_root, "**", "README.md"), recursive=True)):
            if any(s in rp.replace(os.sep, "/") for s in SKIP):
                continue
            m = DREF_RE.search(open(rp, encoding="utf-8").read())
            if not m:
                continue   # 无标记的 README 不在本检查范围(opt-in)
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
