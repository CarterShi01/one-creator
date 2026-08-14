"""Public read boundary for Context declarations.

The declaration-side read gate: what contexts exist, which schemes are
recognized, and how long each lives. The runtime side — fetching a body by ref
and trimming it to a visibility scope — is
`brain-mcp/native/context/context_reader.py`. Neither substitutes for the other.

Carrier entries are declared in each domain's `carriers[]`; `context/` keeps only
the schema, ref syntax, read templates and lifecycle rules.

The model is two concepts: a carrier is something that really exists and has an
address, and `exposure` says how it reaches the LLM (injected / documented /
flowed / none). `subject` is an attribute, not an axis of layering.

Ref *syntax* also belongs to the declaration side, declared as MCP Resource
Templates (RFC 6570) with a builder/parser pair, so `context_reader` calls this
parser instead of knowing the syntax itself.

Like `infra/api.py`: read-only, no side effects, never touches runtime state.
"""

import glob
import os
import re
import sys

import yaml


HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(HERE, "core")
REPO_ROOT = os.path.dirname(HERE)

_DOMAIN_YAML = os.path.join(REPO_ROOT, "context", "domain.yaml")

# The directory structure may not drift from the tier model (rule 7)
_TIER_TEMPLATE_PREFIX = {1: "templates/single/", 2: "templates/durable/"}


class ContextDeclarationError(ValueError):
    pass


def _load_yaml(path):
    with open(path, encoding="utf-8") as stream:
        return yaml.safe_load(stream) or {}


def _context_domain():
    return _load_yaml(_DOMAIN_YAML)


def _derive_module():
    ops = os.path.join(HERE, "ops")
    if ops not in sys.path:
        sys.path.insert(0, ops)
    import derive_tier as _module      # noqa: PLC0415
    return _module


# ── Document kinds ──────────────────────────────────────────────────────────

def doc_ids(tier=None, core_dir=None):
    """The set of document-kind ids; with a tier, only that tier.

    Having a `schema` is the discriminator for being a document kind — there is no
    separate `form` field. The two planes are recoverable from tier plus the
    presence of a schema, with no rules changed.
    """
    return {item["id"] for item in carriers()
            if item.get("schema") and item.get("id")
            and (tier is None or item.get("tier") == tier)}


# ── Access layer ────────────────────────────────────────────────────────────
#
# annotations use MCP's own semantics rather than a home-grown audience/priority
# axis:
#   audience ∈ {"user","assistant"} —— who this content is for (both is allowed)
#   priority ∈ [0,1]                —— a hint, not an ordering; the receiver ranks
# `lastModified` is a per-instance property filled at read time, not declared on
# the template.

def owned_templates(domain, repo_root=None):
    """Resource Templates declared by one Authority.

    Ownership is read from that domain's manifest.  Callers providing a domain
    resource surface use this function instead of filtering a global registry,
    so a compatibility aggregator cannot accidentally become the provider.
    """
    root = repo_root or REPO_ROOT
    path = os.path.join(root, str(domain), "domain.yaml")
    document = _load_yaml(path)
    return [dict(item) for item in ((document.get("resources") or {}).get("read") or [])]


def templates(core_dir=None):
    """Global Resource Template discovery, aggregated from Authority manifests."""
    del core_dir
    out = []
    for path in _manifest_paths():
        document = _load_yaml(path)
        out.extend(dict(item) for item in
                   ((document.get("resources") or {}).get("read") or [])
                   if isinstance(item, dict))
    return out


def _harvest_specials():
    """`todo` / `none`: destination tokens that are not carriers — one is a ledger
    line, the other is the name for "no destination".

    Private; its only consumer is `harvest_destinations()`.
    """
    return [dict(item) for item in (_vocabulary().get("harvest_specials") or [])]


