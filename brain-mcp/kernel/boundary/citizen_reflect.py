"""A reflector from a class to the MCP surface.

A Manager subclass goes in; tools, resources, schemas, and visibility
come out. Written once, it serves every citizen — replacing what used
to be a per-domain trio of a resources module, a resources-API module,
and a hand-written registration block.

Boundary, reusing an existing rule: the domain layer is design time
(what counts as a citizen); brain-mcp is runtime (how a citizen gets
called). So types, fields, invariants, and the method surface live in
the domain layer and each citizen's own directory; egress trimming,
principal-to-visibility, auditing, and approval stay here, since they
are cross-cutting security boundaries that belong to no single citizen.

Tool name equals method name. No mapping table: a manager method maps
to an MCP tool with the identical name, byte for byte - the precondition
that lets this stay rollback-safe during the pilot period, with zero
changes needed on the calling side.
"""
from __future__ import annotations

import json
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = os.path.dirname(os.path.dirname(_HERE))
_REPO = os.path.dirname(_BRAIN)
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)
if _REPO not in sys.path:
    sys.path.append(_REPO)              # append, not insert — see the
    # reasoning in kernel/atomic_file.py

import _paths  # noqa: F401,E402

import mutation_contract as MUTATION    # noqa: E402
import resource_contract as RESOURCE    # noqa: E402

from domain import schema                # noqa: E402

try:
    from mcp_compat import Context   # noqa: F401
except ModuleNotFoundError:                  # the selftest environment has no MCP package
    Context = object

ResourceNotFound = RESOURCE.ResourceNotFound

# priority inside this JSON envelope is always 0.8, matching an existing
# resources module byte for byte. A template or list entry's own
# priority can differ - the two are not the same thing
_CONTENT_PRIORITY = 0.8

# approval is a parameter of the MCP mutation protocol, never part of a
# domain entity or a manager method's own signature
APPROVAL_PARAMS = {
    "approval_ref": {"type": "string",
                     "description": "approval_prepare 返回的回执 ref"},
    "approval_choice": {"type": "string",
                        "description": "approval_prepare 返回的选择(once 等)"},
    "approval_source": {"type": "string",
                        "description": "command:/<name> 或 cockpit:<name>"},
    "approval_binding": {"type": "string",
                         "description": "approval_binding_prepare 返回的一次性绑定"},
}


# address utilities

_PLACEHOLDER = re.compile(r"\{([^}]+)\}")


def _is_template(address):
    return "{" in (address or "")


def _template_params(address):
    """Extracts every placeholder from a template URI, e.g. yielding both
project and scope from a two-segment template.

    This function used to take only the first placeholder, an
    assumption shared across three call sites that a template has
    exactly one. Two single-placeholder domains never triggered the
    bug during the pilot; team's own read surfaces have two
    placeholders each, and in practice 36 of 134 read points failed
    with a resource-not-found error as a result.
    """
    return _PLACEHOLDER.findall(address)


def _address_re(address):
    """Converts a template into a matching regex. Each placeholder consumes
one segment, never crossing a slash, and literal text is escaped
unchanged.

    A regex is used rather than splitting on slashes, since a
    placeholder doesn't always fall on a segment boundary - a prefix-
    style address is one example that doesn't.
    """
    pattern, last = [], 0
    matches = list(_PLACEHOLDER.finditer(address))
    for index, match in enumerate(matches):
        pattern.append(re.escape(address[last:match.start()]))
        # Only a final placeholder named `path` may consume a slash-separated
        # document tail. Identity placeholders remain exactly one segment.
        pattern.append(r"(.+)" if match.group(1) == "path" and index == len(matches) - 1
                       else r"([^/]+)")
        last = match.end()
    pattern.append(re.escape(address[last:]))
    return re.compile("^%s$" % "".join(pattern))


def _fill(address, key):
    """Fills in each placeholder in turn. key is either a single value or a
sequence exactly as long as the placeholder list."""
    keys = [key] if isinstance(key, str) or not isinstance(key, (list, tuple)) else list(key)
    names = _template_params(address)
    if len(keys) != len(names):
        raise ValueError("%s 有 %d 个占位符,listing 给了 %d 个:%r"
                         % (address, len(names), len(keys), key))
    out, last, index = [], 0, 0
    for match in _PLACEHOLDER.finditer(address):
        out.append(address[last:match.start()])
        out.append(str(keys[index]))
        last, index = match.end(), index + 1
    out.append(address[last:])
    return "".join(out)


