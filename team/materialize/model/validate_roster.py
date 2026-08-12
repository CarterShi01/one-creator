#!/usr/bin/env python3
"""validate_roster.py — team roster v2 的 as-code 一致性闸(ADR 0034 Phase 4)。

把"声明↔现实一致即编译失败"写成可跑的不变式(创始人反复踩的漂移类 bug → CI 拦死)。
漂移即非零退出。CI(.github/workflows/team-roster-validate.yml)在改 roster/scripts 时跑。

不变式:
  1. schema      —— roster.yaml 过 roster.schema.json
  2. selector 键 —— 每条 binding/inline 的 selector 只引用 axes ∪ 已用标签键 ∪ name
  3. 资源存在    —— give 的 skill ∈ skills/+capdesc · mcp ∈ capability catalog(无悬空引用)
  4. card↔string 同源 —— 二者都从同一 role.description 派生(不可能两份真相)
  4b. 硬轴显式 —— axes 里每个硬轴(hand/project)必须在每个 role/resource 的 labels 显式出现,不许继承(ADR 0045 防漂移)
  4c. hand-fused kind —— 个性化 kind 名带 hand 前缀(cc-/codex-)→ 该资源 labels.hand 必须==前缀对应手,不许 '*'(ADR 0045 结构不变式)
  4h. Role 本体 —— 每个 roster Role 必须有 core/roles/<name>.md，禁止声明了却无法投影
  4e. provenance FK —— 资源/角色的 metadata.provenance.derived_from ∈ 学习源注册表 id(ADR 0052;
                  双靶:team/reference + context/reference 两个 sources.yaml,ADR 0061 ⑥/0080)
  4f. 学习源面 —— sources.yaml mined_for = 四面(resource/team-ops-method/materialize-method/eval-method):
                  过 sources.schema.json + kinds 仅 resource 面(数据面·自助闭环 vs 机制面·只提案,派生不变式,ADR 0052)
  4g. 写作能力有人具备 —— 每个 write-* skill 至少被一个 roster 角色绑上(ADR 0085 ⑧;取代原「文种默认 owner ↔ bind」)
  5. selector↔profile —— resolve_resources(role) == .gen 的 resources.json(若已生成)
  6. Hand 归属 —— 每个 Role 必须显式归属已声明 Hand，不得用 none 暗示 Hermes
  7. Agent Card  —— 每张 card 具 A2A 必填(name/description/skills:list)
  8. Hermes 投影 —— 每个 Hermes Role 都生成 profile，且统一禁用原生 kanban
  9. Task Agent —— hands.yaml 的 task capability/delegate allow-list 经公共 Agent directory 闭集校验

用法:python3 team/materialize/model/validate_roster.py [--regen]   # --regen 先跑 gen-profiles 再比 .gen
"""
import json
import os
import subprocess
import sys

import yaml

TEAM = os.path.dirname(os.path.abspath(__file__))      # 向上找 team/(深度无关)
while os.path.basename(TEAM) != "team" and TEAM != os.path.dirname(TEAM):
    TEAM = os.path.dirname(TEAM)
for _s in ("model", "compile", "state"):
    sys.path.insert(0, os.path.join(TEAM, "materialize", _s))
import roster_resolver as rres

GEN = os.path.join(TEAM, ".gen")


def _known_skills():
    names = set(rres.skill_descriptions())   # ADR 0036:统一资源注册表(取代 capability-descriptions.yaml)
    sd = os.path.join(TEAM, "core", "skills")
    if os.path.isdir(sd):
        for f in os.listdir(sd):
            if f.endswith(".md") and f != "README.md":
                names.add(f[:-3])
            elif os.path.isdir(os.path.join(sd, f)):
                names.add(f)
    return names


def _known_mcp():
    return set(rres.tools_view())   # ADR 0036:派生自 capability catalog(取代 tools.yaml)