def _vocabulary():
    """`context/core/vocabulary.yaml`: the source for the ref-scheme closed set and the
    harvest special cases."""
    return _load_yaml(os.path.join(REPO_ROOT, "context", "core", "vocabulary.yaml"))


def read_schemes(core_dir=None):
    """The bare scheme names `context_read` accepts, for direct comparison with
    urlparse().scheme.

    Derived from the `templates[].uriTemplate` prefixes rather than a separate
    field, so there is one less surface to drift.
    """
    out = set()
    del core_dir
    for template in owned_templates("context"):
        uri = template.get("uriTemplate") or ""
        if "://" in uri:
            out.add(uri.split("://", 1)[0])
    return out


def resource_templates(core_dir=None):
    """The source for MCP `resources/templates/list`.

    Templates are data and are not gated by a registry. They carry no
    `scheme`/`carrier`/`carrier_status`: the first is not an MCP field and used to
    leak onto the wire, and downstream strips the other two anyway.
    """
    return templates(core_dir)


# ── carriers[] ──────────────────────────────────────────────────────────────
#
# The declarations live in each domain's `domain.yaml`, not here: `context/` owns
# only the schema, compiler, ref syntax and lifecycle rules. This module is the
# read gate, collecting the scattered `carriers[]` into one table shared by the
# validator and the runtime.
#
# The runtime must decide "which subject does this ref belong to" through here and
# never hold a second scheme→subject mapping. Two truths for one axis is the same
# shape as any other dual-track bug.

_SUBJECT_ORDER = ("hand-session", "workitem", "project", "principal")


def _manifest_paths(repo_root=None):
    return sorted(glob.glob(os.path.join(repo_root or REPO_ROOT, "*", "domain.yaml")))


def _carrier_sources(repo_root=None):
    """The two legal homes for carrier declarations, paired per domain as
    `(domain, document)`.

    A manifest is becoming a reflection-derived artifact and the generator does
    not know `carriers`, so carriers left in a manifest would be erased on that
    day. The real fix is moving the declaration data into `core/`; both places are
    scanned so domains can migrate one at a time.

    A domain declaring carriers in both places raises: there is no second truth.
    """
    root = repo_root or REPO_ROOT
    by_domain = {}
    for path in _manifest_paths(root):
        document = _load_yaml(path)
        domain = document.get("domain") or os.path.basename(os.path.dirname(path))
        by_domain[domain] = [("domain.yaml", document.get("carriers") or [])]
    for path in sorted(glob.glob(os.path.join(root, "*", "core", "carriers.yaml"))):
        domain = os.path.basename(os.path.dirname(os.path.dirname(path)))
        items = _load_yaml(path).get("carriers") or []
        slot = by_domain.setdefault(domain, [])
        if any(existing for _src, existing in slot):
            raise ContextDeclarationError(
                "%s 的 carrier 在两处都声明了(domain.yaml 与 core/carriers.yaml)"
                " —— 不许有第二份真相,搬完要把 manifest 里那段删掉" % domain)
        slot.append(("core/carriers.yaml", items))
    return [(domain, items) for domain, slots in sorted(by_domain.items())
            for _src, items in slots]


def carriers(repo_root=None):
    """Every carrier entry declared by any domain, each annotated with `domain` (its
    origin) and `tier` (derived).

    `tier` is computed, not read: a `(subject, medium)` combination outside the
    table raises rather than falling back. See `ops/derive_tier.py`.
    """
    out = []
    for domain, items in _carrier_sources(repo_root):
        for item in items:
            if isinstance(item, dict):
                entry = dict(item)
                entry["domain"] = domain
                entry["tier"] = _derive_tier(entry.get("subject"), entry.get("medium"))
                out.append(entry)
    return out


def _derive_tier(subject, medium):
    """Forwards to `ops/derive_tier.py`, the only implementation; no copy here.

    The directory name has a hyphen and cannot be a package, hence the path
    insertion. Failure raises rather than degrading: a silent degrade makes tier a
    guess, and the whole migration path load-bears on it being exact.
    """
    return _derive_module().derive_tier(subject, medium)


