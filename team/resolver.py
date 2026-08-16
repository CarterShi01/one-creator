#!/usr/bin/env python3
"""Pure resolver for the Team business model.

Pure functions, invisible at runtime (Hermes only ever sees the expanded flat
profile). Three jobs:
  1. selector evaluation — key op value, and/or/not, `*`; nearest-wins by specificity
  2. resource binding — defaults ⊕ role.labels → effective labels → group bindings
     plus individual bind → a flattened resource list
  3. A2A-native dual rendering — one descriptor produces both the Hermes
     description string and the A2A Agent Card, from the same source so they cannot
     drift

Scoping by project or role is a special case of a selector (`project==X` /
`name==role`), not a separate mechanism.

CLI:
  python3 roster_resolver.py --selftest [<roster.yaml>]
  python3 roster_resolver.py --resolve <role> [<roster.yaml>]
"""
import json
import os
import re
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = HERE
REPO = os.path.dirname(TEAM)
if REPO not in sys.path:
    sys.path.insert(0, REPO)
try:
    from . import catalog_api as resource_catalog_api
except ImportError:  # direct ``python3 team/resolver.py`` execution
    import catalog_api as resource_catalog_api  # type: ignore
EXAMPLE = os.path.join(TEAM, "core", "roster.example.yaml")
LEGACY_RESOURCES = os.path.join(TEAM, "core", "resources.yaml")
CAPABILITY_CATALOG = os.path.join(TEAM, "core", "catalog.yaml")
RESOURCES = CAPABILITY_CATALOG   # Team's business resource catalog

RESOURCE_KINDS = ("skill", "mcp", "cc-plugin")


# ─────────────────────────────── Selector ───────────────────────────────
# Grammar (team-meta-model §3):
#   expr := or_expr ;  or := and (("or") and)* ;  and := not (("and") not)*
#   not  := "not" not | atom ;  atom := "(" expr ")" | "*" | key op value
#   op   := "==" | "!=" | "in" | "~" ;  value := bareword | "[" list "]"
#   "~" matches a subtree: the value is a path to a node in the org tree (slash
#         separated), and it matches that node plus all its descendants. There are
#         no parent pointers — the tree lives in the label namespace, so selecting a
#         node means writing a selector.
_TOKEN = re.compile(r"\s*(==|!=|~|\(|\)|\[|\]|,|\*|[A-Za-z0-9_./-]+)")
_KEYWORDS = {"and", "or", "not", "in"}


def _tokenize(s):
    toks, i = [], 0
    while i < len(s):
        m = _TOKEN.match(s, i)
        if not m:
            raise ValueError(f"selector 语法错(位置 {i}):{s!r}")
        i = m.end()
        toks.append(m.group(1))
    return toks


def parse_selector(expr):
    """expr(str) → an AST tuple. Nodes:
    ('all',) | ('cmp', key, op, value|list) | ('not', n) | ('and', a, b) | ('or', a, b)"""
    toks = _tokenize(expr)
    pos = [0]

    def peek():
        return toks[pos[0]] if pos[0] < len(toks) else None

    def eat(t=None):
        cur = peek()
        if cur is None or (t is not None and cur != t):
            raise ValueError(f"selector 解析错:期望 {t!r} 得到 {cur!r} in {expr!r}")
        pos[0] += 1
        return cur

    def p_or():
        node = p_and()
        while peek() == "or":
            eat("or")
            node = ("or", node, p_and())
        return node

    def p_and():
        node = p_not()
        while peek() == "and":
            eat("and")
            node = ("and", node, p_not())
        return node

    def p_not():
        if peek() == "not":
            eat("not")
            return ("not", p_not())
        return p_atom()

    def p_atom():
        cur = peek()
        if cur == "(":
            eat("(")
            node = p_or()
            eat(")")
            return node
        if cur == "*":
            eat("*")
            return ("all",)
        # comparison: key op value
        key = eat()
        if key in _KEYWORDS or key in ("(", ")", "[", "]", ","):
            raise ValueError(f"selector:期望 key,得到 {key!r} in {expr!r}")
        op = eat()
        if op == "in":
            eat("[")
            vals = []
            if peek() != "]":
                vals.append(eat())
                while peek() == ",":
                    eat(",")
                    vals.append(eat())
            eat("]")
            return ("cmp", key, "in", vals)
        if op not in ("==", "!=", "~"):
            raise ValueError(f"selector:未知运算符 {op!r} in {expr!r}")
        return ("cmp", key, op, eat())

    node = p_or()
    if pos[0] != len(toks):
        raise ValueError(f"selector 多余 token:{toks[pos[0]:]} in {expr!r}")
    return node