# step one: reflecting out a spec — pure data, never touching the MCP package

def tool_specs(manager_cls, *, only=None):
    """Converts a write method, plus an addressless read or compile method,
into an MCP tool spec."""
    out = []
    for name, fn in manager_cls.methods():
        kind = fn.__kind__
        operation = fn.__operation__
        if operation.status != "implemented":
            continue
        if kind == "read" and getattr(fn, "__address__", None):
            continue                                   # anything with an
            # address goes through the resource path instead
        if operation.exposure == "internal":
            continue        # exists only at the implementation layer (a
            # typed write beneath the facade), never registered as a
            # standalone tool
        # a hidden exposure is still registered - it's only excluded from
        # the L3 disclosure package. Two orthogonal questions: whether the
        # tool exists at all, versus whether it's surfaced to a hand
        if only is not None and name not in only:
            continue
        input_schema = schema.of(fn)
        # the approval triplet follows the approval flag, never the
        # operation kind. An earlier version checked for a specific write
        # kind instead, so a transition or append operation declaring
        # human confirmation still never grew those three parameters —
        # undiscovered during the pilot simply because those two kinds
        # never appeared there
        if fn.__operation__.approval is not None:
            input_schema["properties"].update(
                {key: dict(value) for key, value in APPROVAL_PARAMS.items()})
        out.append({"name": name,
                    "kind": kind,
                    "description": schema.description(fn),
                    "summary": schema.summary(fn),
                    "inputSchema": input_schema})
    return out


def resource_templates(manager_cls, *, visibility="founder"):
    """An MCP resource-template list entry.

    Order carries no meaning here, since the protocol treats a template
    list as unordered, and an equivalence check compares it as a set.
    What does carry meaning is a separate resource-list function's own
    order, which is meant for a person to read.
    """
    out = []
    for _name, fn in manager_cls.methods(kind="read"):
        address = getattr(fn, "__address__", None)
        if (fn.__operation__.status != "implemented"
                or not address or not _visible(fn, visibility)):
            continue
        out.append({"uriTemplate": address,
                    "name": fn.__name_meta__,
                    "title": fn.__title__,
                    "mimeType": fn.__mime__,
                    "annotations": {"audience": list(fn.__audience__),
                                    "priority": fn.__priority__}})
    return out


def resource_list(manager_cls, *, visibility="founder"):
    """An MCP resource-list entry.

    Order is static addresses first in declaration order, then template
    instances in declaration order — replicating an existing resources
    module's own order exactly.
    """
    static, templated = [], []
    for _name, fn in manager_cls.methods(kind="read"):
        address = getattr(fn, "__address__", None)
        if (fn.__operation__.status != "implemented"
                or not address or not _visible(fn, visibility)):
            continue
        if _is_template(address):
            # listing follows the same rule as reading: only a method that
            # declares a visibility parameter receives it. A non-founder's
            # own listing surface must show only public-exposure rows —
            # without passing this through, a private project would be
            # listed to a non-founder, a real failure observed once
            listing = fn.__listing__
            items = []
            if listing:
                import inspect as _inspect
                needs = "visibility" in _inspect.signature(listing).parameters
                items = listing(visibility=visibility) if needs else listing()
            for key, title in items:
                templated.append(_listed(_fill(address, key),
                                         "%s-%s" % (_family(fn), key), title,
                                         fn.__priority__, fn.__mime__,
                                         fn.__audience__))
        else:
            static.append(_listed(address, fn.__name_meta__,
                                  fn.__list_title__ or fn.__title__,
                                  fn.__priority__, fn.__mime__, fn.__audience__))
    return {"resources": static + templated}


def _family(fn):
    """Converts a resource type like area-declaration into its short form
area, used to build an instance entry's name, e.g. area-venture."""
    return (fn.__name_meta__ or "").split("-")[0]


def _listed(uri, name, title, priority, mime="application/json",
            audience=("assistant",)):
    return {"uri": uri, "name": name, "title": title,
            "mimeType": mime,
            "annotations": {"audience": list(audience), "priority": priority}}


def _visible(fn, visibility):
    """A read surface marked founder-only visibility is shown only to the
founder. Not listed does not mean not permitted - this only governs
whether it's listed."""
    return not (getattr(fn, "__visibility__", "scoped") == "founder"
                and visibility != "founder")


# step two: reads, dispatched by URI