def carrier_index(repo_root=None):
    """`id -> carrier`. ids are unique across domains, held by `carrier_errors` rule 1."""
    return {item["id"]: item for item in carriers(repo_root) if item.get("id")}


def _resident_text(repo_root=None):
    """The full text of the always-resident entry point, used by the
    `exposure: documented` gate as an approximation of what an agent knows.

    Returns `None` when unavailable, which skips the gate rather than raising a
    false red: in a repo with no CLAUDE.md the gate is meaningless.
    """
    path = os.path.join(repo_root or REPO_ROOT, "CLAUDE.md")
    try:
        with open(path, encoding="utf-8") as stream:
            return stream.read()
    except OSError:
        return None


def orphan_errors(subject, repo_root=None):
    """Orphan gate at subject termination.

        subject terminates ⟹ every carrier under it must hit `promote_to` or
        `evict`; a miss is an orphan and blocks.

    It catches a declaration defect, not a human judgement. Closing is a summary,
    not a gate, and the judgement stays with the person: this only asks whether a
    carrier has a destination, never whether it should be kept. So it cannot go red
    because someone has not decided yet, only because nobody ever said where it
    goes.
    """
    errors = []
    for item in carriers(repo_root):
        if item.get("subject") != subject:
            continue
        if item.get("truth_owner") == "federated":
            continue          # not owned by OC, so its destination is not OC's to decide
        if item.get("promote_to") or item.get("evict"):
            continue
        errors.append(
            "carrier '%s'(%s 域)在 %s 终结时既没有 promote_to 也没有 evict —— "
            "判孤儿:没有任何地方说过它去哪,于是它会**静默消失**"
            % (item.get("id"), item.get("domain"), subject))
    return errors


def template_subjects(repo_root=None):
    """`template name -> subject`, derived from `carriers[].reads_via` rather than a
    second table.

    This is the runtime's only basis for deciding which subject a ref belongs to.

    A template mapping to several subjects raises: that means template and subject
    granularity disagree, which is a modelling problem. `memory://` separates its
    two subjects precisely by having two templates; merging them makes the
    question unanswerable.
    """
    out = {}
    for item in carriers(repo_root):
        subject = item.get("subject")
        for name in (item.get("reads_via") or []):
            if out.setdefault(name, subject) != subject:
                raise ContextDeclarationError(
                    "读模板 '%s' 同时被 %s 与 %s 两个主体的 carrier 引用 —— "
                    "模板与主体的粒度对不上,运行侧将判不出 ref 归谁"
                    % (name, out[name], subject))
    return out


def subject_for_ref(uri, repo_root=None, core_dir=None):
    """ref → subject; `None` when unrecognized, fail-closed like `parse_ref`."""
    parsed = parse_ref(uri, core_dir)
    if not parsed:
        return None
    by_uri = {t.get("uriTemplate"): t.get("name") for t in templates(core_dir)}
    name = by_uri.get(parsed["template"])
    if name is None and parsed["template"] == _MEMORY_SHORTHAND:
        name = by_uri.get("memory://project/{project}")   # the shorthand parse_ref accepts means this
    return template_subjects(repo_root).get(name)


def carrier_errors(repo_root=None):
    """Structural gate over `carriers[]`: read from disk and apply the rules. Returns
    error strings; empty means green."""
    root = repo_root or REPO_ROOT
    try:
        items = carriers(root)
    except Exception as exc:      # noqa: BLE001  an off-table (subject, medium) must be loud
        return ["carriers 读取失败:%s" % exc]

    owners = {}
    for path in _manifest_paths(root):
        document = _load_yaml(path)
        if document.get("domain"):
            owners[document["domain"]] = (document.get("truth") or {}).get("owner")

    return carrier_rule_errors(items, owners, {t.get("name") for t in templates()}, root)