def selector_match(ast, ctx):
    """ctx is the profile's {name} plus its effective labels, including the hard axes."""
    tag = ast[0]
    if tag == "all":
        return True
    if tag == "cmp":
        _, key, op, val = ast
        got = ctx.get(key)
        if op == "==":
            return got == val
        if op == "!=":
            return got != val
        if op == "in":
            return got in val
        if op == "~":
            # Subtree: `got` is the `val` node itself or a descendant (slash
            # separated). Segment boundaries must align, so 'engineeringX' is not a
            # descendant of 'engineering'.
            if got is None:
                return False
            base = (val[:-2] if val.endswith("/*") else val).rstrip("/")
            return got == base or got.startswith(base + "/")
    if tag == "not":
        return not selector_match(ast[1], ctx)
    if tag == "and":
        return selector_match(ast[1], ctx) and selector_match(ast[2], ctx)
    if tag == "or":
        return selector_match(ast[1], ctx) or selector_match(ast[2], ctx)
    raise ValueError(f"未知 AST 节点 {ast!r}")


def selector_keys(ast):
    """Which keys this selector constrains, for the specificity ranking."""
    tag = ast[0]
    if tag == "all":
        return set()
    if tag == "cmp":
        return {ast[1]}
    if tag == "not":
        return selector_keys(ast[1])
    if tag in ("and", "or"):
        return selector_keys(ast[1]) | selector_keys(ast[2])
    return set()


def _specificity(keys):
    """Nearest-wins ordering: name-level highest, then the number of constrained keys.
    Returns a comparable tuple."""
    return (1 if "name" in keys else 0, len(keys))


def _cmps(ast):
    """Collect every ('cmp', key, op, val) node in the AST."""
    tag = ast[0]
    if tag == "cmp":
        return [ast]
    if tag == "not":
        return _cmps(ast[1])
    if tag in ("and", "or"):
        return _cmps(ast[1]) + _cmps(ast[2])
    return []


def _spec(ast):
    """Nearest-wins sort key: (name-level, constraint count, precision). Precision:
    `==`/`in` are exact and beat the `~` subtree match, and under the same operator
    a deeper path is more specific. An individual bind is put on top by the caller."""
    cmps = _cmps(ast)
    name_lvl = 1 if any(c[1] == "name" for c in cmps) else 0
    score = 0
    for _, _key, op, val in cmps:
        depth = str(val).count("/") if isinstance(val, str) else 0
        score += (10 + depth) if op in ("==", "in") else (1 + depth) if op == "~" else 5
    return (name_lvl, len(cmps), score)


# ─────────────────────── Labels and resource resolution ─────────────────
def effective_labels(role, defaults):
    """defaults.labels ⊕ role.labels; the role wins on a shared key."""
    out = dict((defaults.get("labels") or {}))
    out.update(role.get("labels") or {})
    out.setdefault("project", "*")
    return out


_REG_CACHE = None


def resource_catalog_path():
    """The capability catalog path: `team/core/catalog.yaml`."""
    return str(resource_catalog_api.catalog_path(REPO))


def resource_schema_path():
    return str(resource_catalog_api.schema_path(REPO))


def _registry():
    """The resource registry, cached at module level; static within one run."""
    global _REG_CACHE
    if _REG_CACHE is None:
        _REG_CACHE = load_resources()
    return _REG_CACHE