def is_shared_shelf(resource):
    """tier-0 共享货架 —— **装手全局、不是某个角色的公民**,故豁免孤儿判定(ADR 0051)。

    抽成函数是因为它有第二个读者(`team-ops/checkup.py` 的路由传感器)。
    这条规则原来在两处各写一遍,而**只有这里写全了** —— 传感器少了 tier-0 这一格,
    于是把七个规规矩矩的共享货架报成孤儿,天天喊而每次都是假的。
    一条规则一处实现:那种噪音训练人忽略告警,比没有告警更糟。
    """
    return (resource.get("labels") or {}).get("tier") == 0


def main():
    roster = rres.load_roster(os.path.join(TEAM, "core", "roster.yaml"))
    roles = roster.get("roles", [])
    defaults = roster.get("defaults", {}) or {}
    # 硬轴 = 投影器分区、必须每条显式声明的 label(flat-artifact-kinds:从 roster `axes:` 字段收敛成常量——
    #   硬轴极稳定[改它=重大架构变],单一读点在此,不值得作数据字段;改硬轴=改这一行)。
    HARD_AXES = ("hand", "project")
    axes = set(HARD_AXES)
    errs, warns = [], []

    # 1. schema(roster + resources 统一注册表)
    try:
        import jsonschema
        schema = json.load(open(os.path.join(TEAM, "core", "roster.schema.json"), encoding="utf-8"))
        jsonschema.validate(roster, schema)
        rschema = json.load(open(rres.resource_schema_path(), encoding="utf-8"))
        jsonschema.validate(rres.load_resources(normalize=False), rschema)   # 校验原始结构(kind/substrate 仅在 labels)
    except ImportError:
        warns.append("jsonschema 未装,跳过 schema 校验")
    except Exception as e:
        errs.append(f"[schema] roster/resources 不过 schema:{str(e).splitlines()[0]}")

    # 标签键全集(出现在任一角色 labels 里的键)+ name + axes
    label_keys = set()
    for r in roles:
        label_keys |= set((r.get("labels") or {}).keys())
    label_keys |= set((roster.get("defaults", {}).get("labels") or {}).keys())
    allowed_keys = label_keys | axes | {"name"}

    # 2. selector 键合法
    for b in roster.get("bindings", []) or []:
        try:
            ast = rres.parse_selector(b["select"])
            bad = rres.selector_keys(ast) - allowed_keys
            if bad:
                errs.append(f"[selector] binding select {b['select']!r} 引用未知键 {sorted(bad)}")
        except Exception as e:
            errs.append(f"[selector] 解析失败 {b.get('select')!r}:{e}")

    # 3. 资源存在(no dangling)+ 4. card↔string 同源 + 7. Agent Card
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

    # 3b. WorkItem RoleRef directory 与 roster 同源;Engine/Hand 不冒充 Role。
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

    # 4b. 硬轴显式必填(ADR 0045 防漂移):axes 声明的每个硬轴必须在每个 role/resource 的 labels 里
    #     显式出现,不许靠 defaults 继承 —— 继承硬轴=漂移向量(同 cc-plugin hand:'*' bug 根)。
    for r in roles:
        miss = sorted(a for a in axes if a not in (r.get("labels") or {}))
        if miss:
            errs.append(f"[硬轴] role {r.get('name')}:labels 缺显式硬轴 {miss}(硬轴须显式声明,不许继承 defaults)")
    # 4b2. label 值域(core/labels.yaml,ADR 0047):闭集 label 的每个值 ∈ 登记表(含 '*');typo/漂移即红。
    #      selector 的合法值域单一真相;加新值=改 labels.yaml(刻意注册)。开集(name 等)不校验。
    #      tags = 系统分界线轴(闭集 + boundary_only):R1 值域由本段覆盖;R2 粒度守卫见 4b3。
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
            vs = val if isinstance(val, list) else [val]   # tags 是 list(系统分界线轴),其余闭集是标量
            for v in vs:
                if v not in _closed[k] and v != "*":
                    errs.append(f"[值域] {who}:labels.{k}={v!r} 不在 core/labels.yaml 登记(加值→改 labels.yaml)")
    for r in roles:
        _check_domain(r.get("labels"), f"role {r.get('name')}")
    for x in rres.load_resources(normalize=False).get("resources", []):
        _check_domain(x.get("labels"), f"resource {x.get('name')}")

    # 4b3. 粒度守卫(R2):boundary_only 轴(如 tags)的每个登记值必须是【系统边界】而非功能类。
    #      语义无法从字符串机判 → 强制人书面自证:labels.yaml 里该值那行须带 `# boundary: <归属|信任|生命周期> …`。
    #      功能类新词(perf/browser-automation/…)编不出边界理由=进不来,粒度不被稀释。
    for k, v in _dims.items():
        if not v.get("boundary_only"):
            continue
        for val in v.get("values", []):
            # 在原文里找该值的列表项行(`- <val>`),要求同行带 `# boundary:` 理由注释。
            pat = _re.compile(r"^\s*-\s*" + _re.escape(str(val)) + r"\b(.*)$", _re.M)
            m = pat.search(_lp_txt)
            if not m or "# boundary:" not in m.group(1):
                errs.append(f"[粒度] labels.{k}={val!r}:boundary_only 轴的值须在 labels.yaml 该行注明 "
                            f"`# boundary: <归属|信任|生命周期> — 理由`(证明它是系统边界,不是功能类)")

    # 4c. hand-fused kind 名 ↔ hand 标签一致(ADR 0045 结构不变式):个性化 kind 把 hand 编进名
    #     (cc-* / codex-*)→ 该资源 labels.hand 必须 == 前缀对应的手,不许 '*'(结构性杜绝 hand:'*' 漂移)。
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

    # 4d. 无 profile-less 持久资源(ADR 0048/E5):每个【资源(citizen)】必须被某 binding 给出(归属);
    #     ★声明即绑:只要被任一 binding/bind 的 give 引用即非孤儿——哪怕 selector 当前匹配 0 角色
    #     (如远程手桥 a-browser/a-cu/a-win → hand==codex,暂无 codex 角色,仍是"给 codex 手"的明确归属,非遗忘)。
    #     toolset/cli 已移出资源注册表(引擎原生工具面/底座二进制 gh/扫描器,按名直接调,非可分发资源)
    #     → kind 收敛后无 kind 级豁免:所有 citizen(skill/mcp/cc-plugin)必绑。
    SUBSTRATE_KINDS = set()
    bound_res = set()
    for r in roles:
        for k, names in rres.resolve_resources(r, roster).items():
            for n in names:
                bound_res.add((k, n))
    for b in roster.get("bindings", []) or []:          # 声明即绑:give 引用即归属(含匹配 0 角色的 binding)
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
        if is_shared_shelf(x):                          # tier-0 = 共享货架 → 豁免孤儿(ADR 0051)
            continue
        errs.append(f"[孤儿] resource {n}({k}):无任何 binding give 它 —— citizen 不得 profile-less"
                    f"(给某 profile,或宽 selector 给某手,或标 tier:0 共享货架;ADR 0048/0051)")

    # 4g. flat-kind 本体/impl 存在(flat-artifact-kinds §8):command 须有可移植本体 core/commands/<name>.md;
    #     hook 须有合法 intent + CC impl render/cc/hooks/<file>(声明↔本体一致,漂移即红)。
    _HOOK_INTENTS = {"session-start", "periodic-nudge", "post-turn", "pre-tool"}
    _cmd_dir = os.path.join(TEAM, "core", "commands")
    _cc_hooks_dir = os.path.join(TEAM, "materialize", "compile", "cc", "hooks")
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

    # 4e. provenance FK(ADR 0052):带 metadata.provenance.derived_from 的资源/角色,其值必须 ∈ 学习源注册表的 id。
    #     靶 = 两个注册表(ADR 0061 ⑥:reference 跟着消费者住):team/reference/sources.yaml(team 面)
    #     + context/reference/sources.yaml(records 承载面,文档模板源;ADR 0080 C2 从 idp-standards/ 迁入)。
    _src_path = os.path.join(TEAM, "reference", "sources.yaml")
    _src_ids = set()
    if os.path.isfile(_src_path):
        _src = yaml.safe_load(open(_src_path, encoding="utf-8")) or {}
        _src_ids = {s.get("id") for s in (_src.get("sources") or [])}
    _src_path2 = os.path.join(os.path.dirname(TEAM), "context", "reference", "sources.yaml")
    if os.path.isfile(_src_path2):
        _src2 = yaml.safe_load(open(_src_path2, encoding="utf-8")) or {}
        _src_ids |= {s.get("id") for s in (_src2.get("sources") or [])}

    def _check_prov(meta, who):
        df = ((meta or {}).get("provenance") or {}).get("derived_from")
        if df and df not in _src_ids:
            errs.append(f"[provenance] {who}:derived_from={df!r} 不在任何学习源注册表 "
                        f"(team/reference/sources.yaml · context/reference/sources.yaml)—— "
                        f"先注册学习源(ADR 0052 规则 4e;records 面扩靶 ADR 0061/0080)")

    for x in rres.load_resources().get("resources", []):
        _check_prov(x.get("metadata"), f"resource {x.get('name')}")
    for r in roles:
        _check_prov(r.get("metadata"), f"role {r.get('name')}")

    # 4f. 学习源 mined_for 面结构 + 派生闭合模式(ADR 0052 §入向学习四面):
    #     sources.yaml 每条 mined_for = 一个学习面 face(reference 学习按『产出落哪个平面』分流,
    #     = materialize/team-ops/eval 三正交轴入向投影 + core)。face ∈ 四枚举。
    #     ★派生不变式:face=resource ⇒ 数据面·自助闭环(可带 kinds);face=*-method ⇒ 代码面·只提案(不得带 kinds)。
    #     完成模式由 face 派生、不落库(无可漂移存储)→ 此处只守结构:过 schema + 合法 face + kinds 仅 resource 面。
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

    # 4g. 写作能力有人具备(ADR 0085 ⑧ —— 取代原「genres.yaml 文种默认 owner ↔ bind」)。
    #     文种已降为纯标签,不再钉死「谁写」:溢出是在某一步由某个 role 产生的,**谁溢出谁写**;
    #     `genres.yaml` 的 owner 字段随之删除,原检查失去输入。
    #     **不得只删不补** —— 换成方向相反、但护同一件事的不变式:
    #       原来防「声明的 owner 没绑技能」;现在防「有写作技能却没有任何角色会用」。
    #     无角色持有的 write-* skill = 该类文档实际上没人能写,和文种钉错人一样是断链。
    _known_sk = _known_skills()
    for sk in sorted(s for s in _known_sk if s.startswith("write-")):
        if not any(sk in (rres.resolve_resources(r, roster).get("skill") or []) for r in roles):
            errs.append(f"[doc-write] 写作 skill {sk} 没有任何 roster 角色绑定 —— "
                        f"该类文档没人能写(个体 bind 或组级 binding 补上;ADR 0085 ⑧)")

    # (原「tier:0 不得双装」规则已删除 —— tier:0 语义 = 【允许不绑(豁免 must-bind)】,但**不禁止**绑;
    #  双装是允许的特性,非错。ADR 0051 更正:tier:0 是许可(relaxes E5),不加禁止。)

    # 5. selector↔profile(.gen resources.json 与 resolve 一致)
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

        # Hermes 只是 Hand + Resident Provider，不再持有第二份 Card/DAG authority。
        # 这条放在生成物闸，新增 Hermes Role 时即使忘记改 policy 也会被拦住。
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

    # 6. Hand 归属:Hermes 是平级 Hand，不用 none 暗示“脑原生”。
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

    # 别铺平软门(原 capability-scope.flat_expose_max,ADR 0034 移到这里按 role 算):
    # 单角色暴露的 tool(mcp+toolset)过多 = 拖累推理,warn 非 fail。
    FLAT_CAP = 12
    for r in roles:
        res = rres.resolve_resources(r, roster)
        ntool = len(res["mcp"]) + len(res.get("toolset", []))
        if ntool > FLAT_CAP:
            warns.append(f"[别铺平] {r.get('name')} 暴露 {ntool} 个 tool(mcp+toolset)> 软上限 {FLAT_CAP}")

    # 9. 资源注册表(ADR 0036 底座对称):名字唯一 + give-select 可解析(对称绑定不悬空)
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
                    rres.select_resources(it["select"], reg)   # 解析+求值不抛 = selector 合法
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
