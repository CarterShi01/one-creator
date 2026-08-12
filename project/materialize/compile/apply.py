#!/usr/bin/env python3
"""apply.py — 把一个项目物化到某只手的落点(ADR 0069 落地阶段 ④)。

**物化 = 把项目纳入这只手的管辖范围**。声明是真相、单向下行;这里写出的都是可弃副本,
丢了重跑即可,**任何落点都不得回写声明**。

用法:
  python3 project/materialize/compile/apply.py <slug> --hand <hand> --workdir <项目目录>
      [--rules]     额外把托管块写进项目内规则文件(CLAUDE.md/AGENTS.md)。
                    **会随 git travel**,故 opt-in;无 hook 的手(codex)不加这个等于白物化,
                    会给出警告。
      [--dry-run]   只打印计划,不落盘
  python3 project/materialize/compile/apply.py --drift      物化↔声明漂移体检(doctor 用,漂移即 rc=1)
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
    """返回 [(动作, 路径)]。幂等:重跑不变即 unchanged。"""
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
    """物化↔声明漂移体检的**结构化结果**(不打印、不退出)。

    `drift()` 拿它渲染 CLI(doctor 按 rc 用);`project/project-ops/checkup.py` 的 S2
    拿它当传感器 —— 一份逻辑两个消费方,比让 checkup 解析文案少一处漂移。

    返回 `(findings, skipped, available, reason)`:
      · `available=False` 表示**查不了**(projects_registry 不可达)—— 与"查了没问题"
        必须能区分开,否则 checkup 会把"不知道"当成"全绿"报上去。

    判读(三条,各有意义):
      · 声明了但本手未物化      → 跳过(按需物化 = 这只手不参与该项目,不是错)
      · 有 local_workdir 但缺缓存 → 漂移(接入过却没物化,SessionStart 注入不到项目身份)
      · 物化了但缓存 ≠ 声明     → 漂移,**点名具体字段**(该重跑 apply.py)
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
            continue                      # 未物化到本手 —— 按需物化,不是错
        wd = rec.get("local_workdir")
        wd = os.path.abspath(os.path.expanduser(wd)) if wd else None
        if not wd or not os.path.isdir(wd):
            skipped += 1
            continue                      # 本机无句柄(远程项目)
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
    """物化↔声明漂移体检(ADR 0069 落地阶段 ⑤)。改了 project/core/<slug>.yaml 之后,
    各手已物化的 `.oc/project.json` 会**静默变陈**——没人会发现,除非有这道检查。

    注意方向:三层分离之前只有「声明↔现实」(substrate vs 就地推导,records_sweep --drift,
    那条**仍然正确**,不需反转——substrate 本就是物化层的推导缓存)。缺的是这一条:
    **物化产物 vs 声明源**。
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
    """离线自检:临时目录里物化,盯住幂等 · 单向下行 · degrade 兜底 · 未知手报错。"""
    import tempfile
    ok = []

    def chk(desc, cond, got=None):
        print(("  ✓ " if cond else "  ✗ ") + desc + ("" if cond else f"  | got: {got!r}"))
        ok.append(bool(cond))

    d = {"slug": "t-proj", "board": "t-proj", "title": "T Proj", "category": "lab",
         "division": "engineering", "exposure": "private",
         "description": "一句话\n  路由面"}

    # 策略从 hands.yaml 的 ambient.supported 推导,不是硬编码
    chk("cc 有 hook → native", PJ.strategy("claude-code") == "native", PJ.strategy("claude-code"))
    chk("codex 无 hook → degrade", PJ.strategy("codex") == "degrade", PJ.strategy("codex"))
    chk("未在 hands.yaml 登记的手 → 无策略", PJ.strategy("github-copilot") is None,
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

    # degrade 的手:必须落 rules_file 才看得见
    _, a3 = apply("t-proj", "codex", wd, write_rules=True, decl=d)
    agents = os.path.join(wd, "AGENTS.md")
    chk("codex 走 AGENTS.md(rules_file 由 hands.yaml 声明)",
        os.path.isfile(agents), [x[1] for x in a3])
    body = open(agents, encoding="utf-8").read()
    chk("托管块含标记与描述(块标量归一为单行)",
        PJ.MARK_BEGIN in body and "一句话 路由面" in body, body[:120])

    # 幂等:块被替换而非重复追加
    open(agents, "a", encoding="utf-8").write("\n人手写的内容不该被吃掉\n")
    apply("t-proj", "codex", wd, write_rules=True, decl=d)
    body2 = open(agents, encoding="utf-8").read()
    chk("重跑只替换托管块,不重复追加", body2.count(PJ.MARK_BEGIN) == 1, body2.count(PJ.MARK_BEGIN))
    chk("块外的人手内容保留", "人手写的内容不该被吃掉" in body2, body2[-80:])

    # Hermes resident scope 由 Brain/Project registry 注入，本投影器不写 Provider Home。
    pl_h = PJ.plan(d, "hermes", wd)
    chk("hermes 无 Provider 业务副本(由 Brain 注入 Project scope)", pl_h["targets"] == [], pl_h)

    # 漂移体检:隔离的空 registry 下应全跳过且 rc=0(未物化 ≠ 错)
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
        print("⚠ 这只手没有 hook(hands.yaml ambient.supported=false)——不加 --rules 的话它读不到"
              "项目身份,等于白物化。", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
