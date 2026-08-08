#!/usr/bin/env python3
"""Context 注册表形检 —— `context/core/context-registry.yaml` 的 CI 门(ADR 0086)。

取代 `validate_carriers.py`:`genres.yaml`(条目)与 `carriers.yaml`(混装了条目与访问
声明)已合并成一张按**持久度(tier)**组织的表。

规则住 `context/api.py::validation_errors()`(声明侧读门自持不变量,同 goal/infra);
本脚本只是 CLI 外壳 + 红绿例自测。

★ADR 0100:组织轴从**持久度 tier** 换成**主体 subject**,`tier` 降为 `(subject, medium)`
的派生值。迁移期靠两道只读闸把「零行为变更」变成机器可证的:

  --tier-parity          派生 tier 必须与存量 13 条**逐条相等**(承重前置,不过后面一步都不许开工)
  --scheme-registration  每个 ref scheme 必须**同时**登记在三处,缺一即红(此前这个动作没有任何闸)

用法:
  python3 context/context-ops/validate_registry.py            # 校验真实注册表
  python3 context/context-ops/validate_registry.py --selftest  # 每条规则的红绿例
  python3 context/context-ops/validate_registry.py --tier-parity --scheme-registration --selftest
"""

import os
import re
import shutil
import sys
import tempfile

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
CONTEXT_DIR = os.path.dirname(HERE)
REPO_ROOT = os.path.dirname(CONTEXT_DIR)
sys.path.insert(0, REPO_ROOT)
sys.path.insert(0, HERE)

import derive_tier  # noqa: E402
from context import api  # noqa: E402


def _real():
    errors = api.validation_errors()
    if errors:
        print("✗ Context 注册表校验失败:")
        for error in errors:
            print("   -", error)
        return 1
    entries = api.entries()
    planned = api.planned_entries()
    tiers = {}
    for entry in entries:
        tiers.setdefault(entry.get("tier"), []).append(entry.get("id"))
    print("✓ Context 注册表通过校验")
    print("  · %d 条 entry / %d 条 template(%d 条已声明未实现)"
          % (len(entries), len(api.templates()), len(planned)))
    for tier in sorted(t for t in tiers if t is not None):
        label = {1: "单期(WorkItem 存续期)", 2: "长期(系统存续)", 3: "长期(跨任务累积)"}
        print("  · tier %s %s:%s" % (tier, label.get(tier, ""), " ".join(sorted(tiers[tier]))))
    print("  · scheme 白名单:%s" % " ".join(sorted(api.read_schemes())))
    print("  · harvest 去向闭集(派生):%s" % " ".join(api.harvest_destinations()))
    print("  · 其中留长期:%s" % " ".join(api.long_term_destinations()))
    return 0


# ── 红绿门 ①:派生 tier 逐条等于存量 tier ─────────────────────────────────────
# ★ADR 0100 ⑩ 的承重前置。它成立 = 新旧模型同时为真 = 后续每一步都是零行为变更的重排。
#   同 ADR 0097「authority 一个字没变、存储从 YAML 换 SQLite」的老套路。

def _tier_parity():
    """派生出的 `tier` 必须与存量 `context-registry.yaml` 13 条**逐条相等**。

    ★ 门红了改的是 `derive_tier.LEGACY_SUBJECT_MEDIUM` 里的 `(subject, medium)` 判断 ——
      **不许改存量 tier,也不许放宽本门**。存量 13 条的 tier 是基准,它是对的(brief §3.3)。
    """
    rows = derive_tier.parity_rows(api.entries())
    for row in rows:
        print("  %s %-10s %-12s %-14s 存量 %s / 派生 %s"
              % ("✓" if row["ok"] else "✗", row["id"], row["subject"], row["medium"],
                 row["declared"], row["derived"]))
    bad = [row for row in rows if not row["ok"]]
    if bad:
        print("✗ tier parity %d/%d —— %s 不等"
              % (len(rows) - len(bad), len(rows), " ".join(r["id"] for r in bad)))
        print("   处置:改 derive_tier.LEGACY_SUBJECT_MEDIUM 的 (subject, medium);"
              "不许改存量 tier,也不许放宽本门")
        return 1
    print("✓ tier parity %d/%d" % (len(rows), len(rows)))
    return 0


# ── 红绿门 ②:carriers[] 的结构闸 ─────────────────────────────────────────────
# 规则住 `context/api.py::carrier_rule_errors()`(同 validation_errors 的分工);
# 这里只打印。声明住**各 domain 的 domain.yaml**,不住 context/ —— ADR 0100 ⑨。

