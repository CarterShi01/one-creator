#!/usr/bin/env python3
"""As-code consistency gate for the team roster.

Writes "declaration and reality agree, or the compile fails" as runnable
invariants. Drift exits non-zero; CI runs it whenever the roster or these scripts
change.

Invariants:
  1.  schema         — roster.yaml satisfies roster.schema.json
  2.  selector keys  — every binding/inline selector references only
                       axes ∪ used label keys ∪ name
  3.  resources exist — every `give` resolves; no dangling reference
  4.  card ↔ string same source — both derive from one role.description, so two
                       truths are impossible
  4b. hard axes explicit — every hard axis must appear explicitly in every
                       role/resource's labels; inheriting a hard axis is a drift
                       vector
  4c. hand-fused kind — a kind name carrying a hand prefix requires that resource's
                       hand label to equal that hand, never '*'
  4h. role body      — every roster Role needs core/roles/<name>.md: no declaring
                       what cannot be projected
  4e. provenance FK  — a resource/role's metadata.provenance.derived_from must be an
                       id in a learning-source registry (two targets, since a
                       reference lives with its consumer)
  4f. learning-source faces — sources.yaml `mined_for` is one of four faces, and
                       `kinds` is allowed only on the resource face (a data face
                       closes its own loop; a mechanism face only proposes)
  4g. writing capability is held — every write-* skill is bound by at least one
                       role. An unheld write skill means nobody can write that kind
                       of document, which is as broken as pinning the wrong owner
  5.  selector ↔ profile — resolve_resources(role) equals the generated resources.json
  6.  hand ownership — every Role explicitly belongs to a declared Hand
  7.  Agent Card     — every card has the A2A required fields
  8.  Hermes projection — every Hermes Role generates a profile
  9.  task agents    — the task capability / delegate allow-lists validate against
                       the public Agent directory closed set

Usage: python3 team/materialize/model/validate_roster.py [--regen]
"""
import json
import os
import subprocess
import sys

import yaml

TEAM = os.path.dirname(os.path.abspath(__file__))      # walk up to team/, depth-independent
while os.path.basename(TEAM) != "team" and TEAM != os.path.dirname(TEAM):
    TEAM = os.path.dirname(TEAM)
for _s in ("model", "compile", "state"):
    sys.path.insert(0, os.path.join(TEAM, "materialize", _s))
import roster_resolver as rres

GEN = os.path.join(TEAM, ".gen")


def _known_skills():
    names = set(rres.skill_descriptions())   # from the unified resource registry
    sd = os.path.join(TEAM, "core", "skills")
    if os.path.isdir(sd):
        for f in os.listdir(sd):
            if f.endswith(".md") and f != "README.md":
                names.add(f[:-3])
            elif os.path.isdir(os.path.join(sd, f)):
                names.add(f)
    return names


def _known_mcp():
    return set(rres.tools_view())   # derived from the capability catalog


def is_shared_shelf(resource):
    """A tier-0 shared shelf is installed globally rather than owned by a role, so it is
    exempt from the orphan check.

    A function because it has a second reader, the routing sensor in checkup. Two
    copies of this rule once diverged, and the copy missing the tier-0 case reported
    perfectly ordinary shared shelves as orphans every day. One rule, one
    implementation: that kind of noise trains people to ignore alerts, which is
    worse than having none.
    """
    return (resource.get("labels") or {}).get("tier") == 0


# Compatibility-only catalog rows while old Team materializers still read the
# unified v1 catalog. Their owners moved to Agent Profile System in Wave 5.
_MIGRATED_SYSTEM_RESOURCES = {
    "goal-governance", "infra-ops-lifecycle", "project-intent-governance",
    "project-governance", "system-architecture", "workitem-governance",
    "learn-from-agency-agents", "learn-from-yao", "skill-eval-gate",
    "team-ops-lifecycle", "skill-creator", "team-ops",
}