def _read_kwargs(fn, visibility):
    """A read method receives a visibility parameter only if it declares one.

    Goal's own read surface has no need for visibility at all
    (trimming doesn't apply to it); project does (filtering rows by
    exposure, stripping description and members for a non-founder).
    Rather than forcing every read method to accept a parameter it
    doesn't need, this is given based on the declared signature - the
    same rule used elsewhere: capability is decided by declaration, never
    assumed by the base layer.
    """
    import inspect as _inspect
    if "visibility" in _inspect.signature(fn).parameters:
        return {"visibility": visibility}
    return {}


def read_uri(manager_cls, uri, *, visibility="founder"):
    """Dispatches a URI to its matching read method, wrapping the result in
the MCP contents envelope."""
    manager = manager_cls()
    for _name, fn in manager_cls.methods(kind="read"):
        if fn.__operation__.status != "implemented":
            continue
        address = getattr(fn, "__address__", None)
        if not address:
            continue
        if not _is_template(address):
            if uri != address:
                continue
            if not _visible(fn, visibility):
                raise ResourceNotFound(uri)
            return _contents(uri, fn(manager, **_read_kwargs(fn, visibility)),
                             fn.__mime__, fn.__audience__)
        match = _address_re(address).match(str(uri))
        if not match:
            continue
        if any(uri == other.__address__
               for _n, other in manager_cls.methods(kind="read")
               if other.__operation__.status == "implemented"
               and getattr(other, "__address__", None) and not _is_template(other.__address__)):
            continue                                   # a static address always
            # takes priority (a focus address is not a template match)
        if not _visible(fn, visibility):
            raise ResourceNotFound(uri)
        try:
            # placeholders are passed as positional arguments in the order
            # they appear in the URI, aligned segment by segment with the
            # method's own signature
            return _contents(uri, fn(manager, *match.groups(),
                                     **_read_kwargs(fn, visibility)),
                             fn.__mime__, fn.__audience__)
        except KeyError as error:
            raise ResourceNotFound(uri) from error
    raise ResourceNotFound(uri)


def _contents(uri, payload, mime="application/json", audience=("assistant",)):
    """Matches an existing resources module's own JSON formatting byte for
byte.

    A non-JSON payload is returned unchanged, never re-encoded — stuffing
    markdown into a JSON string and then declaring it as markdown would
    be wrong on both sides.
    """
    text = (json.dumps(payload, ensure_ascii=False, indent=2)
            if mime == "application/json" else str(payload))
    return {"contents": [{
        "uri": uri,
        "mimeType": mime,
        "text": text,
        "annotations": {"audience": list(audience), "priority": _CONTENT_PRIORITY},
    }]}


# step three: writes — coercion, contract preflight, and auditing

def coerce_args(manager_cls, fn, kwargs):
    """Coerces a string received over the wire into a domain object.

    A typed field is resolved through its own lookup, for example
    converting a plain string into the matching domain object. A schema
    enum already blocks a model from sending an invalid value; this
    layer blocks a direct call that bypasses the schema entirely — both
    layers are needed.
    """
    import inspect
    import typing
    from domain import Citizen, CitizenError, CitizenNotFound

    # unknown parameters are rejected before coercion is even attempted.
    # Without this step, an extra key beyond the declared parameters
    # would sail all the way through to the actual function call before
    # blowing up as a generic type error, and the boundary treats a
    # generic type error as "the runtime is down" - so "this field isn't
    # writable" would be misreported to the caller as a runtime
    # unavailability, prompting a pointless retry. Raising the domain's
    # own error type is what lets each domain boundary translate it into
    # a proper validation failure instead.
    #
    # this is also the runtime half of the declaration-layer allowlist: a
    # field outside the write decorator's own fields argument can't even
    # bind to the signature, and a key outside the signature gets called
    # out and rejected right here, never silently ignored
    accepted = {n for n, p in inspect.signature(fn).parameters.items() if n != "self"}
    if not any(p.kind == inspect.Parameter.VAR_KEYWORD
               for p in inspect.signature(fn).parameters.values()):
        unknown = sorted(set(kwargs) - accepted)
        if unknown:
            raise CitizenError("%s 不接受这些参数:%s(可写字段:%s)"
                               % (fn.__name__, unknown, sorted(accepted)))
    hints = typing.get_type_hints(fn)
    out = dict(kwargs)
    for name, annotation in hints.items():
        if name not in out or out[name] is None:
            continue
        target = _citizen_of(annotation)
        if target is None or isinstance(out[name], Citizen):
            continue
        try:
            out[name] = target.get(out[name])
        except CitizenNotFound as error:
            raise ValueError("%s 不在 %s 闭集:%s"
                             % (name, target.__name__, out[name])) from error
    return out