def carrier_rule_errors(items, owners, template_names, repo_root=None):
    """The pure-function half of the structural gate.

    Separated from disk reading so negative cases can break one thing precisely: a
    gate with no negative case is not a gate.

    The old index tree (root / root_ref / unique root / orphan branch / cross-tree
    attachment / cycle detection) is retired. It guarded "unreachable body text is
    wasted body text" by checking declaration self-consistency — if the links join
    up it is green — rather than whether the mechanism works. A chain could stay
    green while the entry point never mentioned the directory at all, so a hand
    starting from the entry point could not reach it. Rule 2 below checks the real
    mechanism instead.
    """
    errors = []

    # 1. ids are unique across domains
    seen = {}
    for item in items:
        entry_id = item.get("id")
        if entry_id in seen:
            errors.append("carrier '%s' 在 %s 与 %s 重复声明(id 必须跨域唯一)"
                          % (entry_id, seen[entry_id], item.get("domain")))
        seen[entry_id] = item.get("domain")

    # 2. exposure: documented ⟹ its dir must actually be mentioned in CLAUDE.md.
    #
    #    The replacement for the index tree, and the only rule here that checks the
    #    real mechanism rather than declaration self-consistency: the entire
    #    mechanism of this tier is one sentence telling an agent that a thing
    #    exists and where it is. Without that sentence in the entry point, the tier
    #    is empty.
    resident_text = _resident_text(repo_root)
    if resident_text is not None:
        for item in items:
            if item.get("exposure") != "documented":
                continue
            dirs = item.get("dir") or []
            if not dirs:
                errors.append("carrier '%s' 是 exposure: documented 却没有 dir —— "
                              "说明要告诉 agent「在哪」,没有 dir 就没有可说的" % item.get("id"))
                continue
            missing = [d for d in dirs if d not in resident_text]
            if missing:
                errors.append(
                    "carrier '%s' 是 documented,但 CLAUDE.md 里没提过 %s —— "
                    "手从入口出发不知道这个目录存在,等于写了没人读(exposure 闸)"
                    % (item.get("id"), " / ".join(missing)))

    for item in items:
        entry_id = item.get("id")

        # 3. truth alignment: equals the owning domain's truth.owner, or literal federated
        owner = item.get("truth_owner")
        expected = owners.get(item.get("domain"))
        if owner == "principal" and item.get("subject") != "principal":
            errors.append("carrier '%s' 声明 principal 拥有,但 subject 不是 principal"
                          % entry_id)
        elif owner and owner not in ("federated", "principal") and owner != expected:
            errors.append("carrier '%s' 的 truth_owner 是 '%s',但它住在 %s 域"
                          "(truth.owner = '%s')—— 一份真相只能有一个 owner(协议 §2.1)"
                          % (entry_id, owner, item.get("domain"), expected))

        # 4. promotion direction: only toward a longer-lived subject
        subject = item.get("subject")
        for target in (item.get("promote_to") or []):
            if subject in _SUBJECT_ORDER and target in _SUBJECT_ORDER:
                if _SUBJECT_ORDER.index(target) <= _SUBJECT_ORDER.index(subject):
                    errors.append(
                        "carrier '%s' 从 %s 上浮到 %s —— promote_to 只许指向**寿命更长**的主体"
                        "(%s)" % (entry_id, subject, target, " < ".join(_SUBJECT_ORDER)))

        # 5. every reads_via must trace to a registered read template; no second template table
        for ref in (item.get("reads_via") or []):
            if ref not in template_names:
                errors.append("carrier '%s' 的 reads_via 指向未登记的模板:'%s'"
                              % (entry_id, ref))

    return errors


# ── The closed set of harvest destinations ──────────────────────────────────

