"""brain-mcp - team tools: OC's org layer, exposed to CC.

team/ is OC-brain knowledge about HOW you organize work — cross-project,
travels with you — who can do what (the roster). CC is a hand that
consumes this: before acting it asks "who should this go to" — it
doesn't own the answer.

Zone 0: reads the roster file only. No model call.

An older governance checklist was removed entirely as premature for a
1.0 that hadn't been run through yet — no more governance-check, hard
gates, or a sticky-block overlay on plan tools. The real gate is the
human in an interactive coding session plus that session's own native
permission system, uniform across every card source; a deterministic
gate gets added back once an autonomous execution tier is introduced.
Current security posture rests on structure instead — a hand has no
push, payment, or production credentials. This module now only carries
the roster discovery surface plus a read-only consult path answering
"who should this go to" and "is there a capability gap."

"""
import os
import re

import _repo

HERE = os.path.dirname(os.path.abspath(__file__))


def _repo_root():
    # after a reorganization this file sits deeper inside brain-mcp,
    # so it walks upward looking for the repo root containing both team/
    # and brain-mcp/, independent of how many levels deep it currently sits
    d = HERE
    while d != os.path.dirname(d):
        if os.path.isdir(os.path.join(d, "team")) and os.path.isdir(os.path.join(d, "brain-mcp")):
            return d
        d = os.path.dirname(d)
    return os.path.abspath(os.path.join(HERE, "..", "..", ".."))  # fallback


def _team_dir():
    return os.path.abspath(os.path.expanduser(
        os.environ.get("OC_TEAM_DIR", os.path.join(_repo_root(), "team"))))


def _api():
    """The shared materialize gate. Lazily loaded and cached; failure is
    caught by each caller's own try/except, never crashing. Adding the
    team directory to the path is enough to import the materialize API
    directly, rather than reaching deep into its internal model module."""
    import sys
    td = _team_dir()
    if td not in sys.path:
        sys.path.insert(0, td)
    from materialize import api
    return api


def _load_roster():
    import yaml
    path = os.path.join(_team_dir(), "core", "roster.yaml")
    try:
        with open(path, encoding="utf-8") as f:
            d = yaml.safe_load(f)
    except Exception:  # noqa: BLE001 — missing/invalid roster → empty, never crash
        return []
    if not isinstance(d, dict):
        return d or []
    roles = d.get("roles", []) or []
    # the roster's real storage format is v2 (labels/descriptor/bind),
    # derived here into a v1-shaped dict with every field resolved
    # (name/hand/project/tier/division/autonomy/description/skills/mcp/
    # plugins/toolsets), so every downstream consumer needs zero changes
    try:
        rres = _api().resolver
        return [rres.role_view(r, d) for r in roles if isinstance(r, dict) and r.get("name")]
    except Exception:  # noqa: BLE001 — an unavailable resolver falls
    # back to the old defaults-merge approach, for backward compatibility
    # with a v1-shaped roster
        defaults = d.get("defaults", {}) or {}
        if defaults:
            roles = [({**defaults, **r} if isinstance(r, dict) else r) for r in roles]
        return roles


def roster_query(role=None, capability=None, division=None, tier=None):
    """Query the roster (23 roles × 11 div). role=exact name → full record; else filter
    by capability (keyword over description/skills/toolsets) / division / tier; None = list all."""
    roles = _load_roster()
    if not roles:
        return {"error": "roster 读不到(team/roster.yaml 未挂载?设 OC_TEAM_DIR)"}
    if role:
        r = next((x for x in roles if x.get("name") == role), None)
        return r or {"error": f"unknown role {role}"}
    cap = (capability or "").lower()
    out = []
    for x in roles:
        if division and x.get("division") != division:
            continue
        if tier and x.get("tier") != tier:
            continue
        if cap:
            hay = " ".join([str(x.get("description", "")),
                            " ".join(x.get("skills", []) or []),
                            " ".join(x.get("toolsets", []) or [])]).lower()
            if cap not in hay:
                continue
        out.append({"name": x.get("name"), "division": x.get("division"),
                    "hand": x.get("hand"),
                    "description": x.get("description")})  # fully
                    # native: boundaries are written into description
                    # itself, including deliverables and out-of-scope notes
    return {"count": len(out), "roles": out}


def roster_role_names():
    """Just the role names from the roster (a plain accessor; routing/orchestration is Brain's)."""
    return [x.get("name") for x in _load_roster() if x.get("name")]