def _carriers():
    errors = api.carrier_errors()
    items = []
    try:
        items = api.carriers()
    except Exception as exc:      # noqa: BLE001
        print("✗ carriers 读不出来:%s" % exc)
        return 1
    if errors:
        print("✗ carriers 结构闸失败(%d 条):" % len(errors))
        for error in errors:
            print("   -", error)
        return 1
    per_domain = {}
    for item in items:
        per_domain.setdefault(item.get("domain"), []).append(item)
    print("✓ carriers 结构闸通过 —— %d 条,分布在 %d 个 domain"
          % (len(items), len(per_domain)))
    for domain in sorted(per_domain):
        ids = sorted(i.get("id") for i in per_domain[domain])
        print("  · %-10s %d 条:%s" % (domain, len(ids), " ".join(ids)))
    print("  · 根(每个 (subject, medium) 恰好一个):")
    for item in sorted(items, key=lambda i: (i.get("subject") or "", i.get("medium") or "")):
        if item.get("root"):
            print("      (%s, %s) → %s  [tier %s]"
                  % (item["subject"], item["medium"], item["id"], item["tier"]))
    return 0


# ── 红绿门 ③:carriers[] 逐字段覆盖存量注册表 ────────────────────────────────
# ★ M5 的做法(context-layers.md §5.3 裁决):**不**把 registry 变成永久生成物。
#   过渡期四步是 加声明 → 加对账门 → 切消费者 → 删旧;把它做成「永远生成」等于把第 4 步
#   做反了。终态是**删掉它**。本门证明 `carriers[]` 已经逐字段覆盖存量 13 条,
#   于是「切消费者」这一步是安全的;在那之前注册表原样不动。
#
# `kind` / `form` **不比字段比推论**(§5.3):它们不在 carrier 的闭集里,由别的字段算出来。
# 算出来还能逐条等于存量值,正是「降为推论」这条裁决成立的证明。

_PARITY_FIELDS = ("tier", "kind", "form", "dir", "template", "schema", "harvest", "status")


def _registry_parity_rows(carriers=None, entries=None):
    by_id = {c["id"]: c for c in (api.carriers() if carriers is None else carriers)}
    rows = []
    for entry in (api.entries() if entries is None else entries):
        entry_id = entry.get("id")
        carrier_ids = derive_tier.LEGACY_ENTRY_CARRIERS.get(entry_id)
        if not carrier_ids:
            rows.append({"id": entry_id, "diffs": ["存量 entry 在 LEGACY_ENTRY_CARRIERS 里没有对应 carrier"]})
            continue
        carrier = by_id.get(carrier_ids[0])
        if carrier is None:
            rows.append({"id": entry_id, "diffs": ["对应 carrier '%s' 不存在" % carrier_ids[0]]})
            continue
        derived = {
            "tier": carrier.get("tier"),
            "kind": derive_tier.derive_kind(carrier),
            "form": derive_tier.derive_form(carrier),
            "dir": carrier.get("dir"),
            "template": carrier.get("template"),
            "schema": carrier.get("schema"),
            "harvest": carrier.get("harvest"),
            "status": carrier.get("status"),
        }
        diffs = []
        for field in _PARITY_FIELDS:
            want, got = entry.get(field), derived.get(field)
            if (want or None) != (got or None):
                diffs.append("%s:存量 %r ≠ 派生 %r" % (field, want, got))
        # note 只比**有无**不比正文:它是人读说明,逐字比会把改一个错别字变成红门
        if bool(str(entry.get("note") or "").strip()) != bool(str(carrier.get("note") or "").strip()):
            diffs.append("note:存量%s有 ≠ carrier%s有"
                         % ("" if entry.get("note") else "没", "" if carrier.get("note") else "没"))
        rows.append({"id": entry_id, "carrier": carrier_ids[0], "diffs": diffs,
                     "extra": carrier_ids[1:]})
    return rows


