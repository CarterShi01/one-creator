"""`Manager`: the operation surface of a first-class citizen.

One class, two identities: the domain's outward method surface, which
`brain-mcp/kernel/boundary/citizen_reflect.py` reflects into an MCP surface; and
the domain's profile definition, which `roster.yaml` and `profile_ask`'s
whitelist are projections of. The second identity is why there is no second copy
to drift.

Method kinds are a closed set — do not add a fourth:

    @read(address=...)   a stable address → MCP resource; no address → tool
    @write(...)          changes truth: declares approval, validation and target;
                         invoke performs the managed write and rollback
    @compile(gate=...)   joins the material for a judgement and hands it to the
                         *hand's* LLM. The server never judges

`@read` splits on whether there is an address, decided automatically by whether
`address=` was given.

Approval context and mutation audit are brain-mcp's cross-cutting security
boundary, executed by runtime adapters; the domain layer never imports them back.
Every adapter must call `Manager.invoke()` and never a method body directly.

A method body may not be `...`. Completing `...` with an LLM needs ownership of
an agent loop — OC does not own the hand's loop, and declaration-layer writes
must be deterministic. `domain/ops/` asserts this.
"""
import inspect

from .operation import WRITE_KINDS, OperationSpec, operation_context

# Closed set of method kinds: read, compile, and the write family. The write
# family is defined by operation.WRITE_KINDS — never copy it here.
_KINDS = ("read", "compile", *WRITE_KINDS)


class HumanConfirmation:
    """`approval=HumanConfirmation`: a person must have seen the draft and agreed
    before the write.

    Maps to the manifest's `approval: explicit-human-confirmation` and leaves a
    `records://approval:<surface>:<name>:<confirmation_id>` receipt.
    """

    name = "explicit-human-confirmation"


# `name` cannot be assigned to `fn.__name__`: that would overwrite the real
# function name, and the tool name *is* the method name. Metadata keeps it in
# `__name_meta__`.
_ATTR_ALIASES = {"name": "name_meta"}


def _mark(kind, *, operation=None, **attrs):
    def decorate(fn):
        fn.__kind__ = kind
        fn.__operation__ = operation or OperationSpec(kind=kind)
        for key, value in attrs.items():
            setattr(fn, "__%s__" % _ATTR_ALIASES.get(key, key), value)
        return fn
    return decorate


def read(*, address=None, visibility="scoped", name=None, title=None,
         list_title=None, priority=0.8, listing=None,
         mime="application/json", audience=("assistant",), status="implemented"):
    """Read surface. With `address` it is a resource; without, a query tool.

    `name` / `title` / `priority` are entry metadata for MCP
    `resources/templates`; `list_title` is that entry's title in
    `resources/list`, deliberately allowed to differ — the template faces the
    protocol, the listing faces a person.

    `listing() -> [(key, title)]` is needed only by templated addresses (those
    with `{}`), so `resources/list` can enumerate instances. Without it, only the
    template itself is listed.

    `resources/list` order is static addresses in definition order first, then
    template instances in definition order.

    `mime` is this resource's payload type, defaulting to `application/json`.
    MCP clients decide how to parse a payload from mimeType, so hardcoding JSON
    is not a cosmetic difference — it makes a client parse markdown as JSON.

    `audience` is MCP `annotations.audience`: who this content is *for*. Not the
    same as `visibility`, which is what a caller is *permitted* to see. Defaults
    to `("assistant",)`.
    """
    return _mark("read", operation=OperationSpec("read", status=status),
                 address=address, visibility=visibility, name=name,
                 title=title, list_title=list_title, priority=priority,
                 listing=listing, mime=mime, audience=tuple(audience))