def project_roster(slug=None):
    """A project-scoped roster: global roles, with project unset or "*", plus
    roles belonging to this project exactly. A None slug returns the
    full set, falling back to everything with no project context rather
    than dropping anything.
    Used by the routing surface to expose only this project's roles to
    the team and work-planning commands — saving tokens and routing more
    precisely, and matching the same principle another provider follows
    when it only sees this project's installed profiles inside that
    project's own workspace.
    Note: the roster's own defaults treat an unset project as "*", so
    "*" must also count as global — an earlier version checked only for
    empty and mistakenly pruned every global role."""
    roles = _load_roster()
    if not slug:
        return roles
    return [r for r in roles
            if (r.get("project") or "*").strip() in ("", "*")  # a
            # global/shared role, defaulting to "*"
            or (r.get("project") or "").strip() == slug]        # a
            # role exclusive to this project


def scoped_roster(slug=None, scope=None):
    """Scope-filters the routing roster: first by project, then optionally
    narrowed by a scope selector. scope is a roster-v2 selector string,
    typically an org-tree subtree such as an engineering division —
    letting a hand doing development work route only within that
    subtree. Flat storage plus scoped routing is what keeps this
    scalable to 100+ profiles, since stuffing the full set into one
    routing prompt would eventually break.

    Purely on the OC side, never touching native behavior: OC's routing
    decision is already the cockpit model reading this roster and
    self-decomposing; another provider only executes a card against its
    already-fixed assignee and never re-routes. So this narrowing only
    ever happens against this read-only roster."""
    roles = project_roster(slug)
    if not scope:
        return roles
    try:
        rres = _api().resolver
        ast = rres.parse_selector(scope)
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"team_surface scope 非法 selector {scope!r}: {e}")
    out = []
    for r in roles:
        ctx = {"name": r.get("name"), "division": r.get("division"), "tier": r.get("tier"),
               "hand": r.get("hand"), "project": r.get("project")}
        if rres.selector_match(ast, ctx):
            out.append(r)
    return out


# common filler words, stripped so consult's relevance scoring isn't
# thrown off by words like "do," "help," "a," or "need"
_CONSULT_STOP = frozenset(
    "的 了 吗 和 与 或 一个 一下 帮 做 搞 弄 需要 想 要 谁 该 由 给 把 在 用 这 那 它 我 你 "
    "怎么 如何 是否 有没有 a an the to of for and or do does who can".split())


def _bigrams(text):
    """A character-level bigram set, keeping only bigrams containing CJK
    characters — CJK text has no whitespace tokenization, so bigram
    overlap approximates relevance instead. A pure-ASCII two-letter
    overlap is noise and left to the whole-word substring path instead,
    since a garbled whole word simply won't match anything in the roster."""
    s = re.sub(r"\s+", "", (text or "").lower())
    return {s[i:i + 2] for i in range(len(s) - 1)
            if any("一" <= c <= "鿿" for c in s[i:i + 2])}


def _consult_intent(question):
    """Remove the routing-question wrapper before matching role descriptions.

    MCP callers commonly send ``这个任务该派给谁:实际任务``. Scoring the prefix makes
    generic orchestrator/consult profiles outrank the role that owns the actual work.
    Only strip when the left side clearly asks for routing, so ordinary colons inside a
    task remain meaningful.
    """
    q = (question or "").strip()
    match = re.match(r"^(.*?)([:：])(.*)$", q)
    left, separator, right = match.groups() if match else (q, "", "")
    if separator and right.strip() and re.search(r"派给|哪个角色|谁来|谁做|profile|角色名", left, re.I):
        return right.strip()
    return q


