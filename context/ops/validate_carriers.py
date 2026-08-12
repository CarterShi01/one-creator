#!/usr/bin/env python3
"""Shape checks over the Context declarations: the `carriers[]` structural gate and
the ref-scheme registration gate.

The rules live in `context/api.py` (`validation_errors()` /
`carrier_rule_errors()`); this script is a CLI shell plus positive/negative
self-tests.

Both gates can genuinely go red:

  --carriers             structural gate (unique ids, exposure visibility,
                         truth_owner alignment, promotion direction, traceable
                         reads_via)
  --scheme-registration  every ref scheme must be registered in all three places

Usage:
  python3 context/ops/validate_carriers.py
  python3 context/ops/validate_carriers.py --carriers --scheme-registration --selftest
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CONTEXT_DIR = os.path.dirname(HERE)
REPO_ROOT = os.path.dirname(CONTEXT_DIR)
sys.path.insert(0, REPO_ROOT)
sys.path.insert(0, HERE)

from context import api  # noqa: E402

_EXPOSURE_LABEL = {
    "injected":   "系统自动进窗口",
    "documented": "靠一句说明,agent 自己去读",
    "flowed":     "走 OC 流程经工具自然拿到",
    "none":       "不进 LLM",
}


def _real():
    errors = api.validation_errors()
    if errors:
        print("✗ Context 声明校验失败:")
        for error in errors:
            print("   -", error)
        return 1
    items = api.carriers()
    print("✓ Context 声明通过校验")
    print("  · %d 条 carrier / %d 条 read template" % (len(items), len(api.templates())))
    for exposure in ("injected", "documented", "flowed", "none"):
        ids = sorted(i["id"] for i in items if i.get("exposure") == exposure)
        print("  · %-11s %-24s %s" % (exposure, "(%s)" % _EXPOSURE_LABEL[exposure], " ".join(ids)))
    planned = sorted(i["id"] for i in items if i.get("status") == "planned")
    if planned:
        print("  · 已声明未实现:%s" % " ".join(planned))
    print("  · scheme 白名单:%s" % " ".join(sorted(api.read_schemes())))
    print("  · harvest 去向闭集(派生):%s" % " ".join(api.harvest_destinations()))
    print("  · 其中留长期:%s" % " ".join(api.long_term_destinations()))
    return 0


# ── Gate 1: the carriers[] structural gate ──────────────────────────────────
# The rules live in `context/api.py::carrier_rule_errors()`; this only prints.
# The declarations live in each domain's own file, not in context/.

def _carriers():
    try:
        items = api.carriers()
    except Exception as exc:      # noqa: BLE001
        print("✗ carriers 读不出来:%s" % exc)
        return 1
    errors = api.carrier_errors()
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
    return 0


# ── Gate 2: a ref scheme must be registered in all three places ─────────────
# Adding a scheme used to have no gate at all, and missing one registration makes
# `context_read` return not_found for everything, silently — indistinguishable
# from "the object does not exist". It happened twice, so this is a missing gate,
# not carelessness.
#
# Do not invert the direction:
#   · the declaration is the source, the other two are consumers. A missing
#     consumer is red; an extra reader handler is also red (implemented but never
#     declared, which drifts just as badly).
#   · against the egress allowlist the relation is one-way containment, not
#     equality: that list also holds ref families which carry no readable body and
#     should have no reader handler.

_READER_REL = "brain-mcp/app/context_reader.py"          # the handler table
_EGRESS_REL = "brain-mcp/kernel/boundary/egress.py"      # WORKITEM_REF_SCHEMES


def _extract(rel, pattern, what):
    """Extract a section from a source file and return the bare scheme names in it.
    Unreadable or unextractable must both be red.

    Skipping on failure would make the gate silently absent, which is the very
    thing it guards against, so there is no degraded path.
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
    body = re.sub(r"#[^\n]*", "", block.group(1))        # comments mention schemes too; strip them first
    return set(re.findall(r'"([a-z][a-z0-9+.-]*)"', body)), None