def write(*, target, fields, mode="upsert", idempotency=None, idempotent_on=(),
          key_source="given", injected=(), precondition=None, approval=None,
          revalidate=(), writes=(), exposure="tool", status="implemented"):
    """Write surface. Target, patchable fields, validation and destination together
    form one `OperationSpec`.

    `exposure="internal"` keeps it off the MCP tool surface, existing only in the
    implementation layer. For the shape where one hand-written façade dispatches
    to two typed writes: registering both would give the hand's LLM two verbs for
    one thing.

    `mode="create"` never overwrites on key collision. If the `idempotent_on`
    fields match exactly it is a replay of the same request (no-op); otherwise
    `ConflictError`. `idempotency` names the parameter carrying the key.

    `key_source="derived"` means the system derives the primary key and the
    signature has no key parameter. Asking a caller for a value it cannot compute
    only produces a fake parameter.

    `injected=(...)` are host-injected parameters: present in the signature, off
    the tool surface. Caller identity is the archetype — if `created_by_ref` could
    be chosen by the caller, anyone could create work on someone else's behalf,
    and owner is the root of every later filter.
    """
    spec = OperationSpec("write", target=target, patch_fields=tuple(fields),
                         mode=mode, idempotency_param=idempotency,
                         idempotent_on=tuple(idempotent_on),
                         key_source=key_source, injected=tuple(injected),
                         precondition=precondition,
                         approval=approval, validators=tuple(revalidate),
                         writes=tuple(writes), exposure=exposure, status=status)
    # Legacy attributes stay readable for static tooling; every value comes from
    # the same typed spec.
    return _mark("write", operation=spec, approval=spec.approval,
                 revalidate=spec.validators, writes=spec.writes)


def transition(*, target, state_field, to, from_=(), sets=(), approval=None,
               revalidate=(), writes=(), precondition=None, exposure="tool",
               status="implemented"):
    """State transition: moves `state_field` from one of `from_` to `to`.

    The split from `@write` is hard: `@write` changes data fields, `transition`
    changes state, and they may not mix (`OperationSpec` rejects a `transition`
    carrying `patch_fields`). To change data during a transition, split it into
    two operations — otherwise what a call changed depends on its arguments,
    which is exactly what a typed contract exists to remove.

    The state field must be declared `transition_only`, so `@write` cannot touch
    it. An empty `from_` means any source, which forfeits half a state machine's
    value.

    `sets=` holds evidence fields written *with* the state. That is the other half
    of the same rule, not an exception: some fields only have a value when a
    particular transition happens; they are not editable data but that
    transition's evidence.

        @transition(target=WorkItem, state_field="status", to="accepted",
                    sets=("artifact_index_ref",), …)

    `artifact_index_ref` cannot be split into accept-then-patch: that adds a
    revision and leaves an accepted-but-index-less intermediate state, which
    `accepted_requires_evidence` rejects, so the split simply cannot be persisted.

    Fields in `sets` must be `transition_only`, checked at class creation. `@write`
    still cannot touch them; only this one transition can. An ordinary data field
    in `sets` is rejected outright — that is what "split it into two operations"
    governs.
    """
    spec = OperationSpec("transition", target=target, state_field=state_field,
                         to_state=to, from_states=tuple(from_), sets=tuple(sets),
                         approval=approval, exposure=exposure,
                         validators=tuple(revalidate), writes=tuple(writes),
                         precondition=precondition, status=status)
    return _mark("transition", operation=spec, approval=spec.approval,
                 revalidate=spec.validators, writes=spec.writes)


def append(*, target, into, identity=(), entries=None, approval=None, revalidate=(),
           writes=(), precondition=None, exposure="tool", status="implemented"):
    """Append one entry to an array field: add only, deduped by `identity`.

    For ledgers and audit trails: one concern may go shifted and then broken, and
    both must survive, because how it degraded step by step is precisely what a
    person needs to understand it. A reader wanting "current state" takes the last
    entry; the write side never overwrites.

    Server fields inside an element (the `at` clock, `acked`'s initial value) are
    declared `server_managed` and filled by the base.

    `entries=` names the parameter holding the entries. It may be omitted only
    when the signature has exactly one extra parameter. With any other helper
    parameter (a batch-wide `card_ref`, say) it must be named, or which one holds
    the entries is a guess — and a wrong guess is silent.
    """
    spec = OperationSpec("append", target=target, into=into, identity=tuple(identity),
                         entries_param=entries, exposure=exposure,
                         approval=approval, validators=tuple(revalidate),
                         writes=tuple(writes), precondition=precondition, status=status)
    return _mark("append", operation=spec, approval=spec.approval,
                 revalidate=spec.validators, writes=spec.writes)