def harvest_destinations(core_dir=None):
    """The closed set of destinations: the single source for what was hardcoded in
    three places.

    It is every entry's harvest token (derived) plus the harvest_specials tokens
    (declared). It cannot be inferred from tier/kind alone: some tokens name an
    action rather than a destination; `todo`/`none` are not entries at all; some
    tier-2 kinds are compiled artifacts and structurally cannot be harvested; and
    some tier-2 kinds are deliberately excluded, since widening the set is a
    behaviour change.
    """
    from_carriers = {c["harvest"] for c in carriers() if c.get("harvest")}
    specials = {s["token"] for s in _harvest_specials() if s.get("token")}
    return tuple(sorted(from_carriers | specials))


def long_term_destinations(core_dir=None):
    """Destinations that outlive this WorkItem: every carrier-sourced token, which rule
    9 keeps at tier >= 2."""
    return tuple(sorted({c["harvest"] for c in carriers() if c.get("harvest")}))


# ── Ref syntax ──────────────────────────────────────────────────────────────
#
# Each template is one RFC 6570 uriTemplate plus its shape checks; `{param}`
# segments map to same-named keys in `_PATTERNS`. This is the only source of ref
# syntax — `context_reader.py` must not hold regexes of its own.

_PATTERNS = {
    # project slug: same shape as the projects registry
    "project": re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"),
    # WorkItem id: not held here — same source as workitem/api.py, see workitem_id_pattern()
    "workitem": re.compile(r"^wi_[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$"),
    "artifact": re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$"),
    "principal": re.compile(r"^[a-z][a-z0-9-]{0,30}[a-z0-9]$"),
    # runlog entries and repo-relative paths: deliberately wide. It must be a
    # superset of the runtime's existing behaviour, or tightening the syntax would
    # silently reject real documents whose filenames contain spaces or non-ASCII.
    # Only control characters and `?#` are blocked (those make urlparse split off a
    # query/fragment); traversal is blocked separately by the `..` segment check
    # plus the runtime's `_safe_file` — two gates, not one.
    "entry": re.compile(r"^[^\x00-\x1f?#]{1,255}$"),
    "path": re.compile(r"^[^\x00-\x1f?#]{1,255}$"),
    # the three named global-memory files (a closed set)
    "name": re.compile(r"^(MEMORY|USER|global-notes)\.md$"),
}

# The `memory://<project>` shorthand gets no template of its own — it would collide
# with memory://global's host slot — and is handled in the parser.
_MEMORY_SHORTHAND = "memory://{project}"


def _check(kind, value):
    pattern = _PATTERNS.get(kind)
    return bool(pattern and isinstance(value, str) and pattern.fullmatch(value))