def _as_refs(give, registry=None):
    """`give` may be a single resourceRef, a list, or `{select: <resource selector>}`.

    The last is symmetric binding: at generation time it expands against the
    resource registry into literal refs. Expansion stops at generation time, so
    runtime only ever sees the flattened result and the projection gains no
    dimension. cli resources (shared-state binaries) never enter a role's resource
    surface."""
    items = give if isinstance(give, list) else [give]
    refs = []
    for it in items:
        if isinstance(it, dict) and "select" in it:
            for r in select_resources(it["select"], registry):
                if r.get("kind") in RESOURCE_KINDS:
                    refs.append((r["kind"], r["name"]))
            continue
        for kind in RESOURCE_KINDS:
            if kind in it:
                refs.append((kind, it[kind]))
    return refs


def resolve_resources(role, roster, registry=None):
    """Resolve one role's flattened resource list.

    Applied in ascending specificity (group bindings, then the individual bind),
    with `remove` following nearest-wins. `give` accepts a literal ref or
    `{select: <resource selector>}` (symmetric binding, expanded at generation
    time). Returns {kind: sorted([name, ...])}."""
    defaults = roster.get("defaults", {}) or {}
    reg = registry if registry is not None else _registry()
    ctx = dict(effective_labels(role, defaults))
    ctx["name"] = role.get("name")

    # collect (specificity, remove, refs)
    applies = []
    for b in roster.get("bindings", []) or []:
        ast = parse_selector(b["select"])
        if selector_match(ast, ctx):
            applies.append((_spec(ast), bool(b.get("remove")), _as_refs(b["give"], reg)))
    # an individual bind is name-level sugar: highest specificity, on top of group bindings
    for it in role.get("bind", []) or []:
        applies.append(((1, 99, 9999), False, _as_refs(it, reg)))

    applies.sort(key=lambda x: x[0])  # ascending specificity: the specific applies last
    have = set()  # (kind, name)
    for _, remove, refs in applies:
        if remove:
            have -= set(refs)
        else:
            have |= set(refs)

    out = {k: [] for k in RESOURCE_KINDS}
    for kind, name in have:
        out[kind].append(name)
    return {k: sorted(v) for k, v in out.items()}


# ── agentgateway on the hands' data path (per-profile routes) ──
# For an http leaf on this list, the hand-side URL is rewritten to a gateway route
# instead of connecting to the upstream directly. Consumers are Team's public
# resolver and the gateway route compiler; Agent runtime installation consumes
# the compiled Agent Profile release instead.
# Rollout discipline: before adding a name, curl a baseline comparison — direct vs
# through-gateway tools/list, narrowed per the declaration where an allow-list
# exists.
# HOST/PORT share their source with gen-gateway-config.build_config, held by an
# assertion in the gateway compiler selftest.
GATEWAY_ROUTED = {"lark", "playwright", "dify-canary", "context7"}
GATEWAY_HOST = "agentgateway"   # the docker service name, resolvable from the containers on that network
GATEWAY_PORT = 3000


def gateway_route_path(role, leaf=None, n_http=1):
    """Naming discipline: a gateway route always has exactly one target. Several targets
    on one route make agentgateway prefix every tool name with `<target>_`, which
    drifts the tool keys and breaks the squad gate, the allow-lists and every
    telemetry key.

    So a profile with one http leaf gets `/<profile>`, keeping existing live
    consumers working, and two or more get per-leaf `/<profile>/<leaf>` routes,
    each still single-target.

    n_http is that profile's bound http leaf count; all three generators compute it
    from the same resolve, so they cannot disagree."""
    return f"/{role}" if n_http <= 1 else f"/{role}/{leaf}"


def gateway_url(role, leaf=None, n_http=1):
    """The gateway endpoint through which one profile consumes one http leaf."""
    return f"http://{GATEWAY_HOST}:{GATEWAY_PORT}{gateway_route_path(role, leaf, n_http)}/mcp"


