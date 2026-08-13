#!/usr/bin/env python3
"""Generator for `<citizen>/domain.yaml`.

    python3 domain/ops/gen-citizen-manifest.py goal            # write
    python3 domain/ops/gen-citizen-manifest.py goal --check    # drift gate, for CI

The manifest is a derived view, not a hand-written declaration: mutations ←
`@write`, resources ← `@read`, refs ← owned citizens, manager ← the Manager class.
What is left (title/providers/hand/commands…) is declared explicitly in
`Manager(manifest={...})`; the longer that dict, the more the class still fails
to express.

It still lands as a YAML file because a `.gen/` diff gate is the cheapest gate in
this repo — change the class without running the generator and CI goes red — and
because citizens still on a hand-written manifest must be validated the same way.

stdlib + PyYAML, runnable under a bare `python3`.
"""
import argparse
import os
import sys

import yaml

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

HEADER = """\
# {domain}/domain.yaml —— **本文件由 domain/ops/gen-citizen-manifest.py 生成,勿手编**(ADR 0103)。
#
# 真相在 {domain}/manager.py 与 {domain}/model.py:
#   mutations ← @write · resources ← @read · refs ← 拥有的公民 · manager ← Manager 类
#   剩下的残留在 Manager(manifest={{...}}) 里显式声明。
#
# 改完跑:python3 domain/ops/gen-citizen-manifest.py {domain}
# CI 闸:  python3 domain/ops/gen-citizen-manifest.py {domain} --check
"""

MANAGERS = {                                       # one line per migrated citizen
    "goal": "goal.manager:GoalManager",
    "project": "project.manager:ProjectManager",
    "team": "team.manager:TeamManager",          # B4 · G7
    "workitem": "workitem.manager:WorkItemManager",   # A3 · G7
    "architecture": "architecture.manager:ArchitectureManager",   # A-4 · G7
    "infra": "infra.manager:InfraManager",       # B-2 · G7
    "context": "context.manager:ContextManager", # B-3 · G7
    "project-intent": "project-intent.manager:ProjectIntentManager"
}


def _write_methods(manager_cls):
    """All write-family methods, in kind definition order. `manifest.mutations`
    records who may change this domain's truth, so all four write forms count
    equally — registering only `@write` would miss state machines and ledgers."""
    from domain.operation import WRITE_KINDS
    out = []
    for kind in WRITE_KINDS:
        out.extend(manager_cls.methods(kind=kind))
    return out


def _load(domain):
    module_name, class_name = MANAGERS[domain].split(":")
    module = __import__(module_name, fromlist=[class_name])
    return getattr(module, class_name)