def parse_ref(uri, core_dir=None):
    """ref → {scheme, template, params}; None for bad syntax or an unregistered scheme.

    The first fail-closed gate: an unregistered scheme and a syntax error return
    the same None, so callers uniformly report not_found and never leak "this
    scheme exists but you wrote it wrong".

    No `carrier` key: scheme→entry is not 1:1, so it cannot be determined
    uniquely. Use `template` to identify.
    """
    text = str(uri or "").strip()      # tolerate outer whitespace, as the runtime does
    if "://" not in text:
        return None
    scheme, rest = text.split("://", 1)
    if "?" in rest or "#" in rest:      # never accept a query or fragment, as the runtime does
        return None
    registered_schemes = {
        str(item.get("uriTemplate") or "").split("://", 1)[0]
        for item in templates(core_dir)
        if "://" in str(item.get("uriTemplate") or "")
    }
    if scheme not in registered_schemes:
        return None
    segments = rest.split("/")
    if any(seg == ".." for seg in segments):
        return None

    def _ok(template, params):
        if all(_check(kind, value) for kind, value in params.items()):
            return {"scheme": scheme, "template": template, "params": params}
        return None

    if scheme == "repo" and len(segments) >= 2 and segments[0]:
        return _ok("repo://{project}/{path}",
                   {"project": segments[0], "path": "/".join(segments[1:])})
    # `work://<project>/<unit>[/<file>]`: one period's Context in the central
    # Memory space. Structurally identical to repo:// (the same {project}/{path}),
    # so it reuses the same _PATTERNS rather than inventing syntax. Both the unit
    # itself (a single path segment) and a file inside it are legal; the former is
    # `context.root_ref`.
    if scheme == "work" and len(segments) >= 2 and segments[0]:
        return _ok("work://{project}/{path}",
                   {"project": segments[0], "path": "/".join(segments[1:])})
    if scheme == "desk" and len(segments) >= 2 and segments[0]:
        # desk_ref is percent-encoded per segment; an encoded slash or backslash
        # must not become a new level after decoding.
        from urllib.parse import unquote
        decoded = []
        for raw in segments[1:]:
            part = unquote(raw)
            if "/" in part or "\\" in part:
                return None
            decoded.append(part)
        return _ok("desk://{principal}/{path}",
                   {"principal": segments[0], "path": "/".join(decoded)})
    if scheme == "memory":
        if segments[0] == "global":
            name = segments[1] if len(segments) > 1 and segments[1] else "MEMORY.md"
            return _ok("memory://global/{name}", {"name": name}) if len(segments) <= 2 else None
        if segments[0] == "project" and len(segments) == 2:
            return _ok("memory://project/{project}", {"project": segments[1]})
        if len(segments) == 1:                       # the memory://<project> shorthand
            return _ok(_MEMORY_SHORTHAND, {"project": segments[0]})
        return None
    if scheme == "runlog" and len(segments) >= 2 and segments[0]:
        return _ok("runlog://{project}/{entry}",
                   {"project": segments[0], "entry": "/".join(segments[1:])})
    if scheme == "artifact" and len(segments) == 2:
        return _ok("artifact://{workitem}/{artifact}",
                   {"workitem": segments[0], "artifact": segments[1]})
    # Remaining Authority templates use RFC 6570 level-1 placeholders.  Keep
    # matching generic so global discovery can recognize newly declared stable
    # refs without adding another scheme-specific branch here. Known parameter
    # kinds retain their stricter validators; unknown kinds still reject empty,
    # controls, encoded separators, and traversal segments.
    for item in templates(core_dir):
        template = str(item.get("uriTemplate") or "")
        if not template.startswith(scheme + "://"):
            continue
        pattern_parts = []
        names = []
        cursor = 0
        for match in re.finditer(r"\{([A-Za-z][A-Za-z0-9_]*)\}", template):
            pattern_parts.append(re.escape(template[cursor:match.start()]))
            name = match.group(1)
            names.append(name)
            pattern_parts.append("(?P<%s>.+?)" % name)
            cursor = match.end()
        pattern_parts.append(re.escape(template[cursor:]))
        matched = re.fullmatch("".join(pattern_parts), text)
        if not matched:
            continue
        params = matched.groupdict()
        valid = True
        for name, raw in params.items():
            from urllib.parse import unquote
            value = unquote(raw)
            if (not value or any(ord(char) < 32 for char in value)
                    or "?" in value or "#" in value
                    or any(part in {"", ".", ".."} for part in value.split("/"))
                    or (name != "path" and "/" in value)):
                valid = False
                break
            if name in _PATTERNS and not _check(name, value):
                valid = False
                break
            params[name] = value
        if valid:
            return {"scheme": scheme, "template": template, "params": params}
    return None


