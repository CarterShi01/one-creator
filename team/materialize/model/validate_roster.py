#!/usr/bin/env python3
"""validate_roster.py — team roster v2 的 as-code 一致性闸(ADR 0034 Phase 4)。

把"声明↔现实一致即编译失败"写成可跑的不变式(创始人反复踩的漂移类 bug → CI 拦死)。
漂移即非零退出。CI(.github/workflows/team-roster-validate.yml)在改 roster/scripts 时跑。

不变式:
  1. schema      —— roster.yaml 过 roster.schema.json
  2. selector 键 —— 每条 binding/inline 的 selector 只引用 axes ∪ 已用标签键 ∪ name
  3. 资源存在    —— give 的 skill ∈ skills/+capdesc · mcp ∈ resources.yaml(无悬空引用)
  4. card↔string 同源 —— 二者都从同一 role.description 派生(不可能两份真相)
  4b. 硬轴显式 —— axes 里每个硬轴(hand/project)必须在每个 role/resource 的 labels 显式出现,不许继承(ADR 0045 防漂移)
  4c. hand-fused kind —— 个性化 kind 名带 hand 前缀(cc-/codex-)→ 该资源 labels.hand 必须==前缀对应手,不许 '*'(ADR 0045 结构不变式)
  4e. provenance FK —— 资源/角色的 metadata.provenance.derived_from ∈ 学习源注册表 id(ADR 0052;
                  双靶:team/reference + idp-standards/records/reference 两个 sources.yaml,ADR 0061 ⑥)
  4f. 学习源面 —— sources.yaml mined_for = 四面(resource/team-ops-method/materialize-method/eval-method):
                  过 sources.schema.json + kinds 仅 resource 面(数据面·自助闭环 vs 机制面·只提案,派生不变式,ADR 0052)
  4g. 文档 owner↔bind —— genres.yaml 文种默认 owner 角色必须绑对应 write-* skill(声明↔绑定漂移即红,ADR 0061 ⑤)
  5. selector↔profile —— resolve_resources(role) == .gen 的 resources.json(若已生成)
  6. handoff↔hand —— handoff 集 == {role | labels.hand != none}
  7. Agent Card  —— 每张 card 具 A2A 必填(name/description/skills:list)
  8. routes 路由 scope —— 声明 routes=<selector> 的角色:selector 合法 + 去自己后非空 + 路由图无环
                          (喂 hermes-patch 0002:native decompose 只在该子树里路由)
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
    return set(rres.tools_view())   # ADR 0036:派生自 resources.yaml(取代 tools.yaml)


def main():
    roster = rres.load_roster(os.path.join(TEAM, "core", "roster.yaml"))
    roles = roster.get("roles", [])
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
        rschema = json.load(open(os.path.join(TEAM, "core", "resources.schema.json"), encoding="utf-8"))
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

    # 3b. Task Plane Agent identity/capability 同源:运行时只消费 materialize.api.agents(),
    #     validator 直接调用同一公共门,不复制 capability/delegate 闭集逻辑。
    try:
        if TEAM not in sys.path:
            sys.path.insert(0, TEAM)
        from materialize import api as team_api
        agent_directory = team_api.agents()
        for required in ("agent://hermes", "agent://claude-code", "agent://codex"):
            if required not in agent_directory:
                errs.append(f"[Task Agent] 公共 Agent directory 缺 {required}")
        for ref, descriptor in agent_directory.items():
            capabilities = set(descriptor.get("task_capabilities") or [])
            if "task:delegate" in capabilities and not descriptor.get("delegate_agent_refs"):
                errs.append(f"[Task Agent] {ref} 有 task:delegate 但 allow-list 为空")
    except Exception as e:
        errs.append(f"[Task Agent] hands.yaml Task capability 声明无效:{e}")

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
        if x.get("labels", {}).get("tier") == 0:        # tier-0 = 共享货架(装手全局、非某角色公民)→ 豁免孤儿(ADR 0051)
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
    #     + idp-standards/records/reference/sources.yaml(records 标准面,文档模板源)。
    _src_path = os.path.join(TEAM, "reference", "sources.yaml")
    _src_ids = set()
    if os.path.isfile(_src_path):
        _src = yaml.safe_load(open(_src_path, encoding="utf-8")) or {}
        _src_ids = {s.get("id") for s in (_src.get("sources") or [])}
    _src_path2 = os.path.join(os.path.dirname(TEAM), "idp-standards", "records", "reference", "sources.yaml")
    if os.path.isfile(_src_path2):
        _src2 = yaml.safe_load(open(_src_path2, encoding="utf-8")) or {}
        _src_ids |= {s.get("id") for s in (_src2.get("sources") or [])}

    def _check_prov(meta, who):
        df = ((meta or {}).get("provenance") or {}).get("derived_from")
        if df and df not in _src_ids:
            errs.append(f"[provenance] {who}:derived_from={df!r} 不在任何学习源注册表 "
                        f"(team/reference/sources.yaml · idp-standards/records/reference/sources.yaml)—— "
                        f"先注册学习源(ADR 0052 规则 4e;records 面扩靶 ADR 0061)")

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

    # 4g. 文档 owner↔bind 一致(ADR 0061 ⑤):genres.yaml 每个文种的默认 owner 角色,若存在对应
    #     write-* skill(特例映射 product→write-prd / design→write-design-doc / adr→write-adr-from-decision,
    #     其余 write-<genre>),则该角色必须真的绑到它(个体 bind 或组级 binding,经 resolve 判定)。
    #     声明(genres 默认 owner)↔ 绑定(roster)漂移即红;无对应 skill 的文种(research/runbook/reference)不约束。
    _genres_path = os.path.join(os.path.dirname(TEAM), "idp-standards", "records", "genres.yaml")
    if os.path.isfile(_genres_path):
        _gen = yaml.safe_load(open(_genres_path, encoding="utf-8")) or {}
        _gskill = {"product": "write-prd", "design": "write-design-doc", "adr": "write-adr-from-decision"}
        _known_sk = _known_skills()
        _by_name = {r.get("name"): r for r in roles}
        for g in (_gen.get("genres") or []):
            genre, owner = g.get("genre"), g.get("owner")
            sk = _gskill.get(genre, f"write-{genre}")
            if sk not in _known_sk:
                continue   # 该文种尚无写作 skill → 不约束(摩擦驱动,skill 出生后自动生效)
            role = _by_name.get(owner)
            if role is None:
                errs.append(f"[doc-owner] genres.yaml 文种 {genre} 的默认 owner '{owner}' 不是 roster 角色(ADR 0061 4g)")
                continue
            if sk not in (rres.resolve_resources(role, roster).get("skill") or []):
                errs.append(f"[doc-owner] 文种 {genre} 默认 owner={owner} 未绑 {sk} "
                            f"(genres 声明↔roster 绑定漂移;个体 bind 或组级 binding 补上,ADR 0061 4g)")

    # (原「tier:0 不得双装」规则已删除 —— tier:0 语义 = 【允许不绑(豁免 must-bind)】,但**不禁止**绑;
    #  双装是允许的特性,非错。ADR 0051 更正:tier:0 是许可(relaxes E5),不加禁止。)

    # 5. selector↔profile(.gen resources.json 与 resolve 一致)
    if "--regen" in sys.argv:
        subprocess.run([sys.executable, os.path.join(TEAM, "materialize", "compile", "hermes", "gen-profiles.py")],
                       capture_output=True, text=True)
    for r in roles:
        n = r.get("name")
        rj = os.path.join(GEN, "profiles", n, "resources.json")
        if os.path.isfile(rj):
            got = json.load(open(rj, encoding="utf-8"))
            want = rres.resolve_resources(r, roster)
            for kind in ("skills", "mcp", "plugins", "toolsets"):
                gk = {"skills": "skill", "mcp": "mcp", "plugins": "cc-plugin", "toolsets": "toolset"}[kind]
                if sorted(got.get(kind, [])) != want.get(gk, []):
                    errs.append(f"[漂移] {n}.{kind}:resources.json={got.get(kind)} != resolve={want[gk]}(跑 gen-profiles)")

    # 6. handoff↔hand
    defaults = roster.get("defaults", {}) or {}
    handoff = {r["name"] for r in roles if rres.effective_labels(r, defaults).get("hand") != "hermes"}
    expect = {r["name"] for r in roles if rres.role_view(r, roster)["hand"] != "hermes"}
    if handoff != expect:
        errs.append(f"[handoff] 集合不一致:{handoff ^ expect}")

    # 8. routes(路由 scope,hermes-patch 0002):selector 合法 + 解析非空(去自己后)+ 无路由环。
    #    组织树某节点声明 routes=<selector> → 它的 native decompose 只在该子树里路由;
    #    环(A 路由含 B、B 路由含 A)= 自动多层时会递归爆炸,as-code 期拦死。
    role_names = {r.get("name") for r in roles}
    routing = {}  # role -> set(它能路由到的角色名)
    for r in roles:
        sel = (r.get("routes") or "").strip()
        if not sel:
            continue
        n = r.get("name")
        try:
            ast = rres.parse_selector(sel)
        except Exception as e:
            errs.append(f"[routes] {n}.routes {sel!r} 解析失败:{e}"); continue
        bad = rres.selector_keys(ast) - allowed_keys
        if bad:
            errs.append(f"[routes] {n}.routes {sel!r} 引用未知键 {sorted(bad)}")
        scope = {x for x in rres.roles_matching(roster, sel) if x != n}
        if not scope:
            errs.append(f"[routes] {n}.routes {sel!r} 去掉自己后匹配为空(scope 写不出来,八成写错)")
        routing[n] = scope & role_names
    # 环检测(DFS):路由图里有环 = 配置事故
    WHITE, GREY, BLACK = 0, 1, 2
    color = {}
    def _dfs(u, stack):
        color[u] = GREY
        for v in routing.get(u, ()):  # 只有声明了 routes 的节点才有出边
            if color.get(v, WHITE) == GREY:
                errs.append(f"[routes] 检测到路由环:{' → '.join(stack + [v])}(会致递归爆炸)"); return
            if color.get(v, WHITE) == WHITE and v in routing:
                _dfs(v, stack + [v])
        color[u] = BLACK
    for u in routing:
        if color.get(u, WHITE) == WHITE:
            _dfs(u, [u])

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
            errs.append(f"[资源] resources.yaml 重名:{nm}")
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
    print(f"✓ PASS:schema · selector 键 · 资源存在 · card↔string 同源 · flat-kind 本体/impl · selector↔profile · handoff↔hand · A2A 全过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