def build(manager_cls):
    extra = manager_cls.__manifest__
    domain = manager_cls.__domain__
    owned = list(manager_cls.__owns__)

    # `truth_paths` may be overridden explicitly: project's truth is a glob
    # (`project/core/*.yaml`) while its store declares a directory. Both are
    # right at different granularities, so the citizen states its own.
    truth_paths = list(extra.get("truth_paths") or
                       [c.__store__._declared for c in owned])
    truth_paths += list(extra.get("truth_extra_paths") or [])

    read_items = []
    for _name, fn in manager_cls.methods(kind="read"):
        address = getattr(fn, "__address__", None)
        if not address:
            continue
        read_items.append({"uriTemplate": address,
                           "visibility": fn.__visibility__,
                           "status": fn.__operation__.status})
    # Sort by uriTemplate: list order has no meaning in this schema (consumers
    # treat it as a set), and sorting decouples output from method definition
    # order, so reordering methods does not fake a manifest diff.
    read_items.sort(key=lambda item: item["uriTemplate"])

    mutations = []
    for name, fn in _write_methods(manager_cls):
        operation = fn.__operation__
        forbidden = sorted(field for field, spec in operation.target.__fields__.items()
                           if spec.write_locked)
        mutations.append({
            "name": name,
            "kind": operation.manifest_kind,
            "writes": list(operation.writes),
            "forbidden_fields": forbidden,
            "approval": (operation.approval.name if operation.approval else "none"),
            "tool": name,
            "api_binding": extra["mutation_api_binding"],
            "implemented_by": "%s/manager.py" % domain,
            # `exposure` must reach the manifest: the class has three levels
            # (tool / internal / hidden), and without this slot `internal` writes
            # sit in the same table as real tools, so the tool surface derived by
            # `disclosure_catalog.mutation_tools()` names methods that were never
            # registered as tools. The manifest's one job is to state what is on
            # this domain's surface; a missing slot makes it lie.
            #
            # Not the same as `command_exposure`, and both are needed:
            #   exposure         = the MCP tool surface (registered? in L3?)
            #   command_exposure = the slash-command surface (visible in /xxx?)
            "exposure": operation.exposure,
            "command_exposure": operation.command_exposure,
            "validate_after": [validator.command() for validator in operation.validators],
            "status": operation.status,
        })

    # ── Hand-registered tools (`extra_mutations`) ─────────────────────────────
    #
    # Reflection only sees write methods on the Manager, but a domain may have a
    # hand-registered façade tool — one carrying a discriminator argument that the
    # class-creation gate cannot express, with the typed writes beneath it marked
    # `exposure="internal"`. Without this slot the generated `l3.tools` is empty
    # while that façade is the only verb on the hand surface, so the manifest
    # stops saying that this tool can change the domain's truth.
    #
    # Reflected entries always win: this slot only adds what reflection cannot
    # see and may never override a name.
    reflected = {item["name"] for item in mutations}
    for item in list(extra.get("extra_mutations") or []):
        if item["name"] in reflected:
            raise SystemExit("extra_mutations 不许覆盖反射出的 %s —— "
                             "反射看得见的就该由反射说了算" % item["name"])
        # A hand-written façade is on the tool surface by default — being the verb
        # on the hand surface is its whole reason to exist.
        entry = dict(item)
        entry.setdefault("exposure", "tool")     # appended last, so `name` stays first
        mutations.append(entry)

    ops = dict(extra.get("ops") or {})
    derived_validate = []
    for mutation in mutations:
        for command in mutation["validate_after"]:
            if command not in derived_validate:
                derived_validate.append(command)
    if derived_validate:
        # Merge, never replace. A domain-level gate belongs to no single write, so
        # replacing would silently delete it — and a gate disappearing is the kind
        # of regression nobody shouts about. Derived entries come first (they are
        # bound to write paths), declared ones follow, deduped in order.
        merged = list(derived_validate)
        for command in ops.get("validate") or []:
            if command not in merged:
                merged.append(command)
        ops = {"validate": merged,
               **{key: value for key, value in ops.items() if key != "validate"}}

    document = {
        "schema_version": 1,
        "domain": domain,
        "title": extra["title"],
        "summary": extra["summary"],
        "truth": {
            "kind": extra["truth_kind"],
            "owner": domain,
            "paths": truth_paths,
            "public_read_boundary": extra["public_read_boundary"],
            # Ownership declaration: turn a silent contradiction into a declared
            # choice. Not deriving it would erase ownership on the day a domain
            # switches to a derived manifest.
            **({"owns": list(extra["owns"])} if extra.get("owns") else {}),
            **({"does_not_own": list(extra["does_not_own"])}
               if extra.get("does_not_own") else {}),
        },
        # An explicit `refs_schemes` wins over inferring from citizens' scheme().
        # A domain's schemes can be the address space of its read templates while
        # its citizens are different objects entirely — not a 1:1 mapping. Forcing
        # the inference would swap several schemes for one, and the drop guard
        # only catches a whole key disappearing, not its contents being replaced.
        "refs": {"schemes": (list(extra["refs_schemes"]) if extra.get("refs_schemes")
                             # The inference branch takes addressable citizens
                             # only. Vocabulary entries are never written as
                             # `axis://declaration`, so inferring would add schemes
                             # nothing can resolve — what the
                             # all-five-places-or-nowhere gate prevents.
                             else sorted({c.scheme() for c in owned
                                          if getattr(c, "__addressable__", True)}))},
        "resources": {
            "providers": list(extra.get("providers") or []),
            "api_bindings": list(extra.get("api_bindings") or []),
            # An explicit `resources_read` wins over `@read` reflection while the
            # reflector still hardcodes `mimeType: "application/json"`. MCP clients
            # decide how to parse a payload from mimeType, so silently rewriting a
            # markdown template to JSON is not a cosmetic difference.
            "read": (list(extra["resources_read"]) if extra.get("resources_read")
                     else read_items),
        },
        "mutations": mutations,
        "ops": ops,
        "manager": _manager_block(manager_cls, extra),
        "commands": list(extra.get("commands") or []),
        "disclosure": {
            "l0": {"route": "domain-summary"},
            # With no commands this must stay null. Defaulting to the domain name
            # would claim a `/<domain>` command package that does not exist.
            "l1": {"command_bundle": (extra["commands"][0]["name"]
                                      if extra.get("commands") else None)},
            "l2": {"resources": list(extra.get("disclosure_l2") or [])},
            # `exposure="internal"` writes still enter mutations — the manifest
            # must state who can change this domain's truth — but not the L3
            # bundle, since the hand surface has no such verb.
            #
            # `extra_l3_tools` is the opposite gap: tools that belong in the L3
            # bundle but are not mutations (read-side façades such as
            # `workitem_get`/`workitem_list`). Without this slot, L3 would be short
            # two tools the hand genuinely has.
            "l3": {"tools": [m["name"] for m in mutations
                             if m["command_exposure"] == "l3"]
                            + list(extra.get("extra_l3_tools") or [])},
        },
    }
    protocol = getattr(manager_cls, "__context_protocol__", None)
    if protocol is not None:
        from domain.context import CONTEXT_CONFIG_VERSION

        def ids(name):
            return sorted({item.id for item in getattr(protocol, name, ())})

        document["context_protocol"] = {
            "target": protocol.target.scheme(),
            "resource": protocol.resource_template,
            "config_version": CONTEXT_CONFIG_VERSION,
            "sources": ids("default_sources"),
            "sinks": ids("default_sinks"),
            "channels": ids("default_channels"),
        }
    return document