def build_ref(scheme, **params):
    """params → ref. A failed shape check raises: the construction side is loud so the
    parse side can be fail-closed."""
    for kind, value in params.items():
        if not _check(kind, value):
            raise ContextDeclarationError("%s 段 %r 不合 %s 的语法" % (kind, value, scheme))
    if scheme == "repo":
        return "repo://%s/%s" % (params["project"], params["path"])
    if scheme == "work":
        return "work://%s/%s" % (params["project"], params["path"])
    if scheme == "desk":
        from urllib.parse import quote
        encoded = "/".join(quote(part, safe="-._~") for part in params["path"].split("/"))
        return "desk://%s/%s" % (params["principal"], encoded)
    if scheme == "memory":
        if "name" in params:
            return "memory://global/%s" % params["name"]
        return "memory://project/%s" % params["project"]
    if scheme == "runlog":
        return "runlog://%s/%s" % (params["project"], params["entry"])
    if scheme == "artifact":
        return "artifact://%s/%s" % (params["workitem"], params["artifact"])
    raise ContextDeclarationError("未知 scheme:%r" % scheme)


def workitem_id_pattern():
    """The WorkItem id regex. The single source is `workitem/api.py`; this forwards.

    When upstream is unavailable it falls back to an equivalent copy here, and not
    silently: a copy that disagrees with upstream is reported by
    `validation_errors()`.
    """
    try:
        import sys
        if REPO_ROOT not in sys.path:
            sys.path.insert(0, REPO_ROOT)
        from workitem import api as workitem_api
        return workitem_api._WORKITEM_ID
    except Exception:      # noqa: BLE001  the declaration side must not break when upstream is absent
        return _PATTERNS["workitem"]