def _citizen_of(annotation):
    import types
    import typing
    from domain import Citizen
    origin = typing.get_origin(annotation)
    candidates = ([a for a in typing.get_args(annotation) if a is not type(None)]
                  if origin in (typing.Union, types.UnionType) else [annotation])
    for candidate in candidates:
        if isinstance(candidate, type) and issubclass(candidate, Citizen):
            return candidate
    return None


def call_write(manager_cls, name, kwargs, *, approval_ref=None,
               approval_choice=None, approval_source=None, approval_binding=None):
    """Runs one write-family operation: coerce, contract preflight, approval
context, audit.

    Accepts every write kind, not only the plain write kind. This and
    the tool dispatch used to recognize only that one kind, so
    transition/append/document/amend operations bypassed the mutation
    contract entirely - no approval, no audit receipt. The pilot domains
    only ever used the plain write kind, so this went undetected until a
    document-kind operation elsewhere became the first to hit it.
    """
    writes = {n: f for n, f in manager_cls.methods() if f.__operation__.writes_truth}
    if name not in writes:
        raise KeyError("%s 不是写操作" % name)
    fn = writes[name]
    manager = manager_cls()
    args = coerce_args(manager_cls, fn, kwargs)
    with MUTATION.optional_approval_context(approval_ref, approval_choice, approval_source,
                                            approval_binding):
        return MUTATION.execute(name, lambda: manager.invoke(name, **args))


def call_tool(manager_cls, name, kwargs, *, approval_ref=None,
              approval_choice=None, approval_source=None, approval_binding=None):
    """Dispatches an addressless tool by its operation kind."""
    methods = dict(manager_cls.methods())
    if name not in methods:
        raise KeyError("%s 没有 operation %s" % (manager_cls.__name__, name))
    fn = methods[name]
    if fn.__operation__.status != "implemented":
        raise NotImplementedError("%s 状态是 %s" % (name, fn.__operation__.status))
    if fn.__operation__.writes_truth:
        return call_write(manager_cls, name, kwargs, approval_ref=approval_ref,
                          approval_choice=approval_choice, approval_source=approval_source,
                          approval_binding=approval_binding)
    if any((approval_ref, approval_choice, approval_source, approval_binding)):
        raise ValueError("%s 不是写操作,不接受 approval 参数" % name)
    args = coerce_args(manager_cls, fn, kwargs)
    return manager_cls().invoke(name, **args)


# step four: registering into the MCP framework

def register_tools(mcp, manager_cls, *, io, only=None, inject=None,
                   guard=None, on_error=None, invoke=None):
    """Registers the write family (plus addressless reads/compiles) as MCP
tools. Tool name equals method name.

    Three optional hooks, all cross-cutting security boundaries — they
    belong to brain-mcp, not to any citizen, so they stay at this layer
    and are supplied per domain by whoever registers it:

    inject maps a parameter name to a value-producing function, for a
    host-injected parameter declared by the operation's own injected
    list. Evaluated at call time, and it overrides any same-named value
    received over the wire — that's the entire point: something like a
    creator reference is decided by deployment topology and request
    identity, never specified by the caller. Being able to name someone
    else there would mean being able to create work on their behalf.

    guard is a domain-level check run before the call, raising if
    unsatisfied. A WorkItem's own ownership check ("is this yours") is
    exactly this kind of hook — a tenancy invariant, not a field
    constraint, and the citizen's own generic check can't judge it since
    it has no notion of who "you" are.

    on_error reshapes an outgoing error. An existing WorkItem-surface
    convention returns a structured failure object rather than raising —
    skipping this reshaping would silently break that convention. Passing
    none lets the error propagate unchanged, the current behavior for
    goal and project.
    """
    specs = tool_specs(manager_cls, only=only)
    # the half of the gate that needs no dependency runs entirely first,
    # before anything is bound. Building the actual MCP signature imports
    # an optional dependency, so on a machine without it, any contract
    # error would instead present as a plain module-not-found error -
    # making a real failure invisible as itself, something that actually
    # happened once in practice. Separating contract judgment from
    # runtime dependency lets the judgment run everywhere
    check_injection(manager_cls, inject, only={s["name"] for s in specs})
    registered = []
    for spec in specs:
        registered.append(_bind_tool(mcp, manager_cls, spec, io, inject=inject,
                                     guard=guard, on_error=on_error, invoke=invoke))
    return registered