def _manager_block(manager_cls, extra):
    """The `manager` section. `note` is emitted only when given: an empty note and no
    note are different things in YAML."""
    # No `tasks` here: the live chain reads `manager.profile_ask.tasks`, and an
    # empty array would restate the same unread sentence in another form.
    block = {"status": "implemented", "profile": manager_cls.__profile__,
             "hand": extra["hand"], "skills": list(extra.get("skills") or []),
             }
    # `profile_ask` must come along. `profile_ask_management_profiles()` derives
    # the closed set of who may enter management mode from this slot, and
    # `profile_ask.py` is fail-closed, so omitting it silently strips a profile of
    # its management authorization and no gate shouts — it is a missing slot, not
    # an extra one.
    if extra.get("profile_ask"):
        block["profile_ask"] = dict(extra["profile_ask"])
    if extra.get("manager_note"):
        block["note"] = extra["manager_note"]
    return block


def render(document, domain):
    body = yaml.safe_dump(document, allow_unicode=True, default_flow_style=False,
                          sort_keys=False, width=100)
    return HEADER.format(domain=domain) + body


# ── Never silently erase a top-level key the generator does not know ─────────
#
# The generator only emits keys it knows about, while hand-written manifests carry
# keys it has never heard of (carriers, context_slots). Any casual switch to a
# derived manifest would erase those entire sections, and no gate would shout:
# it is a missing slot, not an extra one, and consumers scanning every
# `*/domain.yaml` would just silently see fewer carriers.
#
# So the generator refuses to write when it would drop an existing top-level key,
# and says which. Either teach it an extra so it can emit that key, or move the
# data into `core/`.
_KNOWN_DROPPABLE = frozenset({"schema_version"})


def _refuse_silent_drop(current_text, document, domain):
    if not current_text:
        return
    try:
        committed = yaml.safe_load(current_text) or {}
    except yaml.YAMLError:
        return
    if not isinstance(committed, dict):
        return
    lost = sorted(set(committed) - set(document) - _KNOWN_DROPPABLE)
    if not lost:
        return
    detail = ", ".join("%s(%d 条)" % (key, len(committed[key]))
                       if isinstance(committed[key], list) else key for key in lost)
    raise SystemExit(
        "✗ 拒绝写 %s/domain.yaml —— 生成器会**静默抹掉**这些手写顶层键:%s\n"
        "   生成器不认识它们,写下去就没了,而且不会有闸喊(是'少了一格'不是'多了一格')。\n"
        "   两条路:① 给 Manager(manifest={...}) 一个对应的 extra,让生成器学会产出;\n"
        "         ② 把这些数据搬去 <domain>/core/,再让读它的地方改指那里。\n"
        "   见 ADR 0105 与交接槽 020。" % (domain, detail))