def _scheme_errors(declared, handled, whitelisted):
    """The comparison rule across the three registrations. A pure function, so
    negative cases can break one input precisely."""
    errors = []
    gap = sorted(declared - handled)
    if gap:
        errors.append("scheme %s 已在 resources.read 声明,却没有 context_reader handler —— "
                      "`context_read` 会一律 not_found,且静默" % gap)
    reverse = sorted(handled - declared)
    if reverse:
        errors.append("scheme %s 有 reader handler 却没在 resources.read 声明 —— "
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
    print("  · context/domain.yaml 的 resources.read(源)")
    print("  · %s 的 handler 表" % _READER_REL)
    print("  · %s 的 WORKITEM_REF_SCHEMES(单向包含,不是相等)" % _EGRESS_REL)
    return 0


# ── Positive and negative cases ─────────────────────────────────────────────
# One of each per invariant: a gate with no negative case is not a gate. The
# negative case breaks one input precisely.

_ok = []


def _check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("  PASS " if cond else "  FAIL ") + desc + ("" if cond or got is None else " — %r" % (got,)))


def _rules(items, owners=None, templates=None, repo_root=None):
    """Run the pure rules; owners/templates default to the real values so a test can
    break exactly one thing."""
    if owners is None:
        owners = {"context": "context", "memory": "memory",
                  "workitem": "workitem", "execution": "execution"}
    if templates is None:
        templates = {t.get("name") for t in api.templates()}
    return api.carrier_rule_errors(items, owners, templates, repo_root)


def _selftest():
    print("carriers 结构闸红绿例:")
    real = api.carriers()

    _check("绿:真实声明零错", not _rules(real, repo_root=REPO_ROOT))

    dup = [dict(real[0]), dict(real[1])]
    dup[1]["id"] = dup[0]["id"]
    _check("红:id 跨域重复", any("重复声明" in e for e in _rules(dup)))

    bad_owner = [dict(i) for i in real if i.get("domain") == "context"][:1]
    bad_owner[0]["truth_owner"] = "memory"
    _check("红:truth_owner 与所在域不符", any("truth_owner" in e for e in _rules(bad_owner)))

    backwards = [{"id": "x", "domain": "context", "subject": "principal",
                  "medium": "git-repo", "promote_to": ["workitem"]}]
    _check("红:上浮方向反了(principal → workitem)",
           any("寿命更长" in e for e in _rules(backwards)))

    unknown_tpl = [{"id": "y", "domain": "context", "subject": "project",
                    "medium": "git-repo", "reads_via": ["no-such-template"]}]
    _check("红:reads_via 指向未登记模板",
           any("未登记的模板" in e for e in _rules(unknown_tpl)))

    # exposure gate: `documented` must be mentioned in CLAUDE.md
    ghost = [{"id": "z", "domain": "context", "subject": "project", "medium": "git-repo",
              "exposure": "documented", "dir": ["docs/no-such-dir-xyz"]}]
    _check("红:documented 的 dir 没在 CLAUDE.md 里出现过",
           any("没提过" in e for e in _rules(ghost, repo_root=REPO_ROOT)))

    nodir = [{"id": "w", "domain": "context", "subject": "project", "medium": "git-repo",
              "exposure": "documented"}]
    _check("红:documented 却没有 dir(没有可说的「在哪」)",
           any("没有 dir" in e for e in _rules(nodir, repo_root=REPO_ROOT)))

    print("scheme 登记红绿例:")
    _check("绿:三处一致", not _scheme_errors({"repo"}, {"repo"}, {"repo", "workitem"}))
    _check("红:声明了没 handler", any("not_found" in e for e in
                                     _scheme_errors({"repo", "work"}, {"repo"}, {"repo", "work"})))
    _check("红:有 handler 没声明", any("反向漂移" in e for e in
                                      _scheme_errors({"repo"}, {"repo", "work"}, {"repo"})))
    _check("红:不在 egress 白名单", any("恒为 null" in e for e in
                                       _scheme_errors({"repo"}, {"repo"}, set())))

    print("\nselftest: %d 过 · %d 败" % (sum(_ok), len(_ok) - sum(_ok)))
    return 0 if all(_ok) else 1


# Bare sys.argv rather than argparse, matching this script's existing style.
_CHECKS = (("--carriers", _carriers),
           ("--scheme-registration", _scheme_registration),
           ("--selftest", _selftest))

if __name__ == "__main__":
    selected = [run for flag, run in _CHECKS if flag in sys.argv]
    sys.exit(max((run() for run in selected), default=_real()))