def check_injection(manager_cls, inject=None, *, only=None):
    """The injection contract: an unmet requirement raises, an unused supply
never does.

    inject is one supply table shared across the whole manager;
    injected is each method's own requirement. It's routine for only
    some methods in a domain to need the caller's identity — a create
    operation typically does, while update/accept/cancel typically don't,
    since they already locate their target by key.

    A pure declaration-layer check, importing no optional dependency, so
    it runs on any machine.
    """
    problems = []
    for name, fn in manager_cls.methods():
        if only is not None and name not in only:
            continue
        declared = set(getattr(fn.__operation__, "injected", ()) or ())
        unmet = sorted(declared - set(inject or ()))
        if unmet:
            problems.append("%s.%s 声明了 injected=%s 但注册时没给" % (
                manager_cls.__name__, name, unmet))
    if problems:
        raise TypeError("; ".join(problems) +
                        " —— 那几个参数会保持默认值,而它们是安全边界(调用者身份)")


def _runtime_annotation(fragment):
    """Converts a JSON Schema fragment into the type annotation the MCP
framework actually consumes."""
    import typing

    enum = fragment.get("enum")
    if enum:
        base = typing.Literal.__getitem__(tuple(enum))
    elif fragment.get("type") == "array":
        base = list[_runtime_annotation(fragment.get("items") or {"type": "string"})]
    else:
        base = {"string": str, "integer": int, "number": float,
                "boolean": bool, "object": dict}.get(fragment.get("type"), str)

    constraints = {}
    if "minLength" in fragment:
        constraints["min_length"] = fragment["minLength"]
    if "maxLength" in fragment:
        constraints["max_length"] = fragment["maxLength"]
    if "minItems" in fragment:
        constraints["min_length"] = fragment["minItems"]
    if "maxItems" in fragment:
        constraints["max_length"] = fragment["maxItems"]
    if "pattern" in fragment:
        constraints["pattern"] = fragment["pattern"]
    if "minimum" in fragment:
        constraints["ge"] = fragment["minimum"]
    if "maximum" in fragment:
        constraints["le"] = fragment["maximum"]
    if "description" in fragment:
        constraints["description"] = fragment["description"]
    if constraints:
        from pydantic import Field as PydanticField
        base = typing.Annotated[base, PydanticField(**constraints)]
    return base


def _mcp_signature(fn, input_schema):
    """Converts a method's own signature into the MCP surface's signature.

    Three rewrites, each load-bearing: drops self; generates literal and
    annotated constraints from the same input schema; and appends the
    approval triplet plus a context parameter.

    The framework builds its own input schema by inspecting the wrapper
    function's real signature, so the wrapper must carry a genuine
    signature - a generic keyword-arguments signature would produce an
    empty schema, the kind of silent failure only discovered once a real
    client connects.
    """
    import inspect as _inspect
    import typing

    params, annotations = [], {}
    required = set(input_schema.get("required") or [])
    properties = input_schema.get("properties") or {}
    for name, parameter in _inspect.signature(fn).parameters.items():
        if name in ("self", "cls"):
            continue
        annotation = _runtime_annotation(properties.get(name) or {"type": "string"})
        if name not in required:
            annotation = typing.Optional[annotation]
        default = parameter.default if name in required else None
        params.append(parameter.replace(annotation=annotation, default=default))
        annotations[name] = annotation

    # Approval follows the declared policy, not one specific write kind.
    # transition/append/document/amend are mutations too and tool_specs already
    # adds the same three properties for them.
    if getattr(fn.__operation__, "approval", None) is not None:
        for extra in ("approval_ref", "approval_choice", "approval_source", "approval_binding"):
            annotation = typing.Optional[_runtime_annotation(properties[extra])]
            params.append(_inspect.Parameter(extra, _inspect.Parameter.KEYWORD_ONLY,
                                             default=None, annotation=annotation))
            annotations[extra] = annotation
    params.append(_inspect.Parameter("ctx", _inspect.Parameter.KEYWORD_ONLY,
                                     default=None, annotation=typing.Optional[Context]))
    annotations["ctx"] = typing.Optional[Context]
    annotations["return"] = dict
    return _inspect.Signature(params), annotations