def _shrunk(committed, produced, path=""):
    """Entries present in committed but gone from produced — entries, not just keys.

    The second half of the drop guard. `_refuse_silent_drop` compares top-level key
    existence, so it catches a whole section vanishing but not a key that survived
    with shrunken contents. Every real loss so far has been the latter, and no
    schema gate shouts, because a schema only checks what was added and whether
    the shape is right.

    Shrinkage is reported, growth is not: adding is the normal product of a
    migration, losing something always deserves a look.
    """
    out = []
    if isinstance(committed, dict) and isinstance(produced, dict):
        for key in committed:
            here = "%s.%s" % (path, key) if path else key
            if key not in produced:
                out.append((here, committed[key], None))
            else:
                out.extend(_shrunk(committed[key], produced[key], here))
    elif isinstance(committed, list) and isinstance(produced, list):
        # Compare by hashable content; a dict entry uses its name/id/token as identity.
        def ident(item):
            if isinstance(item, dict):
                for k in ("name", "id", "token", "uriTemplate"):
                    if k in item:
                        return "%s=%s" % (k, item[k])
                return json.dumps(item, sort_keys=True, ensure_ascii=False)
            return item
        gone = [ident(x) for x in committed if ident(x) not in {ident(y) for y in produced}]
        if gone:
            out.append((path, gone, None))
    return out


def _refuse_silent_shrink(current_text, document, domain, allow):
    if not current_text:
        return
    try:
        committed = yaml.safe_load(current_text) or {}
    except yaml.YAMLError:
        return
    if not isinstance(committed, dict):
        return
    shrunk = [(where, gone) for where, gone, _ in _shrunk(committed, document)
              if where.split(".")[0] not in _KNOWN_DROPPABLE]
    if not shrunk:
        return
    lines = ["   · %s 少了:%s" % (where, gone if not isinstance(gone, list)
                                  else ", ".join(str(g)[:60] for g in gone[:6]))
             for where, gone in shrunk]
    if allow:
        print("⚠️ %s/domain.yaml 有 %d 处**内容变少**(--allow-shrink 已放行):"
              % (domain, len(shrunk)))
        print("\n".join(lines))
        return
    raise SystemExit(
        "✗ 拒绝写 %s/domain.yaml —— 生成出来的**内容比现在少**:\n%s\n"
        "   「少了一格」没有任何一条闸会喊,所以这里拦住。\n"
        "   确认是**有意**删的(比如按 ADR 删掉一条 mutation),加 --allow-shrink 重跑;\n"
        "   不是有意的,就是漏了一个 manifest extra —— 去 Manager(manifest={...}) 里补。"
        % (domain, "\n".join(lines)))


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("domain", choices=sorted(MANAGERS))
    parser.add_argument("--check", action="store_true",
                        help="只比对,不写;有漂移则退出码 1")
    parser.add_argument("--allow-shrink", action="store_true",
                        help="放行「生成结果比现在少」——**有意删东西时才用**,会打印少了什么")
    args = parser.parse_args(argv)

    manager_cls = _load(args.domain)
    document = build(manager_cls)
    text = render(document, args.domain)
    target = os.path.join(REPO, args.domain, "domain.yaml")

    current = open(target, encoding="utf-8").read() if os.path.isfile(target) else None
    _refuse_silent_drop(current, document, args.domain)
    if not args.check:
        _refuse_silent_shrink(current, document, args.domain, args.allow_shrink)
    if args.check:
        if current == text:
            print("✓ %s/domain.yaml 与类一致" % args.domain)
            return 0
        print("✗ %s/domain.yaml 漂移 —— 跑 "
              "`python3 domain/ops/gen-citizen-manifest.py %s`" % (args.domain, args.domain))
        import difflib
        for line in list(difflib.unified_diff((current or "").splitlines(),
                                              text.splitlines(),
                                              "committed", "reflected", lineterm=""))[:60]:
            print("  " + line)
        return 1

    with open(target, "w", encoding="utf-8") as stream:
        stream.write(text)
    print("✓ wrote %s/domain.yaml" % args.domain)
    return 0


if __name__ == "__main__":
    sys.exit(main())