def resolve_mcp_allow(role, roster):
    """{mcp_name: allow_globs|None} — the tool allow-list for each mcp a role binds.

    None means every tool (no allow, or one containing '*'); [] means none;
    [globs] means only matches. Several bindings for one mcp union together, and
    any allow-all wins.

    Resolved on the side rather than through the main `resolve_resources` contract,
    so no consumer ripples; only the gateway's mcpAuthorization and the CC
    projection read it."""
    defaults = roster.get("defaults", {}) or {}
    ctx = dict(effective_labels(role, defaults))
    ctx["name"] = role.get("name")
    acc = {}  # name -> set(globs) | None (allow all)

    def consume(give):
        for it in (give if isinstance(give, list) else [give]):
            if not isinstance(it, dict) or "mcp" not in it:
                continue
            name = it["mcp"]
            if acc.get(name, False) is None:    # already allow-all: locked
                continue
            allow = it.get("allow")
            if allow is None or "*" in allow:
                acc[name] = None
            else:
                acc[name] = (acc.get(name) or set()) | set(allow)

    for b in roster.get("bindings", []) or []:
        if selector_match(parse_selector(b["select"]), ctx):
            consume(b["give"])
    for it in role.get("bind", []) or []:
        consume(it)
    return {k: (None if v is None else sorted(v)) for k, v in acc.items()}


# ────────────────────────── A2A dual renderer ───────────────────────────
def render_hermes_description(description):
    """role.description → the routing string, which is the description itself, already
    carrying the delivers/does-not boundaries. The A2A AgentCard.description shares
    that same source."""
    return (description or "").strip()


def render_agent_card(role_name, description, skills=None, labels=None, url=None,
                      capabilities=None, securitySchemes=None):
    """role.description plus derived skills → an A2A AgentCard (name/description/skills),
    the outward truth about capability. skills are derived by the caller from
    bind ⋈ resources rather than stored in the roster."""
    card = {
        "name": role_name,
        "description": (description or "").strip(),
        "version": "0.1.0",
        "skills": skills or [],
    }
    if url:
        card["url"] = url
    if capabilities:
        card["capabilities"] = capabilities
    if securitySchemes:
        card["securitySchemes"] = securitySchemes
    return card


# ─────────────────────────────── IO ───────────────────────────────
def role_view(role, roster):
    """A v1-shaped compatibility view for read-only consumers, derived from v2: labels
    become hand/project/tier/division/autonomy, resolve becomes
    skills/mcp/plugins/toolsets, and the descriptor's summary becomes description.
    It keeps those consumers from each parsing the roster structure themselves."""
    defaults = roster.get("defaults", {}) or {}
    labels = effective_labels(role, defaults)
    res = resolve_resources(role, roster)
    execution = role.get("execution") if isinstance(role.get("execution"), dict) else {}
    return {
        "name": role.get("name"),
        "hand": labels.get("hand"),
        "project": labels.get("project"),
        "division": labels.get("division"),
        "model": role.get("model") or defaults.get("model"),
        "description": (role.get("description") or "").strip(),
        "execution": {
            "fallback_hands": list(execution.get("fallback_hands") or []),
        },
        "skills": res["skill"],
        "mcp": res["mcp"],
        # Keep connector selection and connector leaf grants separate.  ``mcp``
        # answers which logical connectors belong to the role; ``mcp_grants``
        # answers which named operations may be disclosed for connectors that
        # declared an allow-list.  ``None`` deliberately means the connector is
        # unfiltered, not an empty operation set.
        "mcp_grants": resolve_mcp_allow(role, roster),
        "plugins": res["cc-plugin"],
        "toolsets": res.get("toolset", []),   # toolset is no longer a resource kind; kept empty for v1 compatibility
        "is_orchestrator": "kanban-orchestrator" in res["skill"],   # being able to decompose is the capability
    }


def load_roster(path=None):
    return yaml.safe_load(open(path or EXAMPLE, encoding="utf-8")) or {}