def _registry_parity():
    rows = _registry_parity_rows()
    bad = [r for r in rows if r["diffs"]]
    for row in rows:
        mark = "✓" if not row["diffs"] else "✗"
        extra = ("  (+ %s)" % " ".join(row["extra"])) if row.get("extra") else ""
        print("  %s %-10s ← %s%s" % (mark, row["id"], row.get("carrier", "?"), extra))
        for diff in row["diffs"]:
            print("        %s" % diff)
    if bad:
        print("✗ registry parity %d/%d —— %s 有差异"
              % (len(rows) - len(bad), len(rows), " ".join(r["id"] for r in bad)))
        print("   处置:改 carriers[] 的声明,**不许改存量注册表** —— 它是基准")
        return 1
    print("✓ registry parity %d/%d —— carriers[] 已逐字段覆盖存量注册表,可以切消费者"
          % (len(rows), len(rows)))
    return 0


# ── 红绿门 ④:ref scheme 必须三处齐备 ─────────────────────────────────────────
# 加 scheme 这个动作今天**没有任何闸**,而少登记一处的后果是 `context_read` 一律
# not_found、且**静默**(与「对象不存在」同貌)。`work://` 是第一例,`runlog` 是
# 同一道闸抓出来的第二例 —— 说明这不是个人疏忽,是这个动作缺一道门。
#
# 判据方向别写反:
#   · 注册表是**源**,其余两处是**消费点**。缺任一消费点即红;
#     多出一个 reader handler 也红(那是「实现了但没声明」,同样会漂)。
#   · 对 egress 白名单是**单向包含**,不是相等 —— 它还含 agent/goal/kanban/principal/…
#     那些不是可读正文承载的 ref 族,它们本来就不该有 reader handler。

_READER_REL = "brain-mcp/app/context_reader.py"          # handler 表(约 :366)
_EGRESS_REL = "brain-mcp/kernel/boundary/egress.py"      # WORKITEM_REF_SCHEMES(约 :495)


def _extract(rel, pattern, what):
    """从源文件里抠出一段并返回其中的裸 scheme 名。读不到 / 抠不出都必须红。

    读不到就跳过 = 闸静默缺席,正是本门要防的那件事;所以这里不降级。
    """
    path = os.path.join(REPO_ROOT, rel)
    try:
        with open(path, encoding="utf-8") as stream:
            source = stream.read()
    except OSError as exc:
        return None, "%s 读不到(%s)—— 闸不许静默缺席" % (rel, exc)
    block = re.search(pattern, source, re.S)
    if not block:
        return None, "%s 里找不到 %s —— 形状变了就等于闸失效,请同步本脚本的抓取式" % (rel, what)
    body = re.sub(r"#[^\n]*", "", block.group(1))        # 注释里也有 scheme 字样,先剥掉
    return set(re.findall(r'"([a-z][a-z0-9+.-]*)"', body)), None


def _scheme_errors(declared, handled, whitelisted):
    """三处登记的比对规则(纯函数,便于红绿例定点破坏)。"""
    errors = []
    gap = sorted(declared - handled)
    if gap:
        errors.append("scheme %s 已在注册表 templates 声明,却没有 context_reader handler —— "
                      "`context_read` 会一律 not_found,且静默" % gap)
    reverse = sorted(handled - declared)
    if reverse:
        errors.append("scheme %s 有 reader handler 却没在注册表 templates 声明 —— "
                      "实现了但没声明,反向漂移" % reverse)
    off = sorted(declared - whitelisted)
    if off:
        errors.append("scheme %s 不在 egress.WORKITEM_REF_SCHEMES 里 —— "
                      "WorkItem 的 context_ref 会恒为 null,且不报错" % off)
    return errors


def _scheme_registration():
    declared = set(api.read_schemes())
    handled, err1 = _extract(_READER_REL, r"handlers\s*=\s*\{(.*?)\n\s*\}", "handler 表")
    whitelisted, err2 = _extract(
        _EGRESS_REL, r"WORKITEM_REF_SCHEMES\s*=\s*frozenset\(\((.*?)\)\)", "WORKITEM_REF_SCHEMES")
    errors = [e for e in (err1, err2) if e]
    if not errors:
        errors = _scheme_errors(declared, handled, whitelisted)
    if errors:
        print("✗ ref scheme 三处登记不齐:")
        for error in errors:
            print("   -", error)
        return 1
    print("✓ ref scheme 三处登记齐备(%d 个):%s" % (len(declared), " ".join(sorted(declared))))
    print("  · %s 的 templates(源)" % os.path.relpath(
        os.path.join(api.CORE, api._REGISTRY_YAML), REPO_ROOT).replace(os.sep, "/"))
    print("  · %s 的 handler 表" % _READER_REL)
    print("  · %s 的 WORKITEM_REF_SCHEMES(单向包含,不是相等)" % _EGRESS_REL)
    return 0