def consult(question, max_roles=6):
    """Provides decision-support information, a Zone 0 read-only consult
    path: given one intent sentence, returns candidate roles ranked by
    roster relevance and a capability-gap hint (the old governance
    checklist behind that hint was removed). Read-only — never writes,
    never creates a card. To actually turn work into a card: you and the
    model decompose it together in an interactive session, then commit
    it. Pure file/rule matching with no model call — deterministic,
    testable offline; LLM-based ranking is an optional enhancement at
    the server layer above this. Matching combines tokenized whole-word
    substring hits, friendly to English and space-delimited text, with
    character-bigram overlap, friendly to unspaced CJK text."""
    q = (question or "").strip()
    if not q:
        return {"error": "empty question"}
    roster = _load_roster()
    if not roster:
        return {"error": "roster 读不到(team/roster.yaml 未挂载?设 OC_TEAM_DIR)"}
    intent = _consult_intent(q)
    qbi = _bigrams(intent)
    words = [w for w in re.split(r"[\s,，。、:：;；/()()]+", intent.lower())
             if len(w) >= 2 and w not in _CONSULT_STOP]
    scored = []
    for x in roster:
        name = x.get("name")
        if not name:
            continue
        # boundaries and responsibilities are folded into a single
        # description field, including deliverables and out-of-scope notes
        hay = " ".join([str(x.get("name", "")), str(x.get("description", "")),
                        " ".join(x.get("skills", []) or []),
                        " ".join(x.get("toolsets", []) or [])]).lower()
        word_hits = sum(1 for w in words if w in hay)
        bi_overlap = len(qbi & _bigrams(hay))
        score = word_hits * 3 + bi_overlap          # whole-word hits
        # weighted higher; bigram overlap as a fallback signal
        if score > 0:
            scored.append({"role": {"name": name, "division": x.get("division"),
                                    "hand": x.get("hand"),
                                    "description": x.get("description")},
                           "score": score})
    ranked = sorted(scored, key=lambda s: -s["score"])[:max_roles]
    recommended = [{**s["role"], "match_score": s["score"]} for s in ranked]
    return {
        "question": q,
        "recommended_roles": recommended,
        "gap": (None if recommended else
                "roster 里没有明显匹配的角色 —— 可能是能力缺口(super-team 蓝图待补)或换个说法再问"),
        "note": "只读决策信息(派给谁/有无缺口)。落卡=你+Opus 在 CC 拆好→team_commit。",
    }


# a unified capability projection plus executors (meaning seats — an
# earlier "multi-brain peer" framing was retired)