def role_by_name(roster, name):
    for r in roster.get("roles", []):
        if r.get("name") == name:
            return r
    raise KeyError(name)


def project_resources(roster, project=None, role=None):
    """Project scope: the union of {skills, tools} installable under this project — the
    union of resources every role belonging to it resolves to. Belonging means the
    role's effective project label is None (undeclared), '*' (global), or equal to
    the project. With `role` given, only that role counts.

    Equipment recommendations and the projector's manifest both go through here;
    the roster selector is the single source of truth.
    """
    defaults = roster.get("defaults", {}) or {}
    skills, mcps = set(), set()
    for r in roster.get("roles", []):
        if not isinstance(r, dict) or not r.get("name"):
            continue
        if role and r["name"] != role:
            continue
        if project is not None:
            rp = effective_labels(r, defaults).get("project")
            if rp not in (None, "*", project):
                continue
        res = resolve_resources(r, roster)
        skills.update(res.get("skill") or [])
        mcps.update(res.get("mcp") or [])
    return {"skills": sorted(skills), "tools": sorted(mcps)}


def roles_matching(roster, select):
    """The names of roles matching a selector, for routing scope: the members of a
    subtree under one org-tree node. Same source as scope_resources — both filter
    roles by selector_match — but returns names rather than a resource union."""
    defaults = roster.get("defaults", {}) or {}
    ast = parse_selector(select)
    out = []
    for r in roster.get("roles", []):
        if not isinstance(r, dict) or not r.get("name"):
            continue
        ctx = dict(effective_labels(r, defaults))
        ctx["name"] = r["name"]
        if selector_match(ast, ctx):
            out.append(r["name"])
    return out


def scope_resources(roster, select="*", role=None):
    """Org-tree scope: the resource union over every role matching `select` →
    {skills, tools, plugins}.

    This is how "select an org-tree node and load that node's and its descendants'
    resources" lands: the tree lives in labels, so selecting a node means writing a
    selector.

      scope_resources(roster, "division ~ engineering")            # the whole subtree
      scope_resources(roster, "division ~ engineering/backend")    # one sub-department
      scope_resources(roster, "tier == core and hand != none")     # any combination

    `project_resources` is its special case on the project axis, kept separate
    because project's None/'*' wildcard semantics differ slightly. With `role`
    given, only that role counts.
    """
    defaults = roster.get("defaults", {}) or {}
    ast = parse_selector(select)
    acc = {"skills": set(), "tools": set(), "plugins": set()}
    for r in roster.get("roles", []):
        if not isinstance(r, dict) or not r.get("name"):
            continue
        if role and r["name"] != role:
            continue
        ctx = dict(effective_labels(r, defaults))
        ctx["name"] = r["name"]
        if not selector_match(ast, ctx):
            continue
        res = resolve_resources(r, roster)
        acc["skills"].update(res.get("skill") or [])
        acc["tools"].update(res.get("mcp") or [])
        acc["plugins"].update(res.get("cc-plugin") or [])
    return {k: sorted(v) for k, v in acc.items()}


# ─── Capability catalog: resources carry labels too, so one selector selects both ───
def load_resources(path=None, normalize=True):
    """The unified capability catalog (canonical: team/core/catalog.yaml).

    Shape: {resources:[{name,labels:{kind,...},description,...}]}.

    With normalize=True, two things are hoisted for runtime convenience — the file
    and schema truth stays nested:
      1. the source of kind is labels.kind, hoisted to r['kind']
      2. the kind-exclusive payload block (one `<kind>` block per kind) has its
         fields hoisted to the top level, so existing consumers keep reading
         r['transport'] / r['intent'] unchanged

    normalize=False returns the raw nested structure, for schema validation."""
    p = path or resource_catalog_path()
    reg = (yaml.safe_load(open(p, encoding="utf-8")) or {}) if os.path.isfile(p) else {}
    if not normalize:
        return reg                                 # raw nested structure, for schema validation
    for r in reg.get("resources", []) or []:
        if isinstance(r, dict):
            lab = r.get("labels") or {}
            kind = lab.get("kind")
            if kind:
                r["kind"] = kind                   # hoist 1: labels.kind → r['kind']
                blk = r.get(kind)                  # hoist 2: the <kind> block's payload → top level
                if isinstance(blk, dict):
                    for k, v in blk.items():
                        r.setdefault(k, v)         # setdefault: never overwrite an existing top-level key
    return reg