def main():
    roster = rres.load_roster(os.path.join(TEAM, "core", "roster.yaml"))
    roles = roster.get("roles", [])
    defaults = roster.get("defaults", {}) or {}
    # Hard axes are the labels the projector partitions on, and every entry must
    #   declare them explicitly. They are extremely stable — changing one is a major
    #   architectural change — and this is the single read point, so they are a
    #   constant rather than a data field.
    HARD_AXES = ("hand", "project")
    axes = set(HARD_AXES)
    errs, warns = [], []

    # 1. schema (roster plus the unified resource registry)
    try:
        import jsonschema
        schema = json.load(open(os.path.join(TEAM, "core", "roster.schema.json"), encoding="utf-8"))
        jsonschema.validate(roster, schema)
        rschema = json.load(open(rres.resource_schema_path(), encoding="utf-8"))
        jsonschema.validate(rres.load_resources(normalize=False), rschema)   # validate the raw structure
    except ImportError:
        warns.append("jsonschema 未装,跳过 schema 校验")
    except Exception as e:
        errs.append(f"[schema] roster/resources 不过 schema:{str(e).splitlines()[0]}")

    # every label key used by any role, plus name and the axes
    label_keys = set()
    for r in roles:
        label_keys |= set((r.get("labels") or {}).keys())
    label_keys |= set((roster.get("defaults", {}).get("labels") or {}).keys())
    allowed_keys = label_keys | axes | {"name"}

    # 2. selector keys are legal
    for b in roster.get("bindings", []) or []:
        try:
            ast = rres.parse_selector(b["select"])
            bad = rres.selector_keys(ast) - allowed_keys
            if bad:
                errs.append(f"[selector] binding select {b['select']!r} 引用未知键 {sorted(bad)}")
        except Exception as e:
            errs.append(f"[selector] 解析失败 {b.get('select')!r}:{e}")

    # 3. resources exist (no dangling) + 4. card ↔ string same source + 7. Agent Card
    known_sk, known_mcp = _known_skills(), _known_mcp()
    def _refs(role):
        out = []
        for it in (role.get("bind") or []):
            out += rres._as_refs(it)
        return out
    for b in roster.get("bindings", []) or []:
        for kind, name in rres._as_refs(b["give"]):
            if kind == "skill" and name not in known_sk:
                errs.append(f"[资源] binding 给了不存在的 skill: {name}")
            if kind == "mcp" and name not in known_mcp:
                errs.append(f"[资源] binding 给了不存在的 mcp: {name}")
    for r in roles:
        n = r.get("name")
        if not os.path.isfile(os.path.join(TEAM, "core", "roles", f"{n}.md")):
            errs.append(f"[Role 本体] {n} 缺 core/roles/{n}.md，无法投影到任何 Hand")
        for kind, name in _refs(r):
            if kind == "skill" and name not in known_sk:
                errs.append(f"[资源] {n}.bind 给了不存在的 skill: {name}")
            if kind == "mcp" and name not in known_mcp:
                errs.append(f"[资源] {n}.bind 给了不存在的 mcp: {name}")
        description = (r.get("description") or "").strip()
        hstr = rres.render_hermes_description(description)
        card = rres.render_agent_card(n, description)
        if description and description not in hstr:
            errs.append(f"[同源] {n}:Hermes string 未含 description(card↔string 漂移)")
        if card.get("description") != description:
            errs.append(f"[同源] {n}:Agent Card.description != role.description")
        if not (card.get("name") and isinstance(card.get("skills"), list)):
            errs.append(f"[A2A] {n}:Agent Card 缺 name/skills(A2A 必填)")

    # 3b. the WorkItem RoleRef directory shares the roster's source; an Engine/Hand
    # must not pose as a Role.
    try:
        if TEAM not in sys.path:
            sys.path.insert(0, TEAM)
        from materialize import api as team_api
        agent_directory = team_api.agents()
        expected_refs = {f"agent://{role.get('name')}" for role in roles if role.get("name")}
        if set(agent_directory) != expected_refs:
            errs.append("[RoleRef] 公共目录与 roster 角色集合不一致")
        if any("task_capabilities" in descriptor or "delegate_agent_refs" in descriptor
               for descriptor in agent_directory.values()):
            errs.append("[RoleRef] 公共目录仍携带已退役 Task capability/delegation")
    except Exception as e:
        errs.append(f"[RoleRef] 公共角色目录无效:{e}")

    # 4b. Hard axes are explicitly required: each declared hard axis must appear in
    #     every role's and resource's labels, never inherited from defaults —
    #     inheriting a hard axis is a drift vector.
    for r in roles:
        miss = sorted(a for a in axes if a not in (r.get("labels") or {}))
        if miss:
            errs.append(f"[硬轴] role {r.get('name')}:labels 缺显式硬轴 {miss}(硬轴须显式声明,不许继承 defaults)")
    # 4b2. Label domains: every value of a closed-set label must be in the registry
    #      (including '*'), so a typo or drift is red. The registry is the single
    #      source for a selector's legal values, and adding one is a deliberate
    #      registration. Open sets such as name are not validated.
    import re as _re
    import yaml as _yaml
    _lp = os.path.join(TEAM, "core", "labels.yaml")
    _lp_txt = open(_lp, encoding="utf-8").read() if os.path.isfile(_lp) else ""
    _dims = (_yaml.safe_load(_lp_txt) or {}).get("dimensions", {}) if _lp_txt else {}
    _closed = {k: set(v.get("values", [])) for k, v in _dims.items() if v.get("closed")}

    def _check_domain(labels, who):
        for k, val in (labels or {}).items():
            if k not in _closed:
                continue
            vs = val if isinstance(val, list) else [val]   # tags is a list; the other closed sets are scalars
            for v in vs:
                if v not in _closed[k] and v != "*":
                    errs.append(f"[值域] {who}:labels.{k}={v!r} 不在 core/labels.yaml 登记(加值→改 labels.yaml)")
    for r in roles:
        _check_domain(r.get("labels"), f"role {r.get('name')}")
    for x in rres.load_resources(normalize=False).get("resources", []):
        _check_domain(x.get("labels"), f"resource {x.get('name')}")

    # 4b3. Granularity guard: every registered value on a boundary_only axis must be
    #      a system boundary, not a functional category. A machine cannot judge that
    #      from a string, so the person must justify it in writing — the value's line
    #      in labels.yaml must carry a `# boundary: …` reason. A functional word that
    #      cannot be argued as a boundary does not get in, and the granularity is not
    #      diluted.
    for k, v in _dims.items():
        if not v.get("boundary_only"):
            continue
        for val in v.get("values", []):
            # find the value's list-item line and require a `# boundary:` reason on it
            pat = _re.compile(r"^\s*-\s*" + _re.escape(str(val)) + r"\b(.*)$", _re.M)
            m = pat.search(_lp_txt)
            if not m or "# boundary:" not in m.group(1):
                errs.append(f"[粒度] labels.{k}={val!r}:boundary_only 轴的值须在 labels.yaml 该行注明 "
                            f"`# boundary: <归属|信任|生命周期> — 理由`(证明它是系统边界,不是功能类)")

    # 4c. A hand-fused kind name encodes the hand into the kind, so that resource's
    #     hand label must equal the prefixed hand and may not be '*' — structurally
    #     preventing a wildcard hand from drifting in.
    HAND_PREFIX = {"cc-": "claude-code", "codex-": "codex"}
    for x in rres.load_resources().get("resources", []):
        kind = x.get("kind") or ""
        labels = x.get("labels") or {}
        miss = sorted(a for a in axes if a not in labels)
        if miss:
            errs.append(f"[硬轴] resource {x.get('name')}:labels 缺显式硬轴 {miss}")
        for pfx, want_hand in HAND_PREFIX.items():
            if kind.startswith(pfx) and labels.get("hand") != want_hand:
                errs.append(f"[hand-fused] resource {x.get('name')}:kind={kind} 应 hand=={want_hand},"
                            f"实为 {labels.get('hand')!r}(hand 编进 kind 名=结构不变式,见 ADR 0045)")

    # 4d. No profile-less persistent resource: every resource must be given out by
    #     some binding. Declaring is binding — being referenced by any binding's
    #     `give` makes it non-orphan, even when that selector currently matches zero
    #     roles: that is still an explicit assignment to a hand, not something
    #     forgotten.
    SUBSTRATE_KINDS = set()
    bound_res = set()
    for r in roles:
        for k, names in rres.resolve_resources(r, roster).items():
            for n in names:
                bound_res.add((k, n))
    for b in roster.get("bindings", []) or []:          # declaring is binding, including bindings matching zero roles
        for k, n in rres._as_refs(b["give"]):
            bound_res.add((k, n))
    for r in roles:
        for it in (r.get("bind") or []):
            for k, n in rres._as_refs(it):
                bound_res.add((k, n))
    for x in rres.load_resources().get("resources", []):
        k, n = x.get("kind"), x.get("name")
        if (k, n) in bound_res or k in SUBSTRATE_KINDS:
            continue
        if is_shared_shelf(x):                          # tier-0 shared shelf: exempt from the orphan check
            continue
        if n in _MIGRATED_SYSTEM_RESOURCES:
            continue
        errs.append(f"[孤儿] resource {n}({k}):无任何 binding give 它 —— citizen 不得 profile-less"
                    f"(给某 profile,或宽 selector 给某手,或标 tier:0 共享货架;ADR 0048/0051)")

    # 4g. A flat kind's body and implementation exist: a command needs its portable
    #     body, and a hook needs a legal intent plus its CC implementation. A
    #     declaration disagreeing with its body is red.
    _HOOK_INTENTS = {"session-start", "periodic-nudge", "post-turn", "pre-tool"}
    _repo = os.path.dirname(TEAM)
    _cmd_dir = os.path.join(_repo, "distribution", "entrypoints", "specs")
    _cc_hooks_dir = os.path.join(_repo, "distribution", "lifecycle", "claude_code")
    for x in rres.load_resources().get("resources", []):
        k, n = x.get("kind"), x.get("name")
        if k == "command":
            if not os.path.isfile(os.path.join(_cmd_dir, f"{n}.md")):
                errs.append(f"[flat-kind] command {n}:缺可移植本体 core/commands/{n}.md")
        elif k == "hook":
            if x.get("intent") not in _HOOK_INTENTS:
                errs.append(f"[flat-kind] hook {n}:intent={x.get('intent')!r} 不在词汇 {sorted(_HOOK_INTENTS)}")
            fil = x.get("file")
            if not fil:
                errs.append(f"[flat-kind] hook {n}:缺 file(CC impl 脚本名)")
            elif not os.path.isfile(os.path.join(_cc_hooks_dir, fil)):
                errs.append(f"[flat-kind] hook {n}:CC impl render/cc/hooks/{fil} 不存在(声明↔impl 漂移)")

    # 4e. provenance FK: a metadata.provenance.derived_from value must be an id in a
    #     learning-source registry. There are two registries, because a reference
    #     lives with its consumer.
    _src_path = os.path.join(TEAM, "reference", "sources.yaml")
    _src_ids = set()
    if os.path.isfile(_src_path):
        _src = yaml.safe_load(open(_src_path, encoding="utf-8")) or {}
        _src_ids = {s.get("id") for s in (_src.get("sources") or [])}
    _src_path2 = os.path.join(os.path.dirname(TEAM), "project", "documents", "reference", "sources.yaml")
    if os.path.isfile(_src_path2):
        _src2 = yaml.safe_load(open(_src_path2, encoding="utf-8")) or {}
        _src_ids |= {s.get("id") for s in (_src2.get("sources") or [])}

    def _check_prov(meta, who):
        df = ((meta or {}).get("provenance") or {}).get("derived_from")
        if df and df not in _src_ids:
            errs.append(f"[provenance] {who}:derived_from={df!r} 不在任何学习源注册表 "
                        f"(team/reference/sources.yaml · project/documents/reference/sources.yaml)—— "
                        f"先注册学习源(ADR 0052 规则 4e;records 面扩靶 ADR 0061/0080)")

    for x in rres.load_resources().get("resources", []):
        _check_prov(x.get("metadata"), f"resource {x.get('name')}")
    for r in roles:
        _check_prov(r.get("metadata"), f"role {r.get('name')}")

    # 4f. Learning-source face structure. Each `mined_for` names one face, routing
    #     inbound learning by which plane its output lands on. The derived invariant:
    #     the resource face is a data plane that closes its own loop and may carry
    #     `kinds`; a method face is a code plane that only proposes and may not.
    #     The completion mode is derived from the face and never stored, so there is
    #     nothing to drift; this only guards the structure.
    if os.path.isfile(_src_path):
        try:
            import jsonschema as _js
            _sschema = json.load(open(os.path.join(TEAM, "reference", "sources.schema.json"), encoding="utf-8"))
            _js.validate(_src, _sschema)
        except ImportError:
            pass
        except Exception as e:
            errs.append(f"[学习源] sources.yaml 不过 sources.schema.json:{str(e).splitlines()[0]}")
        _FACES = {"resource", "team-ops-method", "materialize-method", "eval-method"}
        for s in (_src.get("sources") or []):
            for mf in (s.get("mined_for") or []):
                if not isinstance(mf, dict):
                    errs.append(f"[学习源] {s.get('id')}:mined_for 应为面对象 {{face,kinds?}},实为 {mf!r}"
                                f"(旧扁平串式已废,ADR 0052 四面)")
                    continue
                face = mf.get("face")
                if face not in _FACES:
                    errs.append(f"[学习源] {s.get('id')}:未知学习面 face={face!r}(合法:{sorted(_FACES)})")
                if "kinds" in mf and face != "resource":
                    errs.append(f"[学习源] {s.get('id')}:face={face!r} 不得带 kinds"
                                f"(kinds 仅 resource 数据面有意义;*-method=代码面·提案,ADR 0052 4f)")

    # 4g. Someone holds each writing capability. A document kind is a label now and
    #     no longer pins who writes: whoever overflows writes it. That removed the
    #     old check's input, so it was replaced by the opposite-direction invariant
    #     guarding the same thing — not "a declared owner has no skill bound" but "a
    #     writing skill no role will ever use". An unheld write-* skill means nobody
    #     can write that kind of document, which is the same broken link.
    _known_sk = _known_skills()
    for sk in sorted(s for s in _known_sk if s.startswith("write-")):
        if not any(sk in (rres.resolve_resources(r, roster).get("skill") or []) for r in roles):
            errs.append(f"[doc-write] 写作 skill {sk} 没有任何 roster 角色绑定 —— "
                        f"该类文档没人能写(个体 bind 或组级 binding 补上;ADR 0085 ⑧)")

    # tier:0 means "may go unbound" (it relaxes must-bind), not "must not be bound".
    # Binding one as well is an allowed feature, not an error.

    # 5. selector ↔ profile: the generated resources.json matches resolve
    regen = "--regen" in sys.argv
    if regen:
        generated = subprocess.run(
            [sys.executable, os.path.join(TEAM, "materialize", "compile", "hermes", "gen-profiles.py")],
            capture_output=True, text=True)
        if generated.returncode:
            errs.append(f"[生成] gen-profiles 失败:{generated.stderr.strip() or generated.stdout.strip()}")
    for r in roles:
        n = r.get("name")
        rj = os.path.join(GEN, "profiles", n, "resources.json")
        if regen and not os.path.isfile(rj):
            errs.append(f"[生成] {n} 缺 .gen/profiles/{n}/resources.json")
            continue
        if os.path.isfile(rj):
            got = json.load(open(rj, encoding="utf-8"))
            want = rres.resolve_resources(r, roster)
            for kind in ("skills", "mcp", "plugins", "toolsets"):
                gk = {"skills": "skill", "mcp": "mcp", "plugins": "cc-plugin", "toolsets": "toolset"}[kind]
                if sorted(got.get(kind, [])) != want.get(gk, []):
                    errs.append(f"[漂移] {n}.{kind}:resources.json={got.get(kind)} != resolve={want[gk]}(跑 gen-profiles)")

        # Hermes is a Hand plus resident provider and holds no second Card/DAG
        # authority. Placed on the generated-artifact gate so that adding a Hermes
        # Role is blocked even if the policy edit is forgotten.
        hand = rres.effective_labels(r, defaults).get("hand")
        cfg_path = os.path.join(GEN, "profiles", n, "config.overrides.yaml")
        if regen and hand == "hermes":
            if not os.path.isfile(cfg_path):
                errs.append(f"[Hermes 投影] {n} 缺 config.overrides.yaml")
            else:
                cfg = yaml.safe_load(open(cfg_path, encoding="utf-8")) or {}
                disabled = (((cfg.get("agent") or {}).get("disabled_toolsets")) or [])
                if "kanban" not in disabled:
                    errs.append(f"[Hermes 投影] {n} 未禁用原生 kanban")
                if "kanban" in cfg:
                    errs.append(f"[Hermes 投影] {n} 仍下发 kanban 配置，与 Brain Card authority 冲突")

    # 6. Hand ownership: Hermes is a peer Hand; `none` must not imply brain-native.
    hands_doc = yaml.safe_load(open(os.path.join(TEAM, "core", "hands.yaml"), encoding="utf-8")) or {}
    known_hands = set((hands_doc.get("hands") or {}).keys())
    for role in roles:
        hand = rres.effective_labels(role, defaults).get("hand")
        if not hand or hand == "none" or hand not in known_hands:
            errs.append(f"[hand] {role.get('name')} 未显式归属已声明 Hand:{hand!r}")
        fallbacks = ((role.get("execution") or {}).get("fallback_hands") or [])
        if len(fallbacks) != len(set(fallbacks)):
            errs.append(f"[placement] {role.get('name')}.execution.fallback_hands 有重复值")
        for fallback in fallbacks:
            if fallback not in known_hands:
                errs.append(f"[placement] {role.get('name')} fallback Hand 未声明:{fallback!r}")
            if fallback == hand:
                errs.append(f"[placement] {role.get('name')} fallback 不得重复原生 Hand:{hand!r}")

    # Flattening soft gate, computed per role: too many tools exposed to one role
    # drags on its reasoning. A warning, not a failure.
    FLAT_CAP = 12
    for r in roles:
        res = rres.resolve_resources(r, roster)
        ntool = len(res["mcp"]) + len(res.get("toolset", []))
        if ntool > FLAT_CAP:
            warns.append(f"[别铺平] {r.get('name')} 暴露 {ntool} 个 tool(mcp+toolset)> 软上限 {FLAT_CAP}")

    # 9. Resource registry: unique names, and every give-select resolves
    reg = rres.load_resources()
    seen_r = set()
    for r in reg.get("resources", []):
        nm = r.get("name")
        if nm in seen_r:
            errs.append(f"[资源] capability catalog 重名:{nm}")
        seen_r.add(nm)
    for b in roster.get("bindings", []) or []:
        give = b["give"]
        for it in (give if isinstance(give, list) else [give]):
            if isinstance(it, dict) and "select" in it:
                try:
                    rres.select_resources(it["select"], reg)   # parsing and evaluating without raising means the selector is legal
                except Exception as e:
                    errs.append(f"[资源] binding give-select {it['select']!r} 非法:{e}")

    print("=== validate_roster(as-code 一致性闸)===")
    print(f"角色={len(roles)} · axes={sorted(axes)} · 已知 skill={len(known_sk)}/mcp={len(known_mcp)} · 资源注册={len(seen_r)}")
    for w in warns:
        print("  ⚠", w)
    if errs:
        for e in errs:
            print("  ✗", e)
        print(f"FAIL: {len(errs)} 处漂移/错误")
        return 1
    print(f"✓ PASS:schema · selector 键 · 资源存在 · card↔string 同源 · flat-kind 本体/impl · selector↔profile · Role↔Hand · A2A 全过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