def _bind_tool(mcp, manager_cls, spec, io, *, inject=None, guard=None, on_error=None,
               invoke=None):
    name = spec["name"]
    # inject is one supply table shared across the whole manager;
    # injected is each method's own requirement. The criterion runs one
    # direction only: an unmet requirement raises, an unused supply never
    # does — it's routine for only some methods in a domain to need the
    # caller's identity, since some already locate their target by key.
    #
    # an earlier version had this backwards, raising whenever the supply
    # table offered something a method hadn't declared, so feeding the
    # same table to four tools broke three of them immediately. On a
    # machine without the optional dependency, the actual failure
    # surfaced first as a plain module-not-found error before ever
    # reaching the real check - a failure invisible as itself, exactly
    # the reason a written handoff record exists
    declared = set(getattr(dict(manager_cls.methods())[name].__operation__,
                           "injected", ()) or ())
    supplied = {k: v for k, v in (inject or {}).items() if k in declared}

    async def tool(*args, **kwargs):
        approval = {k: kwargs.pop(k, None)
                    for k in ("approval_ref", "approval_choice", "approval_source", "approval_binding")}
        kwargs.pop("ctx", None)
        for param, supply in supplied.items():
            kwargs[param] = supply()          # overrides unconditionally, never setdefault
        try:
            if guard is not None:
                guard(name, kwargs)
            if invoke is not None:
                return await io(invoke, name, kwargs, **approval)
            return await io(call_tool, manager_cls, name, kwargs, **approval)
        except Exception as error:            # noqa: BLE001
            if on_error is None:
                raise
            shaped = on_error(error)
            if shaped is None:
                raise
            return shaped

    signature, annotations = _mcp_signature(dict(manager_cls.methods())[name],
                                             spec["inputSchema"])
    tool.__name__ = name                      # the framework reads this at decoration time
    tool.__qualname__ = name
    tool.__doc__ = spec["description"]
    tool.__signature__ = signature
    tool.__annotations__ = annotations
    mcp.tool()(tool)                          # the same call shape used
    # by every existing capability module's own registration
    return name


def register_resources(mcp, manager_cls, *, io, principal=None, role=None,
                       cockpit_principals=None):
    """Registers an addressed read method as an MCP resource."""
    if not hasattr(mcp, "resource"):
        raise RESOURCE.ResourceSurfaceUnavailable(
            "FastMCP instance has no .resource(); %s resources cannot be registered."
            % manager_cls.__name__)
    if cockpit_principals is None:
        import surface as SURFACE
        cockpit_principals = SURFACE.cockpit_principals()
    visibility = RESOURCE.visibility(principal, role, cockpit_principals)

    def _read(uri):
        try:
            payload = read_uri(manager_cls, uri, visibility=visibility)
        except ResourceNotFound:
            raise ValueError("resource not found: %s" % uri)
        blocks = payload.get("contents") or []
        return blocks[0].get("text", "") if blocks else ""

    count = 0
    for _name, fn in manager_cls.methods(kind="read"):
        if fn.__operation__.status != "implemented":
            continue
        address = getattr(fn, "__address__", None)
        if not address:
            continue
        count += _bind_resource(mcp, address, _read, io)
    return {"templates": count, "visibility": visibility}


def _bind_resource(mcp, address, read, io):
    """Registers one resource. A template's handler must carry real parameters
    matching the template's own variable names — the framework binds a
    URI's segments to parameters by signature."""
    import inspect as _inspect

    if _is_template(address):
        params = _template_params(address)

        async def handler(*args, **kwargs):
            # the framework may pass arguments by name or by position; both
            # are accepted, then reassembled into the full URI in template order
            values = [kwargs[name] if name in kwargs else args[index]
                      for index, name in enumerate(params)]
            return await io(read, _fill(address, values))

        handler.__signature__ = _inspect.Signature(
            [_inspect.Parameter(name, _inspect.Parameter.POSITIONAL_OR_KEYWORD,
                                annotation=str) for name in params])
        handler.__annotations__ = {**{name: str for name in params}, "return": str}
    else:
        async def handler():
            return await io(read, address)

        handler.__signature__ = _inspect.Signature([])
        handler.__annotations__ = {"return": str}

    name = address.replace("://", "_").replace("{", "").replace("}", "").replace("/", "_")
    handler.__name__ = name
    handler.__qualname__ = name
    mcp.resource(address)(handler)
    return 1