def _resource_ctx(r):
    """A resource's selector context: labels plus {name, kind}. The same shape as a
    role's ctx, so the same selector_match applies."""
    ctx = dict(r.get("labels") or {})
    ctx["name"] = r.get("name")
    ctx["kind"] = r.get("kind")
    ctx.setdefault("project", "*")
    ctx.setdefault("hand", "*")
    return ctx


def select_resources(select, registry=None):
    """The symmetric primitive: run a selector over the resource registry (a resource's
    labels as ctx) → the matching resource dicts.

    Exactly symmetric with roles_matching — the same parse_selector/selector_match,
    only the evaluated object changes.

      select_resources("kind == skill and division ~ engineering")
      select_resources("name == github")

    `*` selects everything; 'project == X' matches only resources whose project
    label is exactly X (global resources are labelled project: '*').
    """
    reg = registry or load_resources()
    ast = parse_selector(select)
    return [r for r in reg.get("resources", []) if selector_match(ast, _resource_ctx(r))]


def resources_in_scope(project=None, hand=None, registry=None):
    """Equip-scope visibility with wildcard containment: a resource is visible to
    (project × hand) iff its project label is in {'*', project} and its hand label
    is in {'*', hand}. A resource's own declared scope decides where it appears,
    which is the candidate source for the profile-independent equipment line."""
    reg = registry or load_resources()
    out = []
    for r in reg.get("resources", []):
        ctx = _resource_ctx(r)
        if project is not None and ctx["project"] not in ("*", project):
            continue
        if hand is not None and ctx["hand"] not in ("*", hand):
            continue
        out.append(r)
    return out


# ── Legacy shape derivations: consumers of the old files read these instead, and
# the capability catalog stays the only truth ──
def tools_view(registry=None):
    """Derive the old tools.yaml shape. Only mcp services; cli entries left the registry
    because base binaries are invoked by name."""
    reg = registry or load_resources()
    out = {}
    for r in reg.get("resources", []):
        if r.get("kind") != "mcp":
            continue
        t = {}
        labels = r.get("labels") or {}
        tags = labels.get("tags") or []
        t["kind"] = (tags[0] if tags else r.get("kind"))   # the legacy kind now comes from labels.tags[0]
        for f in ("transport", "endpoint", "identity"):
            if f in r:
                t[f] = r[f]
        t["does"] = r.get("description", "")   # the output key `does` is a legacy contract; the source field is description
        meta = r.get("metadata") or {}
        if meta.get("note"):
            t["note"] = meta["note"]
        out[r["name"]] = t
    return out


def skill_descriptions(registry=None):
    reg = registry or load_resources()
    return {r["name"]: r.get("description", "") for r in reg.get("resources", []) if r.get("kind") == "skill"}


def plugin_descriptions(registry=None):
    """Derive the old capability-descriptions plugins section:
    {name: {description,url?,license?}}."""
    reg = registry or load_resources()
    out = {}
    for r in reg.get("resources", []):
        if r.get("kind") != "cc-plugin":
            continue
        e = {"description": r.get("description", "")}
        if r.get("url"):
            e["url"] = r["url"]
        if r.get("license"):
            e["license"] = r["license"]
        out[r["name"]] = e
    return out


def plugin_marketplaces(registry=None):
    """Business catalog namespaces for the Team portal.

    This is not an installation plan.  Claude-specific repository/name mappings
    are owned by ``distribution/targets/claude-code.yaml``.
    """
    out = {}
    for item in (registry or load_resources()).get("resources", []):
        if item.get("kind") != "cc-plugin":
            continue
        namespace = str(item.get("name", "")).split("/", 1)[0]
        source = (item.get("metadata") or {}).get("source")
        out.setdefault(namespace, {"source": source} if source else {})
    return out