def document(*, target, fields, approval=None, revalidate=(), writes=(),
             exposure="tool", status="implemented"):
    """Patch a singleton document: changes fields of a `Document`.

    One difference from `@write`, and it is hard: no primary-key parameter. The
    target is a `Document` subclass, of which the system has exactly one, so
    "which one" is not a question and the signature must not carry a fake key.

    Merge semantics differ too. `@write` treats "not given" as "keep the old
    value" because it also creates; `@document` only edits an existing document,
    so "not given" means "do not touch", and clearing requires an explicit empty
    value.

        @document(target=Focus, fields=["main_thread", "week_top", "not_doing"],
                  approval=HumanConfirmation, revalidate=[validator("goal")])
        def focus_update(self, main_thread=None, week_top=None, not_doing=None):
            ...
    """
    spec = OperationSpec("document", target=target, patch_fields=tuple(fields),
                         approval=approval, validators=tuple(revalidate),
                         writes=tuple(writes), exposure=exposure, status=status)
    return _mark("document", operation=spec, approval=spec.approval,
                 revalidate=spec.validators, writes=spec.writes)


def amend(*, target, into, select, sets, approval=None, revalidate=(), writes=(),
          precondition=None, exposure="tool", status="implemented"):
    """Amend a restricted key set on array elements in place — the dual of `@append`.

    Not in conflict with append-only, but only in one case. A ledger is history:
    `ref`/`verdict`/`one_line`/`at` may never change, and `@append` holds that.
    But `acked` is not part of the history — it is a receipt saying someone read
    this entry. It records attention, not judgement. Forcing receipts and
    judgements under one append-only rule means either receipts cannot be written
    or the whole history is open.

    So `sets=` is required and is a whitelist: `amend` may only change the keys
    declared there. Leaving it out would open the entire entry to rewriting, which
    is what append-only exists to prevent, so `OperationSpec` rejects it.

    `select=` names the parameter holding the selection (index array or predicate,
    interpreted by the method body). Out-of-range and unsatisfied conditions must
    raise, never skip silently: a silent skip is worse than an error, because a
    person believes they acked a broken entry that is in fact still queued.

    A kind serving exactly one call site is normally a smell. The reason to open
    it anyway is that every other expression would lie: `@write` would open the
    whole `ledger` column to rewriting, `@append` would call a change an
    addition, and hand-writing it in brain-mcp would leave the manifest one
    statement short.
    """
    spec = OperationSpec("amend", target=target, into=into, select_param=select,
                         amend_keys=tuple(sets), approval=approval,
                         validators=tuple(revalidate), writes=tuple(writes),
                         precondition=precondition, exposure=exposure, status=status)
    return _mark("amend", operation=spec, approval=spec.approval,
                 revalidate=spec.validators, writes=spec.writes)


def compile(*, gate=None, status="implemented"):             # noqa: A001
    """Compile surface: returns the material for a judgement, never a conclusion.

    `gate(manager) -> bool`: when unsatisfied the operation is not listed in the
    L1 stage sheet. State gating, not permission.
    """
    return _mark("compile", operation=OperationSpec("compile", status=status), gate=gate)