def _load_yaml(name):
    import yaml
    path = os.path.join(_team_dir(), name)
    try:
        with open(path, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except Exception:  # noqa: BLE001 — missing/invalid → empty, never crash
        return {}


def project_resource_candidates(project=None, hand="cc"):
    """Candidate installable resources for this project — skills, MCP
    servers, plugins, each with a description — for a team-consult
    surface to pick equipment from, returned through the brain so any
    hand can query it without depending on a local team directory.
    Candidates come from the single source-of-truth catalog, grouped by
    kind, filtered to resources whose project label is unset, "*", or
    this project, and whose hand label is unset, "*", or this hand. CLI
    tools and toolsets aren't a hand-side toggle, so they're excluded.
    A hand-side model picks the minimal subset based on the descriptions
    — read-only, never enabling anything itself."""
    try:
        res = (_api().resources() or {}).get("resources") or []
    except Exception:  # noqa: BLE001
        try:
            res = _repo.capability_api().resources(_repo_root())
        except Exception:  # noqa: BLE001
            res = []
    if not res:
        return {"error": "capability catalog 读不到(team/ 未挂载?设 OC_TEAM_DIR)"}
    out = {"skill": [], "mcp": [], "cc-plugin": []}
    for r in res:
        if not isinstance(r, dict):
            continue
        labels = r.get("labels") or {}
        kind = labels.get("kind")            # kind's source of truth is
        # always this label
        if kind not in out:
            continue
        if labels.get("project") not in (None, "*", project):
            continue
        if labels.get("hand") not in (None, "*", hand):
            continue
        out[kind].append({"name": r.get("name"), "does": (r.get("description") or "").strip()})
    return {"project": project or "*", "hand": hand,
            "counts": {k: len(v) for k, v in out.items()}, "candidates": out}


def _load_tools():
    # substrate symmetry: the tools registry is derived from the same
    # single-source-of-truth capability catalog, with an unchanged shape
    try:
        return {"tools": _api().resolver.tools_view()}
    except Exception:  # noqa: BLE001 — a failed derivation falls back
    # to empty, never crashing, the same semantics used elsewhere for
    # loading yaml
        return {}


def _load_engines():
    try:
        d = _api().hands()                                  # the hands
        # file moved into core/, read through the gate so its location
        # stays transparent to callers
    except Exception:  # noqa: BLE001 — never crashes, the same
    # semantics used elsewhere for loading yaml
        d = _load_yaml("core/hands.yaml") or _load_yaml("materialize/compile/hands.yaml")
    return d.get("hands", {}) if isinstance(d, dict) else {}


def _default_executor():
    """The default execution hand a role falls back to when it doesn't
    explicitly set one — the roster's own default hand label, currently
    a specific coding agent. No longer "pick the first active engine" —
    an alternate provider is an explicitly declared, peer-level hand,
    never an implicit fallback for "unset" or "no hand"; the default
    hand's source of truth is the roster's own defaults."""
    import yaml
    try:
        d = yaml.safe_load(open(os.path.join(_team_dir(), "core", "roster.yaml"), encoding="utf-8")) or {}
        h = ((d.get("defaults", {}) or {}).get("labels", {}) or {}).get("hand")
        if h:
            return h
    except Exception:  # noqa: BLE001
        pass
    return "claude-code"


def role_hand(role):
    """Maps a role to its real owning hand.

    An alternate provider is a hand exactly like any other, so it must
    be returned as itself, never smuggled through as None meaning "a
    Brain-native role." A historical hand:none declaration carries no
    runtime meaning anymore; if a stale fixture still has it, this fails
    closed as unroutable rather than guessing.
    """
    r = next((x for x in _load_roster() if x.get("name") == role), None)
    if not r:
        return None
    h = r.get("hand")
    if not h or h == "none":
        return None
    return h


<<<<<<< HEAD
def external_executor(role):
    """Maps a role to the hand that needs external pulling, if any.

    That provider is explicitly started as a resident run by a gateway,
    scheduler, or external event, never pulling a card through the work
    surface itself — which is exactly why this particular execution-
    plane selector returns None for it. This reflects a lifecycle
    difference only, never a difference in identity or business
    authority.
=======
def role_placements(role):
    """Role 的有序执行放置：原生 ``labels.hand`` + 显式 fallback。

    原生层只从硬轴派生，避免在 ``execution`` 里复制第二份 truth。未知 Role、
    陈旧 Hand 或非法重复由 Team validator 拦；运行期仍做去重并 fail closed。
>>>>>>> origin/master
    """
    r = next((x for x in _load_roster() if x.get("name") == role), None)
    if not r:
        return []
    native = role_hand(role)
    if not native:
        return []
    execution = r.get("execution") if isinstance(r.get("execution"), dict) else {}
    ordered = [native]
    for hand in execution.get("fallback_hands") or []:
        value = str(hand or "").strip()
        if value and value not in ordered:
            ordered.append(value)
    return [
        {"hand": hand, "kind": "native" if index == 0 else "fallback",
         "priority": index}
        for index, hand in enumerate(ordered)
    ]


def external_executor(role):
    """Compatibility name for the Role's native Runner executor.

    Hermes now consumes the same Brain pull/lease plane as CC/Codex.  Resident
    lifecycle only produces work; it no longer excludes Hermes Roles here.
    """
    return role_hand(role)


def roles_for_hand(hand):
    """role names whose effective `role_hand` equals hand.

    A pure ownership query; whether external pulling is needed is
    answered separately by the external-executor function above.
    """
    return [x.get("name") for x in _load_roster()
            if x.get("name") and role_hand(x.get("name")) == hand]


def team_manifest():
    """A discovery surface: projects the whole team into a machine-readable
    manifest, derived rather than hand-written. A downstream tool
    discovers what's available on connection: which roles, which
    executors (meaning seats — where a role's hand lands), which tools
    reachable through invoke/MCP, and governance. Source of truth is the
    roster plus engines plus tools.
    Note: an earlier framing where "executor" meant a peer-level agent
    autonomously pulling cards via MCP, or an external agent-to-agent
    peer, was retired along with a prior direction shift — the real
    execution-layer truth is a human driving a hand through a bridge.
    An executor here means only a seat, never an autonomous peer."""
    roles = _load_roster()
    th = _load_tools()
    engines = _load_engines()
    executors = [{"name": k, "kind": "hand",  # the field is still
    # named executors for compatibility; its values are real hands,
    # implying nothing about a dispatcher or bridge
                  "status": (e or {}).get("status"), "binary": (e or {}).get("binary"),
                  "routing": (e or {}).get("routing")}
                 for k, e in (engines or {}).items()]
    tools = [{"name": k, "kind": v.get("kind"),
                  "transport": v.get("transport"), "description": v.get("description")}
                 for k, v in (th.get("tools") or {}).items()]
    return {
        "super_team": {
            "roles": len(roles),
            "divisions": sorted({r.get("division") for r in roles if r.get("division")}),
            "default_executor": _default_executor(),
        },
        "roles": [{"name": r.get("name"), "division": r.get("division"),
                   "autonomy": r.get("autonomy"), "hand": r.get("hand"),
                   "description": r.get("description")} for r in roles],
        "executors": executors,                              # kept for
        # discovery-surface compatibility: really a list of hands
        "tools": tools,                              # invoke:tool · MCP/CLI
        # the old governance checklist was retired and is no longer a
        # manifest field
        "acquire_via": "MCP:roster_query / team_manifest / memory_* / "
                       "kanban_* / my_work / report",
        "note": "派生投影(ADR 0007 ②);真相源 = team/core/{roster,hands,catalog}.yaml",
    }