def resource_names(kind=None, registry=None):
    """Every resource name of one kind in the registry, for validation and orphan detection."""
    reg = registry or load_resources()
    return sorted(r["name"] for r in reg.get("resources", []) if kind is None or r.get("kind") == kind)


# ─────────────────────────────── selftest ───────────────────────────────
def selftest(path=None):
    roster = load_roster(path)
    errs = []

    # 1) selector evaluation units
    sel_cases = [
        ("*", {}, True),
        ("hand != none", {"hand": "claude-code"}, True),
        ("hand != none", {"hand": "none"}, False),
        ("division == engineering and hand != none", {"division": "engineering", "hand": "none"}, False),
        ("division == engineering and hand != none", {"division": "engineering", "hand": "codex"}, True),
        ("tier in [core, optional]", {"tier": "optional"}, True),
        ("not division == engineering", {"division": "leadership"}, True),
        ("name == cto or name == dev", {"name": "dev"}, True),
        # ── subtree `~`: the node itself plus descendants at any depth, with
        # segment boundaries so a prefix does not match by accident ──
        ("division ~ engineering", {"division": "engineering"}, True),                   # the node itself
        ("division ~ engineering", {"division": "engineering/backend"}, True),           # sub-department
        ("division ~ engineering", {"division": "engineering/backend/payments"}, True),  # descendant at any depth
        ("division ~ engineering", {"division": "engineeringX"}, False),                 # a prefix but not a subtree
        ("division ~ engineering", {"division": "gtm-marketing"}, False),                # a different tree
        ("division ~ engineering/backend", {"division": "engineering"}, False),          # a parent is not in the subtree
        ("division ~ engineering/backend", {"division": "engineering/backend/payments"}, True),
    ]
    for expr, ctx, want in sel_cases:
        got = selector_match(parse_selector(expr), ctx)
        if got != want:
            errs.append(f"selector 求值错: {expr!r} on {ctx} = {got} 期望 {want}")

    # 2) resource resolution: assert the flattened result against the sample fixture
    res = {r["name"]: resolve_resources(r, roster) for r in roster.get("roles", [])}
    expect = {
        "cto": {  # hand:hermes, so it does not inherit the CC/Codex group-level plugins
            "skill": ["kanban-orchestrator"],
            "cc-plugin": [],
        },
        "dev": {  # engineering + cc: inherits the group-level skills
            "skill": ["autonomous-ai-agents", "software-development", "writing-plans"],
            "cc-plugin": ["anthropics-skills/document-skills", "official/commit-commands", "superpowers/superpowers"],
        },
        "ruthless-vc": {  # leadership + cc: inherits only the all-hands shared skill
            "cc-plugin": ["anthropics-skills/document-skills"],
            "skill": [],
        },
    }
    for role, want in expect.items():
        if role not in res:
            errs.append(f"样例缺角色 {role}")
            continue
        for kind, names in want.items():
            if res[role][kind] != names:
                errs.append(f"{role}.{kind} 解析={res[role][kind]} 期望={names}")

    # 2b) scope_resources: the org-tree subtree's resource union
    eng = scope_resources(roster, "division ~ engineering")
    allres = scope_resources(roster, "*")
    if "software-development" not in eng["skills"]:
        errs.append(f"scope_resources(engineering 子树) 应含 software-development:{eng['skills']}")
    if not set(eng["skills"]).issubset(set(allres["skills"])):
        errs.append("engineering 子树资源 应是 全局(*) 并集的子集")
    # a different subtree must not leak in
    lead = scope_resources(roster, "division ~ leadership")
    if "software-development" in lead["skills"]:
        errs.append("leadership 子树不应含工程组 software-development(子树隔离破)")

    # 2c) resource registry: resources carry labels too, so one selector selects both
    try:
        reg = load_resources()
        if reg.get("resources"):
            # the symmetric primitive: the same selector run over resources
            eng_sk = [r["name"] for r in select_resources("kind == skill and division == engineering", reg)]
            if "software-development" not in eng_sk:
                errs.append(f"select_resources(engineering skill) 应含 software-development:{eng_sk}")
            named = [r["name"] for r in select_resources("name == github", reg)]
            if named != ["github"]:
                errs.append(f"select_resources(name==github) 应=[github]:{named}")
            # subtree `~` works over resources too, with the same semantics as roles
            sub = [r["name"] for r in select_resources("division ~ engineering and kind == cc-plugin", reg)]
            if "superpowers/superpowers" not in sub:
                errs.append(f"select_resources(~engineering plugin) 应含 superpowers/superpowers:{sub}")
            # scope visibility with wildcard containment: a global resource is visible to any project
            glob = {r["name"] for r in resources_in_scope(project="any-proj", hand="claude-code", registry=reg)}
            allnames = {r["name"] for r in reg["resources"]}
            if "software-development" not in glob:
                errs.append("resources_in_scope:全局(project:*) 资源应对任意 project 可见")
            if not glob.issubset(allnames):
                errs.append("resources_in_scope 返回了注册表外的资源")
            # symmetric binding: give: {select: …} expands into literal refs at generation time
            synth = {
                "defaults": {"labels": {"hand": "claude-code", "project": "*"}},
                "bindings": [{"give": {"select": "kind == skill and division == engineering"},
                              "select": "name == tester"}],
                "roles": [{"name": "tester", "labels": {"division": "engineering"}}],
            }
            got = resolve_resources(synth["roles"][0], synth, registry=reg)["skill"]
            if "software-development" not in got:
                errs.append(f"give-select 展开应含 software-development:{got}")
            if "creative" in got:   # a different division must not enter this expansion
                errs.append(f"give-select 误展开 gtm skill creative:{got}")
            # derivation fidelity (smoke: counts)
            if len(tools_view(reg)) < 5 or len(skill_descriptions(reg)) < 10:
                errs.append("legacy 派生视图数量异常(tools/skill 太少)")
    except Exception as e:
        errs.append(f"资源注册表自测异常:{e}")

    # 3) dual renderer, same source and shape: description → routing string + A2A card
    cto = role_by_name(roster, "cto")
    desc = (cto.get("description") or "").strip()
    hstr = render_hermes_description(desc)
    card = render_agent_card("cto", desc, skills=[{"id": "x", "name": "x", "description": "d"}])
    if desc[:10] not in hstr:
        errs.append("render_hermes_description 未含 description")
    if card["description"] != desc:
        errs.append("Agent Card.description 与 role.description 不同源")
    if not isinstance(card["skills"], list):
        errs.append("Agent Card.skills 非 list")
    # same-source invariant: both the routing string and card.description are role.description
    if desc not in hstr or card["description"] != desc:
        errs.append("string↔card 同源不变式破")

    print("=== roster_resolver selftest ===")
    print(f"selector 用例={len(sel_cases)} · 解析角色={list(res)} · 渲染=cto")
    if errs:
        for e in errs:
            print("  ✗", e)
        print(f"FAIL: {len(errs)} 错")
        return 1
    print(f"✓ PASS(selector {len(sel_cases)} + 资源解析 {len(expect)} 角色 + 双渲染同源 全过)")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--selftest" in args:
        rest = [a for a in args if a != "--selftest"]
        sys.exit(selftest(rest[0] if rest else None))
    if "--resolve" in args:
        i = args.index("--resolve")
        role_name = args[i + 1]
        path = args[i + 2] if len(args) > i + 2 else None
        roster = load_roster(path)
        role = role_by_name(roster, role_name)
        out = {
            "labels": effective_labels(role, roster.get("defaults", {}) or {}),
            "resources": resolve_resources(role, roster),
            "hermes_description": render_hermes_description(role.get("description")),
            "agent_card": render_agent_card(role_name, role.get("description")),
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        sys.exit(0)
    print(__doc__)