class Manager:
    __owns__ = ()
    __profile__ = None
    __domain__ = None
    __manifest__ = {}
    __context_protocol__ = None
    __definition__ = None

    def __init_subclass__(cls, *, owns=(), profile=None, domain=None, context=None,
                          manifest=None, definition=None, **kw):
        """`manifest=` carries only what the class cannot state about itself.

        Nearly every manifest field comes from reflection (mutations ← `@write`,
        resources ← `@read`, refs ← owned citizens, manager ← this class). These
        are not properties of the class and must be declared:

            title / summary        —— human-facing domain name and one-liner. Not
                                       the docstring's first line, which is the L0
                                       signpost for an *agent*: different audience
            truth_kind             —— storage medium semantics
            providers/api_bindings —— brain-mcp-side landing paths (runtime, which
                                       the class must not know)
            hand / skills / tasks  —— the profile's governance attributes
            commands               —— commands are team artifacts; a domain only
                                       registers which one it references

        Criterion: anything derivable from methods and fields never goes here. The
        longer this dict, the more the class still fails to express.
        """
        super().__init_subclass__(**kw)
        cls.__owns__ = tuple(owns)
        cls.__profile__ = profile
        cls.__domain__ = domain or cls.__name__.replace("Manager", "").lower()
        cls.__manifest__ = dict(manifest or {})
        if definition is not None:
            from .definition import DomainDefinition
            if not isinstance(definition, DomainDefinition):
                raise TypeError("definition 必须是 DomainDefinition")
            declared_domain = definition.ref.parts[0]
            if declared_domain != cls.__domain__:
                raise TypeError("definition.ref 与 Manager domain 不一致")
        cls.__definition__ = definition
        if context is not None:
            from .context import validate_protocol
            validate_protocol(context)
            if context.target not in cls.__owns__:
                raise TypeError("%s context target is not owned" % cls.__name__)
        cls.__context_protocol__ = context
        cls._validate_operations()
        _REGISTRY[cls.__name__] = cls

    @classmethod
    def _validate_operations(cls):
        """Reject a drifted write contract at class creation, not on a live call.

        The signature must match the contract exactly. It is the foundation of the
        design: manifest, MCP schema and write path all come from the same
        `OperationSpec`, and once the signature disagrees with it the three start
        telling different stories. Each write kind has its required signature:

            write       key + patch_fields                    (+ precondition args)
            transition  key                     (+ evidence args, + precondition)
            append      key + one parameter holding the entries (+ precondition)
            document    patch_fields — no key (asking "which one" is meaningless)
        """
        for name, fn in cls.methods():
            spec = fn.__operation__
            if not spec.writes_truth:
                continue
            if spec.target not in cls.__owns__:
                raise TypeError("%s.%s target 不在 owns" % (cls.__name__, name))
            fields = spec.target.__fields__
            parameters = set(inspect.signature(fn).parameters) - {"self", "cls"}
            # The signature uses `__key_param__` (the parameter name), not
            # `__key__` (the storage key). They default to the same name; workitem
            # is the only one that splits them (`ref` vs `workitem_ref`).
            # A singleton document has no primary key. Do not fall back with
            # `getattr(..., None)` here: that conflates "this type has no primary
            # key at all" with "someone forgot to declare one".
            if spec.kind == "document" or spec.key_source == "derived":
                expected = set()          # singletons have no key; derived keys don't come from the caller
            else:
                expected = {spec.target.__key_param__}
            expected |= set(spec.injected)
            if spec.precondition is not None:
                expected.add(spec.precondition.param)
                if spec.precondition.field not in fields:
                    raise TypeError("%s.%s 的 CAS 字段不存在:%s"
                                    % (cls.__name__, name, spec.precondition.field))

            if spec.kind == "write":
                unknown = set(spec.patch_fields) - set(fields)
                if unknown:
                    raise TypeError("%s.%s 声明了未知字段:%s"
                                    % (cls.__name__, name, sorted(unknown)))
                protected = {f for f in spec.patch_fields if fields[f].write_locked}
                if protected:
                    raise TypeError("%s.%s 暴露 write-locked 字段:%s"
                                    % (cls.__name__, name, sorted(protected)))
                expected |= set(spec.patch_fields)
                if spec.mode == "create" and spec.idempotency_param:
                    expected.add(spec.idempotency_param)
                if parameters != expected:
                    raise TypeError("%s.%s 签名与 OperationSpec 不一致:%s != %s"
                                    % (cls.__name__, name, sorted(parameters), sorted(expected)))

            elif spec.kind == "transition":
                target_field = fields.get(spec.state_field)
                if target_field is None:
                    raise TypeError("%s.%s 的 state_field 不存在:%s"
                                    % (cls.__name__, name, spec.state_field))
                # The state field must be transition_only, or @write can change
                # it too and the state machine is a suggestion, not a constraint.
                if not target_field.transition_only:
                    raise TypeError("%s.%s 迁移的 %s 必须声明成 transition_only"
                                    % (cls.__name__, name, spec.state_field))
                allowed = set(target_field.choices or ())
                bad = ({spec.to_state} | set(spec.from_states)) - allowed if allowed else set()
                if bad:
                    raise TypeError("%s.%s 的状态不在 %s.choices 里:%s"
                                    % (cls.__name__, name, spec.state_field, sorted(bad)))
                unknown = set(spec.sets) - set(fields)
                if unknown:
                    raise TypeError("%s.%s 的 sets 里有未知字段:%s"
                                    % (cls.__name__, name, sorted(unknown)))
                loose = sorted(f for f in spec.sets if not fields[f].transition_only)
                if loose:
                    # An ordinary data field in sets bypasses the no-mixing rule.
                    # Evidence fields must be transition_only, so `@write` still
                    # cannot touch them and only this transition can.
                    raise TypeError("%s.%s 的 sets 只收 transition_only 字段,这些不是:%s"
                                    % (cls.__name__, name, loose))
                expected |= set(spec.sets)
                # transition may carry extra evidence args; only key/sets/preconditions are required
                if not expected <= parameters:
                    raise TypeError("%s.%s 签名缺 %s"
                                    % (cls.__name__, name, sorted(expected - parameters)))

            elif spec.kind == "document":
                expected |= set(spec.patch_fields)
                unknown = set(spec.patch_fields) - set(fields)
                if unknown:
                    raise TypeError("%s.%s 声明了未知字段:%s"
                                    % (cls.__name__, name, sorted(unknown)))
                protected = {f for f in spec.patch_fields if fields[f].write_locked}
                if protected:
                    raise TypeError("%s.%s 暴露 write-locked 字段:%s"
                                    % (cls.__name__, name, sorted(protected)))
                if parameters != expected:
                    raise TypeError("%s.%s 签名与 OperationSpec 不一致:%s != %s"
                                    % (cls.__name__, name, sorted(parameters), sorted(expected)))

            elif spec.kind == "amend":
                into = fields.get(spec.into)
                if into is None:
                    raise TypeError("%s.%s 的 into 字段不存在:%s"
                                    % (cls.__name__, name, spec.into))
                shape = (into.item.shape if into.item is not None else None) or {}
                unknown = sorted(set(spec.amend_keys) - set(shape)) if shape else []
                if unknown:
                    raise TypeError("%s.%s 的 sets 里有元素 shape 之外的键:%s"
                                    % (cls.__name__, name, unknown))
                expected.add(spec.select_param)
                if not expected <= parameters:
                    raise TypeError("%s.%s 签名缺 %s"
                                    % (cls.__name__, name, sorted(expected - parameters)))

            elif spec.kind == "append":
                into = fields.get(spec.into)
                if into is None:
                    raise TypeError("%s.%s 的 into 字段不存在:%s"
                                    % (cls.__name__, name, spec.into))
                if not expected <= parameters:
                    raise TypeError("%s.%s 签名缺 %s"
                                    % (cls.__name__, name, sorted(expected - parameters)))
                if spec.entries_param:
                    if spec.entries_param not in parameters:
                        raise TypeError("%s.%s 的 entries 参数不在签名里:%s"
                                        % (cls.__name__, name, spec.entries_param))
                elif len(parameters - expected) != 1:
                    raise TypeError("%s.%s 有多个额外参数,必须用 entries= 点名"
                                    "哪个装条目,得到:%s"
                                    % (cls.__name__, name, sorted(parameters - expected)))

    # ── Reflection entry points ──────────────────────────────────────────
    @classmethod
    def methods(cls, kind=None):
        """The public method surface as `[(name, fn)]`, in definition order."""
        out = []
        for name, member in inspect.getmembers(cls, inspect.isfunction):
            member_kind = getattr(member, "__kind__", None)
            if member_kind in _KINDS and (kind is None or member_kind == kind):
                out.append((name, member))
        out.sort(key=lambda pair: getattr(pair[1], "__code__").co_firstlineno)
        return out

    @classmethod
    def summary(cls):
        """The always-resident L0 line: the class docstring's first line."""
        return (cls.__doc__ or "").strip().splitlines()[0] if cls.__doc__ else ""

    @classmethod
    def description(cls):
        """The roster's description: the full docstring."""
        return inspect.cleandoc(cls.__doc__ or "")

    def invoke(self, name, *args, **kwargs):
        """The single operation entry point. Writes run inside a context, so Citizen
        only ever accepts managed writes."""
        methods = dict(self.__class__.methods())
        if name not in methods:
            raise KeyError("%s 没有操作 %s" % (self.__class__.__name__, name))
        fn = methods[name]
        spec = fn.__operation__
        if spec.status != "implemented":
            raise NotImplementedError("%s.%s 状态是 %s"
                                      % (self.__class__.__name__, name, spec.status))
        if spec.kind == "compile":
            gate = getattr(fn, "__gate__", None)
            if gate is not None and not gate(self):
                raise RuntimeError("%s.%s 当前不可用" % (self.__class__.__name__, name))
        if spec.writes_truth:
            with operation_context(spec):
                return fn(self, *args, **kwargs)
        return fn(self, *args, **kwargs)


_REGISTRY = {}


def registry():
    """Every declared manager. Used by the structural gates in `domain/ops/` and by
    the roster projection."""
    return dict(_REGISTRY)