def validation_errors(core_dir=None, repo_root=None):
    """Shape checks over the Context declarations. Returns error strings; empty is green."""
    repo = repo_root or REPO_ROOT
    errors = []

    try:
        items = [i for i in carriers(repo) if isinstance(i, dict)]
        all_tmpls = [t for t in templates() if isinstance(t, dict)]
        tmpls = [t for t in owned_templates("context", repo) if isinstance(t, dict)]
    except Exception as exc:      # noqa: BLE001
        return ["context 声明读取失败:%s" % exc]

    errors.extend(carrier_errors(repo))

    # 2. templates[].name / uriTemplate unique across the table (MCP requires unique names)
    seen_names, seen_uris = set(), set()
    for template in tmpls:
        name, uri = template.get("name"), template.get("uriTemplate")
        if name in seen_names:
            errors.append("template name '%s' 重复(MCP 要求唯一)" % name)
        seen_names.add(name)
        if uri in seen_uris:
            errors.append("uriTemplate %r 重复" % uri)
        seen_uris.add(uri)

    all_template_names = {item.get("name") for item in all_tmpls if item.get("name")}
    seen_ids, seen_harvest = set(), {}
    for item in items:
        entry_id = item.get("id")

        # 1. id unique across the table; cross-domain uniqueness is held again by carrier rule 1
        if entry_id in seen_ids:
            errors.append("carrier '%s' 重复注册(id 必须全表唯一)" % entry_id)
        seen_ids.add(entry_id)

        # 3. a dangling reads_via is red
        for ref in (item.get("reads_via") or []):
            if ref not in all_template_names:
                errors.append("carrier '%s' 的 reads_via 指向不存在的模板:'%s'(死指针)"
                              % (entry_id, ref))

        # 4. planned requires a note; also in the schema, repeated here for the no-jsonschema path
        if item.get("status") == "planned" and not str(item.get("note") or "").strip():
            errors.append(
                "carrier '%s' 是 planned 但没有 note —— 必须写明缺的是什么,"
                "否则『名字先在』会退化成『名字挂着没人管』" % entry_id)

        # 5. A document kind (one with a schema) must have its schema file. The
        #    base is its own component, `context/<component>/core/`: each component
        #    holds the schema and templates for its own kind of context.
        component = item.get("component")
        declared = item.get("schema")
        if declared and component:
            schema_root = (os.path.join(REPO_ROOT, "project", "documents", "schemas")
                           if component == "documents"
                           else os.path.join(HERE, component, "core"))
            if not os.path.isfile(os.path.join(schema_root, declared)):
                errors.append("carrier '%s' 的 schema 指向不存在的文件:%s/core/%s"
                              % (entry_id, component, declared))

        # 7. template exists and its prefix matches the tier (directory structure must not drift)
        template_rel = item.get("template")
        if template_rel and component:
            template_root = (os.path.join(REPO_ROOT, "project", "documents")
                             if component == "documents"
                             else os.path.join(HERE, component, "materialize"))
            if not os.path.isfile(os.path.join(template_root, template_rel)):
                errors.append("carrier '%s' 的 template 指向不存在的文件:%s/materialize/%s"
                              % (entry_id, component, template_rel))
            expected = _TIER_TEMPLATE_PREFIX.get(item.get("tier"))
            if expected and not template_rel.startswith(expected):
                errors.append(
                    "carrier '%s' 是 tier %s,template 应住 %s,实际 %r —— "
                    "目录结构不得与三档模型漂移"
                    % (entry_id, item.get("tier"), expected, template_rel))

        # 9. harvest: tier >= 2 only, and tokens unique across the table
        token = item.get("harvest")
        if token:
            if (item.get("tier") or 0) < 2:
                errors.append("carrier '%s' 是 tier %s 却声明了 harvest '%s' —— "
                              "单期产物不能是关单去向(去向必须比这一单活得久)"
                              % (entry_id, item.get("tier"), token))
            if token in seen_harvest:
                errors.append("harvest token '%s' 被 '%s' 与 '%s' 同时声明(必须唯一)"
                              % (token, seen_harvest[token], entry_id))
            else:
                seen_harvest[token] = entry_id

    # 8. Files referenced by schema/template must be in install-context.sh's
    #    distribution list. Adding a CI reference without the cp makes CI red in
    #    every newly installed project.
    install_sh = os.path.join(HERE, "materialize", "install", "install-context.sh")
    try:
        with open(install_sh, encoding="utf-8") as stream:
            install_text = stream.read()
    except OSError:
        install_text = None
    if install_text:
        for item in items:
            for key in ("schema", "template"):
                rel = item.get(key)
                if not rel:
                    continue
                base = os.path.basename(rel)
                folder = os.path.dirname(rel)
                covered = base in install_text or (folder and (folder + "/") in install_text)
                if not covered:
                    errors.append(
                        "carrier '%s' 的 %s(%s)不在 install-context.sh 的分发清单里 —— "
                        "新装项目会缺件、CI 必红(ADR 0061 ⑧ 的复发防线)"
                        % (item.get("id"), key, rel))

    # 10. every {param} needs a shape check, or it passes unvalidated
    for template in tmpls:
        uri = template.get("uriTemplate") or ""
        for param in re.findall(r"\{([a-z]+)\}", uri):
            if param not in _PATTERNS:
                errors.append("Resource Template %r 的 {%s} 段没有形检规则" % (uri, param))

    # 12. uriTemplate must match the Resources API's @mcp.resource decorator exactly
    serve = os.path.join(repo, "brain-mcp", "app", "context_resources_api.py")
    try:
        with open(serve, encoding="utf-8") as stream:
            serve_text = stream.read()
    except OSError:
        serve_text = None
    if serve_text is not None:
        for template in tmpls:
            uri = template.get("uriTemplate") or ""
            if uri and uri not in serve_text:
                errors.append(
                    "uriTemplate %r 未出现在 context_resources_api.py —— context/domain.yaml 与 "
                    "@mcp.resource 装饰器漂移(形状错则 :8932/:8933 起不来)" % uri)

    # 13. the WorkItem id regex must not drift from workitem/api.py
    upstream = workitem_id_pattern()
    if upstream.pattern != _PATTERNS["workitem"].pattern:
        errors.append(
            "WorkItem id 正则与 workitem/api.py 漂移:上游 %r vs 本模块副本 %r —— "
            "单一真相源在 workitem/api.py,请同步本模块的 _PATTERNS['workitem']"
            % (upstream.pattern, _PATTERNS["workitem"].pattern))

    return errors