# ── 红绿例 ────────────────────────────────────────────────────────────────────
# 每条不变量一红一绿。红例必须**只因该条**变红 —— 所以基线取真注册表再定点破坏。

def _baseline():
    with open(os.path.join(api.CORE, api._REGISTRY_YAML), encoding="utf-8") as stream:
        return yaml.safe_load(stream)


def _run(document, label, expect_error_substring):
    """把 document 写进临时 core 目录跑一遍;expect=None 表示应当全绿。"""
    tmp = tempfile.mkdtemp(prefix="oc-registry-")
    try:
        shutil.copy(os.path.join(api.CORE, api._REGISTRY_SCHEMA),
                    os.path.join(tmp, api._REGISTRY_SCHEMA))
        for name in os.listdir(api.CORE):
            if name.endswith(".schema.json"):
                shutil.copy(os.path.join(api.CORE, name), os.path.join(tmp, name))
        with open(os.path.join(tmp, api._REGISTRY_YAML), "w", encoding="utf-8") as stream:
            yaml.safe_dump(document, stream, allow_unicode=True, sort_keys=False)
        errors = api.validation_errors(core_dir=tmp)
        if expect_error_substring is None:
            assert not errors, "%s:应绿却红了 —— %s" % (label, errors)
            print("✓ 绿:%s" % label)
        else:
            hit = [e for e in errors if expect_error_substring in e]
            assert hit, "%s:应红却没报 %r —— 实际 %s" % (label, expect_error_substring, errors)
            print("✓ 红:%s" % label)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _selftest():
    base = _baseline()

    _run(base, "真注册表(基线)", None)

    doc = _baseline()
    doc["entries"].append(dict(doc["entries"][0]))
    _run(doc, "entry id 重复 → 红", "重复注册")

    doc = _baseline()
    doc["templates"].append(dict(doc["templates"][0]))
    _run(doc, "template name/uriTemplate 重复 → 红", "重复")

    doc = _baseline()
    doc["entries"][0]["reads_via"] = ["no-such-template"]
    _run(doc, "reads_via 死指针 → 红", "死指针")

    doc = _baseline()
    for entry in doc["entries"]:
        if entry.get("status") == "planned":
            entry.pop("note", None)
    _run(doc, "planned 缺 note → 红", "planned")

    doc = _baseline()
    for entry in doc["entries"]:
        if entry.get("form") == "doc":
            entry["schema"] = "no-such.schema.json"
            break
    _run(doc, "form:doc 的 schema 文件不存在 → 红", "不存在的文件")

    doc = _baseline()
    for entry in doc["entries"]:
        if entry.get("form") == "store":
            entry["dir"] = ["docs/x"]
            break
    _run(doc, "form:store 却带 dir → 红(判别式,不是留空)", "registry schema")

    doc = _baseline()
    for entry in doc["entries"]:
        if entry.get("tier") == 2 and entry.get("template"):
            entry["template"] = "templates/single/design-chapter.md"
            break
    _run(doc, "template 前缀与 tier 不符 → 红(目录不得与三档模型漂移)", "不得与三档模型漂移")

    doc = _baseline()
    for entry in doc["entries"]:
        if entry.get("tier") == 1:
            entry["harvest"] = "spec"
            break
    _run(doc, "tier 1 声明 harvest → 红(单期产物不能是关单去向)", "不能是关单去向")

    doc = _baseline()
    seen = [e for e in doc["entries"] if e.get("harvest")]
    seen[1]["harvest"] = seen[0]["harvest"]
    _run(doc, "harvest token 重复 → 红", "同时声明")

    doc = _baseline()
    doc["entries"][0]["tier"] = 0
    _run(doc, "tier 0 → 红(卡内归 Hermes,刻意不入表;加它必须先改 schema)", "registry schema")

    doc = _baseline()
    doc["templates"][0]["annotations"]["audience"] = ["robot"]
    _run(doc, "audience 越出 MCP 闭集 → 红", "registry schema")

    # 派生断言:harvest 闭集必须与三处历史硬编码一致 —— 合并不得悄悄改语义
    assert set(api.harvest_destinations()) == {"adr", "design", "learn", "todo", "research", "none"}
    assert api.long_term_destinations() == ("adr", "design", "learn", "research")
    print("✓ 派生:harvest 闭集与历史硬编码逐条一致")

    # 两面一协议可从 tier+form 无损复原 —— ADR 0061 规则零改动的机器证明
    assert api.doc_ids(tier=1) == {"spec", "plan", "report"}, api.doc_ids(tier=1)
    assert api.doc_ids(tier=2) == {"adr", "design", "product", "research", "runbook", "reference"}
    print("✓ 派生:doc_ids(tier=1|2) 精确复原旧的 plane:work|knowledge")

    # ── 派生 tier 的红绿例(ADR 0100 ⑩)────────────────────────────────────
    # 没有红例的门是假门:下面三条分别证明「写错 subject」「写出表外组合」
    # 「桥表漏登记」都真的会红,而不是自己数自己。
    entries = api.entries()

    rows = derive_tier.parity_rows(entries)
    assert len(rows) == 13 and all(r["ok"] for r in rows), rows
    print("✓ 绿:派生 tier 与存量 13 条逐条相等")

    # 红 ①:故意把 adr 的 subject 写成 principal —— 组合在表里,但派生 3 ≠ 存量 2
    broken = dict(derive_tier.LEGACY_SUBJECT_MEDIUM)
    broken["adr"] = ("principal", "memory-center")
    mismatched = [r["id"] for r in derive_tier.parity_rows(entries, assignment=broken)
                  if not r["ok"]]
    assert mismatched == ["adr"], mismatched
    print("✓ 红:subject 写错(adr project→principal)→ 派生 3 ≠ 存量 2")

    # 红 ②:写成表外组合 —— 必须抛,**不许 fallback 到某个默认档**
    broken = dict(derive_tier.LEGACY_SUBJECT_MEDIUM)
    broken["adr"] = ("hand-session", "git-repo")
    try:
        derive_tier.parity_rows(entries, assignment=broken)
    except derive_tier.UnmappedCarrierError:
        print("✓ 红:表外组合 (hand-session, git-repo) → 抛错,不静默默认")
    else:
        raise AssertionError("表外组合竟然没抛 —— 静默默认是本仓反复吃过亏的形状")

    # 红 ③:桥表漏一条 —— 否则「13/13」会退化成「12/12 也全绿」
    broken = {k: v for k, v in derive_tier.LEGACY_SUBJECT_MEDIUM.items() if k != "memory"}
    try:
        derive_tier.parity_rows(entries, assignment=broken)
    except derive_tier.ParityCoverageError:
        print("✓ 红:桥表漏登记 memory → 覆盖门红(逐条相等要求两侧一一对应)")
    else:
        raise AssertionError("漏登记竟然没红 —— 那 13/13 就是自己数自己")

    # ── carriers[] 结构闸的红绿例 ──────────────────────────────────────────
    # 基线取真声明再定点破坏 —— 红例必须**只因该条**变红。
    live = api.carriers()
    live_owners = {"workitem": "workitem", "context": "context",
                   "memory": "memory", "execution": "execution"}
    live_names = {t.get("name") for t in api.templates()}

    def _carrier_run(mutate, label, expect):
        items = [dict(i) for i in live]
        mutate(items)
        found = api.carrier_rule_errors(items, live_owners, live_names)
        if expect is None:
            assert not found, "%s:应绿却红了 —— %s" % (label, found)
            print("✓ 绿:%s" % label)
        else:
            hit = [e for e in found if expect in e]
            assert hit, "%s:应红却没报 %r —— 实际 %s" % (label, expect, found)
            print("✓ 红:%s" % label)

    def _pick(items, entry_id):
        return next(i for i in items if i.get("id") == entry_id)

    _carrier_run(lambda items: None, "真声明(基线,%d 条)" % len(live), None)

    _carrier_run(lambda items: items.append(dict(_pick(items, "spec"))),
                 "id 跨域重复 → 红", "跨域唯一")

    _carrier_run(lambda items: _pick(items, "plan").update(root=True, root_ref=None),
                 "同格两个根 → 红(§5.2 的粒度是格不是层)", "个根")

    _carrier_run(lambda items: _pick(items, "report").update(root_ref="no-such-carrier"),
                 "孤儿枝:root_ref 死指针 → 红", "死指针")

    _carrier_run(lambda items: _pick(items, "report").update(root_ref="claude-md"),
                 "跨树挂靠:C1 的枝挂到 C2 的根 → 红", "跨树挂靠")

    _carrier_run(lambda items: _pick(items, "report").update(root_ref=None),
                 "既不是根也没有 root_ref → 红(够不到的正文)", "够不到")

    def _cycle(items):
        _pick(items, "design-index").update(root=None, root_ref="design")
        _pick(items, "claude-md").update(root=None, root_ref="design-index")
    _carrier_run(_cycle, "root_ref 成环 → 红", "成环")

    _carrier_run(lambda items: _pick(items, "spec").update(truth_owner="memory"),
                 "truth_owner 与所在 domain 不符 → 红(协议 §2.1)", "只能有一个 owner")

    _carrier_run(lambda items: _pick(items, "design").update(promote_to=["workitem"]),
                 "上浮方向反了(project → workitem)→ 红", "寿命更长")

    _carrier_run(lambda items: _pick(items, "spec").update(reads_via=["no-such-template"]),
                 "reads_via 指向未登记模板 → 红(不许第二份模板表)", "未登记的模板")

    # federated 与 projection 不入索引树 —— 这两条豁免必须是**刻意**的,所以也验一次
    assert not api.carrier_rule_errors(
        [i for i in live if i.get("truth_owner") == "federated"], live_owners, live_names), \
        "C0 三条与 USER.md 单独拿出来也应绿(它们不入索引树)"
    print("✓ 绿:truth_owner: federated 的条目不参与根唯一/孤儿枝(§10 豁免)")

    # ── registry 全字段对账的红绿例(M5)──────────────────────────────────
    def _parity_run(mutate, label, expect_field):
        items = [dict(i) for i in live]
        mutate(items)
        bad = [r for r in _registry_parity_rows(carriers=items) if r["diffs"]]
        if expect_field is None:
            assert not bad, "%s:应绿却红了 —— %s" % (label, bad)
            print("✓ 绿:%s" % label)
        else:
            hit = [r for r in bad if any(d.startswith(expect_field) for d in r["diffs"])]
            assert hit, "%s:应红却没报 %s —— 实际 %s" % (label, expect_field, bad)
            print("✓ 红:%s" % label)

    _parity_run(lambda items: None, "carriers[] 逐字段覆盖存量 13 条(基线)", None)

    # kind 是推论:改 accrual 就该让派生的 kind 变,从而与存量不等
    _parity_run(lambda items: _pick(items, "adr").update(accrual="upsert", compact="in-place"),
                "改 adr 的 accrual → 派生 kind 由 archive 变 curated ≠ 存量", "kind")
    # form 是推论:拿掉 schema 就该由 doc 变 store
    _parity_run(lambda items: _pick(items, "design").pop("schema", None),
                "拿掉 design 的 schema → 派生 form 由 doc 变 store ≠ 存量", "form")
    _parity_run(lambda items: _pick(items, "adr").update(dir=["docs/decisions"]),
                "改 adr 的 dir → 与存量落点不等", "dir")
    _parity_run(lambda items: _pick(items, "global-memory").update(harvest="memory"),
                "改 global-memory 的 harvest token(learn→memory)→ 与存量不等", "harvest")
    _parity_run(lambda items: _pick(items, "runlog").update(status="implemented"),
                "把 runlog 报成 implemented → 与存量 planned 不等", "status")

    # ── scheme 三处登记的红绿例 ────────────────────────────────────────────
    real = set(api.read_schemes())
    assert not _scheme_errors(real, real, real | {"agent", "goal"}), "真实形状应绿"
    print("✓ 绿:declared ⊆ handled 且 declared ⊆ 白名单(白名单可以更大)")

    assert _scheme_errors(real, real - {"work"}, real), "少 handler 应红"
    assert _scheme_errors(real, real | {"ghost"}, real), "多 handler(实现了没声明)应红"
    assert _scheme_errors(real, real, real - {"runlog"}), "不在 egress 白名单应红"
    print("✓ 红:少一处 handler / 多一个未声明 handler / 不在 egress 白名单 —— 三种都红")

    print("\n== validate_registry selftest PASS ==")
    return 0


# 裸 sys.argv,不引 argparse —— 与本脚本既有风格一致(此前就是 `"--selftest" in sys.argv`)。
# 无参 = 校验真注册表(CI 既有调用,行为不变);带参 = 只跑选中的门,退出码取最坏。
_CHECKS = (("--tier-parity", _tier_parity),
           ("--carriers", _carriers),
           ("--registry-parity", _registry_parity),
           ("--scheme-registration", _scheme_registration),
           ("--selftest", _selftest))

if __name__ == "__main__":
    selected = [run for flag, run in _CHECKS if flag in sys.argv]
    sys.exit(max(run() for run in selected) if selected else _real())
