#!/usr/bin/env python3
"""Materialize one project into one hand's target.

Materializing means bringing the project into that hand's jurisdiction. The
declaration is the truth and flows one way down; everything written here is a
disposable copy that can be regenerated, and no target may write back to the
declaration.

Usage:
  python3 project/materialize/compile/apply.py <slug> --hand <hand> --workdir <dir>
      [--rules]     also write the managed block into the project's rules file
                    (CLAUDE.md/AGENTS.md). That travels with git, hence opt-in;
                    for a hand with no hook, omitting it makes materialization
                    pointless, and a warning says so.
      [--dry-run]   print the plan, write nothing
  python3 project/materialize/compile/apply.py --drift      materialization-vs-declaration drift check
  python3 project/materialize/compile/apply.py --selftest
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "model"))
import project_resolver as pres  # noqa: E402
import projector as PJ  # noqa: E402


def _decl(slug):
    for p in pres.load_projects():
        if p.get("slug") == slug:
            return p
    return None


def apply(slug, hand, workdir, write_rules=False, dry=False, decl=None):
    """Returns [(action, path)]. Idempotent: an unchanged re-run reports unchanged."""
    d = decl or _decl(slug)
    if d is None:
        raise SystemExit(f"✗ 未声明的项目 '{slug}' —— 先写 project/core/{slug}.yaml")
    pl = PJ.plan(d, hand, workdir)
    if pl.get("error"):
        raise SystemExit("✗ " + pl["error"])
    acts = []
    for t in pl["targets"]:
        if t["kind"] == "cache":
            body = json.dumps(PJ.render_json(d), ensure_ascii=False, indent=2) + "\n"
            old = None
            if os.path.isfile(t["path"]):
                try:
                    old = open(t["path"], encoding="utf-8").read()
                except OSError:
                    old = None
            act = "unchanged" if old == body else ("write" if old is None else "update")
            if not dry and act != "unchanged":
                os.makedirs(os.path.dirname(t["path"]), exist_ok=True)
                with open(t["path"], "w", encoding="utf-8") as f:
                    f.write(body)
            acts.append((act, t["path"]))
        elif t["kind"] == "rules":
            if not write_rules:
                acts.append(("skipped(需 --rules)", t["path"]))
                continue
            old = ""
            if os.path.isfile(t["path"]):
                try:
                    old = open(t["path"], encoding="utf-8").read()
                except OSError:
                    old = ""
            new, act = PJ.upsert_block(old, PJ.render_block(d))
            if not dry and new != old:
                os.makedirs(os.path.dirname(t["path"]) or ".", exist_ok=True)
                with open(t["path"], "w", encoding="utf-8") as f:
                    f.write(new)
            acts.append((act, t["path"]))
    return pl, acts


def drift_findings():
    """Structured results of the materialization-vs-declaration drift check. Prints
    nothing, exits nothing.

    `drift()` renders it for the CLI and checkup's S2 uses it as a sensor — one
    implementation, two consumers, one less place to drift than parsing text.

    Returns `(findings, skipped, available, reason)`. `available=False` means the
    check could not run, which must stay distinguishable from "checked and fine",
    or checkup reports "unknown" as "all green".

    Three readings, each meaningful:
      · declared but not materialized here → skipped: materialization is on demand,
        so this hand simply does not take part in that project
      · has a local_workdir but no cache   → drift: onboarded but never materialized,
        so session start cannot inject the project identity
      · materialized but cache ≠ declaration → drift, naming the specific fields
    """
    brain = os.path.join(pres.REPO, "brain-mcp")
    if brain not in sys.path:
        sys.path.insert(0, brain)
    try:
        import _paths  # noqa: F401,PLC0415 - register current Brain domain paths.
        import projects_registry as REG
        import storage_port
        if not storage_port.configured():
            if pres.REPO not in sys.path:
                sys.path.insert(0, pres.REPO)
            import storage
            if storage.configured():
                storage.root(required=True)
                storage.require_activation(storage.OC_CORE_SCOPE)
                storage_port.configure(storage)
    except ImportError:
        return [], 0, False, "projects_registry 不可达(裸 host 无 brain-mcp)"
    except Exception as e:  # noqa: BLE001 - sensor must report unavailable, not guess green.
        return [], 0, False, f"Storage project.registry 不可达:{type(e).__name__}: {e}"
    bad, skipped = [], 0
    for d in pres.load_projects():
        slug = d.get("slug")
        rec = REG.read(slug)
        if rec is None:
            skipped += 1
            continue                      # not materialized for this hand; on-demand, not an error
        wd = rec.get("local_workdir")
        wd = os.path.abspath(os.path.expanduser(wd)) if wd else None
        if not wd or not os.path.isdir(wd):
            skipped += 1
            continue                      # no handle on this machine (remote project)
        cache = os.path.join(wd, ".oc", "project.json")
        want = PJ.render_json(d)
        if not os.path.isfile(cache):
            bad.append({"code": "S2-missing-cache", "level": "high", "slug": slug,
                        "detail": f"已接入但未物化 —— {cache} 不存在(开会话注入不到项目身份)",
                        "evidence": {"cache": cache}})
            continue
        try:
            got = json.load(open(cache, encoding="utf-8"))
        except (OSError, ValueError) as e:
            bad.append({"code": "S2-cache-unreadable", "level": "high", "slug": slug,
                        "detail": f"缓存读不了({e.__class__.__name__})",
                        "evidence": {"cache": cache}})
            continue
        diff = sorted(k for k in set(want) | set(got) if want.get(k) != got.get(k))
        if diff:
            bad.append({"code": "S2-field-drift", "level": "high", "slug": slug,
                        "detail": f"缓存陈旧,字段 {diff} 与声明不符",
                        "evidence": {"fields": diff,
                                     "declared": {k: want.get(k) for k in diff},
                                     "materialized": {k: got.get(k) for k in diff}}})
    return bad, skipped, True, None


def drift(as_json=False):
    """Materialization-vs-declaration drift check. After editing a project declaration,
    every hand's materialized `.oc/project.json` goes stale silently, and nobody
    notices without this check.

    Note the direction: the pre-existing check compares declaration against reality,
    which is still correct. The missing one was this — materialized output against
    the declaration source.
    """
    bad, skipped, available, reason = drift_findings()
    if as_json:
        print(json.dumps({"available": available, "reason": reason,
                          "skipped": skipped, "findings": bad},
                         ensure_ascii=False, indent=2))
        return 1 if bad else 0
    if not available:
        print(f"· {reason},跳过物化漂移体检")
        return 0
    if bad:
        print(f"✗ 物化↔声明漂移 {len(bad)} 处(ADR 0069:声明是真相,物化是可弃副本):")
        for b in bad:
            print(f"  ✗ {b['slug']}: {b['detail']}")
        print("  修:python3 project/materialize/compile/apply.py <slug> --hand <hand> --workdir <dir>")
        return 1
    print(f"✓ 物化↔声明一致(跳过 {skipped} 个未物化/本机无句柄的项目)")
    return 0


def selftest():
    """Offline selftest: materialize into a temp directory, watching idempotency,
    one-way flow, the degrade fallback, and an unknown hand erroring."""
    import tempfile
    ok = []

    def chk(desc, cond, got=None):
        print(("  ✓ " if cond else "  ✗ ") + desc + ("" if cond else f"  | got: {got!r}"))
        ok.append(bool(cond))

    d = {"slug": "t-proj", "board": "t-proj", "title": "T Proj", "category": "lab",
         "division": "engineering", "exposure": "private",
         "description": "一句话\n  路由面"}

    # the strategy is derived from Distribution's target descriptor, not hardcoded
    chk("cc 有 hook → native", PJ.strategy("claude-code") == "native", PJ.strategy("claude-code"))
    chk("codex 无 hook → degrade", PJ.strategy("codex") == "degrade", PJ.strategy("codex"))
    chk("未在 Distribution 登记的手 → 无策略", PJ.strategy("github-copilot") is None,
        PJ.strategy("github-copilot"))

    wd = tempfile.mkdtemp(prefix="oc-mat-")
    pl, a1 = apply("t-proj", "claude-code", wd, decl=d)
    cache = os.path.join(wd, ".oc", "project.json")
    chk("默认只写 .oc/project.json(不碰 repo 内规则文件)",
        [x[0] for x in a1] == ["write", "skipped(需 --rules)"], a1)
    chk("缓存落盘且含声明字段", json.load(open(cache, encoding="utf-8"))["title"] == "T Proj")
    chk("缓存不含物化层/运行态字段",
        all(k not in json.load(open(cache, encoding="utf-8"))
            for k in ("local_workdir", "note", "memory", "squad")))

    _, a2 = apply("t-proj", "claude-code", wd, decl=d)
    chk("重跑幂等(unchanged)", a2[0][0] == "unchanged", a2)

    # a degrade hand: only the rules_file makes it visible
    _, a3 = apply("t-proj", "codex", wd, write_rules=True, decl=d)
    agents = os.path.join(wd, "AGENTS.md")
    chk("codex 走 AGENTS.md(rules_file 由 target descriptor 声明)",
        os.path.isfile(agents), [x[1] for x in a3])
    body = open(agents, encoding="utf-8").read()
    chk("托管块含标记与描述(块标量归一为单行)",
        PJ.MARK_BEGIN in body and "一句话 路由面" in body, body[:120])

    # idempotent: the block is replaced, not appended again
    open(agents, "a", encoding="utf-8").write("\n人手写的内容不该被吃掉\n")
    apply("t-proj", "codex", wd, write_rules=True, decl=d)
    body2 = open(agents, encoding="utf-8").read()
    chk("重跑只替换托管块,不重复追加", body2.count(PJ.MARK_BEGIN) == 1, body2.count(PJ.MARK_BEGIN))
    chk("块外的人手内容保留", "人手写的内容不该被吃掉" in body2, body2[-80:])

    # The resident scope is injected by the Brain/Project registry; this projector
    # never writes the provider home.
    pl_h = PJ.plan(d, "hermes", wd)
    chk("hermes 无 Provider 业务副本(由 Brain 注入 Project scope)", pl_h["targets"] == [], pl_h)

    # drift check: against an isolated empty registry everything skips and rc=0
    old_root = os.environ.get("OC_PROJECTS_ROOT")
    os.environ["OC_PROJECTS_ROOT"] = os.path.join(wd, "_empty_registry")
    try:
        chk("漂移体检:未物化的项目跳过、不当红", drift() == 0)
    finally:
        if old_root is None:
            os.environ.pop("OC_PROJECTS_ROOT", None)
        else:
            os.environ["OC_PROJECTS_ROOT"] = old_root

    print(f"\nprojector selftest: {sum(ok)} 过 · {len(ok) - sum(ok)} 败")
    return all(ok)


def main():
    argv = sys.argv[1:]
    if "--selftest" in argv:
        return 0 if selftest() else 1
    if "--drift" in argv:
        return drift(as_json="--json" in argv)
    if not argv or argv[0].startswith("-"):
        print(__doc__, file=sys.stderr)
        return 2
    slug = argv[0]
    hand = argv[argv.index("--hand") + 1] if "--hand" in argv else None
    workdir = argv[argv.index("--workdir") + 1] if "--workdir" in argv else None
    if not hand or not workdir:
        print("✗ 需要 --hand <hand> 与 --workdir <项目目录>", file=sys.stderr)
        return 2
    pl, acts = apply(slug, hand, workdir,
                     write_rules="--rules" in argv, dry="--dry-run" in argv)
    print(f"{slug} → {hand}(策略 {pl['strategy']}){'  [dry-run]' if '--dry-run' in argv else ''}")
    for act, path in acts:
        print(f"  {act:<22} {path}")
    if pl.get("note"):
        print(f"  · {pl['note']}")
    if pl["strategy"] == "degrade" and "--rules" not in argv:
        print("⚠ 这只手的 target descriptor 仅支持 emulated context——不加 --rules 的话它读不到"
              "项目身份,等于白物化。", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
