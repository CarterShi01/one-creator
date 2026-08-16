"""brain-mcp - native/memory/memory_center: the business layer above the
central memory space.

## What this manages

A companion module manages layout — how a path is assembled, how a ref
is resolved; this module manages business rules — who can see it, who
can write it, whether a write satisfies the contract. The underlying
engine manages indexing, in its own module. The three layers are split
deliberately — swapping engines only ever touches the third.

## Two separate axes, never merged

| axis | lives on | means | how this module uses it |
|---|---|---|---|
| owner | each document's own frontmatter | who wrote this | recorded only, and judged on the write side |
| visibility | a project's members field | who can see this project at all | checked first, on both reads and writes |

Visibility judgment is never reimplemented a second time here — it
reuses the exact same lookup an existing ownership resolver already
uses, the same rule applied to dispatch and snapshot trimming.
Reimplementing it here would create the hardest kind of inconsistency
to trace: a hand able to read something the cockpit can't see.

## fail-closed presents identically

Invisible, nonexistent, and malformed all present as the same not-found
error. Being able to distinguish "this project doesn't exist" from "it
exists but you can't see it" is itself an information leak, the same
discipline applied to the scope module elsewhere.
A broken read gate itself is not the same thing as a nonexistent
object, though — that's a deployment failure, and propagates unchanged.

"""
import io
import os

from ports import PortSet
import memory_space as SPACE

MAX_BYTES = 262144          # per-read cap, the same order of
# magnitude as the context reader's own byte budget
MAX_WRITE_BYTES = 1048576   # per-document cap: 1 MiB. Exceeding it
# usually means binary data or a log file got written as a document body
_PORTS = PortSet(project_members=lambda slug: [])


def register_project_members(fn):
    _PORTS.configure(project_members=fn)


class MemoryError_(Exception):
    """The base class, deliberately not named to collide with Python's own
built-in out-of-memory exception."""


class MemoryNotFound(MemoryError_):
    """Raised identically for absent, unauthorized, or malformed — the
three present the same way."""


class MemoryRejected(MemoryError_):
    """Raised when the contract itself is violated: frontmatter, size, or
    unit naming. Deliberately presenting differently from not-found is
    correct here — this means the caller made a mistake of their own,
    and telling them exactly what's wrong leaks nothing belonging to
    anyone else."""


# visibility

def _members_of(slug):
    try:
        return (_PORTS.get("project_members") or (lambda _slug: []))(str(slug or "")) or []
    except Exception:  # noqa: BLE001 — an unreadable declaration
    # layer means unresolvable, never guessed
        return []


def can_see(project, principal):
    """Whether a principal can see this project's memory.

    Three tiers, structurally identical to two of the tiers used by an
    existing visibility check elsewhere: an anonymous caller is never
    visible; a project with members declared requires being among them;
    a project with members undeclared is visible — a declaration-time
    gap is never a rejection.

    The third tier is deliberate: today, zero of five declared projects
    have members set, and reading that as an empty set would make every
    project's memory disappear for everyone. Anyone wanting isolation
    writes members into that project's own declaration — one
    declaration, effective immediately.
    """
    who = str(principal or "").strip()
    if not who:
        return False
    members = [str(m).strip() for m in _members_of(project) if str(m or "").strip()]
    return who in members if members else True


def visible_projects(principal):
    return {slug for slug in SPACE.projects() if can_see(slug, principal)}


def _guard(project, principal):
    if not can_see(project, principal):
        raise MemoryNotFound("not_found")


# reads

def read(ref, principal, *, byte_budget=MAX_BYTES):
    """Resolves a work ref into a document body, or a directory listing.

    A directory ref returns a listing; a file ref returns the body —
    matching the shape of an equivalent MCP resource-layer function
    exactly, since they read the same underlying files; that one is the
    MCP resource surface, this one is the business surface.
    """
    parsed = SPACE.parse_work_ref(ref)
    if parsed is None:
        raise MemoryNotFound("not_found")
    project, unit, relative = parsed
    _guard(project, principal)
    path = SPACE.resolve(ref)
    if path is None or not os.path.exists(path):
        raise MemoryNotFound("not_found")
    if os.path.isdir(path):
        # both sides pass through a real-path resolution: one path
        # resolves symbolic links and legacy short-name forms, while
        # directory iteration walks with raw string concatenation
        # instead — without normalizing both, a path that happens to
        # contain a short name would silently return an empty listing,
        # exactly what a temp directory path can look like
        base = os.path.realpath(path) + os.sep
        names = sorted(
            os.path.relpath(os.path.realpath(full), os.path.realpath(path)).replace(os.sep, "/")
            for full, _ in SPACE.iter_documents(project)
            if os.path.realpath(full).startswith(base))
        return {"ref": ref, "kind": "listing", "entries": names,
                "project_ref": "project://%s" % project, "unit": unit}
    try:
        content = io.open(path, encoding="utf-8", errors="replace").read()
    except OSError as exc:
        raise MemoryNotFound("not_found") from exc
    truncated = len(content.encode("utf-8")) > byte_budget
    if truncated:
        content = content.encode("utf-8")[:byte_budget].decode("utf-8", "ignore")
    return {"ref": ref, "kind": "document", "content": content,
            "truncated": truncated, "project_ref": "project://%s" % project,
            "unit": unit, "front": SPACE.read_frontmatter(path)}


# writes

def _render(front, body):
    import yaml
    ordered = {k: front[k] for k in SPACE.FRONTMATTER_KEYS if k in front}
    ordered.update({k: v for k, v in front.items() if k not in ordered})
    head = yaml.safe_dump(ordered, allow_unicode=True, sort_keys=False).rstrip("\n")
    return "---\n%s\n---\n\n%s" % (head, body.lstrip("\n"))


def write(ref, principal, *, body, front=None, engine=None):
    """Writes one document. owner is decided by the caller's own identity,
    never taken from a self-declared parameter.

    A direct application of a lesson learned elsewhere: an earlier
    session tool used to accept owner as a caller-supplied parameter,
    and the fix was removing the parameter entirely rather than adding
    validation on top of it — validation alone would leave the
    parameter in the signature, still inviting the next person to copy
    the same mistake.
    """
    who = str(principal or "").strip()
    if not who:
        raise MemoryNotFound("not_found")
    parsed = SPACE.parse_work_ref(ref)
    if parsed is None:
        raise MemoryNotFound("not_found")
    project, unit, relative = parsed
    _guard(project, principal)
    if not relative or not relative.endswith((".md", ".yaml")):
        raise MemoryRejected("ref must point at a .md or .yaml file inside the unit")
    if not isinstance(body, str):
        raise MemoryRejected("body must be a string")
    if len(body.encode("utf-8")) > MAX_WRITE_BYTES:
        raise MemoryRejected("body exceeds %d bytes" % MAX_WRITE_BYTES)

    front = dict(front or {})
    front["owner"] = who                     # always overwrites
    # whatever was passed in, per the docstring above
    front.setdefault("tier", 1)
    front.setdefault("workitem_ref", "workitem://%s/%s" % (project, unit.split("-", 1)[0]))
    errors = SPACE.frontmatter_errors(front)
    if errors:
        raise MemoryRejected("; ".join(errors))

    path = SPACE.resolve(ref)
    if path is None:
        raise MemoryNotFound("not_found")
    text = _render(front, body) if relative.endswith(".md") else body
    (engine or _engine()).write(path, text)
    return {"ref": ref, "bytes": len(text.encode("utf-8")), "owner": who,
            "tier": front["tier"]}


# search

def search(query, principal, *, project=None, limit=20, engine=None):
    """Full-text search. Every result is filtered by visibility individually
— the underlying engine has no notion of owner, so this layer is where
the gate has to live."""
    scope = visible_projects(principal)
    if project is not None:
        if not can_see(project, principal):
            raise MemoryNotFound("not_found")
        scope = {project}
    if not scope:
        return {"query": query, "hits": []}
    hits = (engine or _engine()).search(query, sorted(scope), limit=limit)
    return {"query": query, "hits": hits[:limit]}


def _engine():
    import bm_engine
    return bm_engine.engine()


# units

def create_unit(project, unit, principal, *, engine=None):
    """Creates a single Context unit — its directory skeleton. Idempotent."""
    _guard(project, principal)
    if not SPACE.is_unit(unit):
        raise MemoryRejected("bad unit name: %r" % unit)
    base = SPACE.unit_dir(project, unit)
    for sub in ("", SPACE.UNIT_DIR, SPACE.REPORTS_DIR, SPACE.OUTPUTS_DIR):
        os.makedirs(os.path.join(base, sub) if sub else base, exist_ok=True)
    return {"ref": SPACE.unit_ref(project, unit), "path": base}


def list_units(project, principal):
    _guard(project, principal)
    return {"project_ref": "project://%s" % project,
            "units": [SPACE.unit_ref(project, u) for u in SPACE.units(project)]}


# distributing a hand-side cache

def cache_dir(project, unit=None, base=None):
    """The landing spot for a hand's own disposable working copy.

    Carrying the word cache in the name is deliberate — a directory's
    own name should announce that it isn't ground truth. The old
    location was named as though it held someone's actual work, and
    that name made it read like "my work lives here" — so it genuinely
    became the hand side's first piece of unrecoverable state, a known
    cost of an earlier decision. Renaming it isn't fastidiousness: a
    directory called cache is one a person won't hesitate to delete.
    """
    root = base or os.environ.get("OC_CACHE_ROOT") or os.path.join(
        os.path.expanduser("~"), ".oc", "cache")
    parts = [os.path.abspath(os.path.expanduser(root)), str(project)]
    if unit:
        parts.append(str(unit))
    return os.path.join(*parts)


def export_cache(project, principal, *, unit=None, base=None):
    """Distributes whichever units this principal can see into a local cache.

    Distributed by visibility, never a full copy — the center judges by
    a project's own members, so someone else's material physically
    doesn't exist on this hand's disk at all. This is how the
    "compromising an exposed machine reveals no ground truth" property
    is actually delivered.

    Idempotent: the whole cache is overwritten each time. A cache is
    disposable, and there's no such thing as merging a local edit — a
    local edit only takes effect once it's written back to the center
    through the write path.
    """
    _guard(project, principal)
    written, target_root = [], cache_dir(project, base=base)
    wanted = [unit] if unit else SPACE.units(project)
    for name in wanted:
        source = SPACE.unit_dir(project, name)
        if not os.path.isdir(source):
            continue
        for full, _ in SPACE.iter_documents(project):
            if not os.path.realpath(full).startswith(os.path.realpath(source) + os.sep):
                continue
            relative = os.path.relpath(os.path.realpath(full), os.path.realpath(source))
            destination = os.path.join(target_root, name, relative)
            os.makedirs(os.path.dirname(destination), exist_ok=True)
            with io.open(full, encoding="utf-8", errors="replace") as src:
                text = src.read()
            with io.open(destination, "w", encoding="utf-8", newline="\n") as dst:
                dst.write(text)
            written.append(destination)
    # a plain notice, to keep someone from mistaking the cache for a
    # working directory meant to be committed
    if written:
        io.open(os.path.join(target_root, "README-CACHE.md"), "w",
                encoding="utf-8", newline="\n").write(
            "# 这是可丢弃的工作副本,不是真相\n\n"
            "- 真相在中心 Memory 空间;这里随时可删、不备份、不进 git。\n"
            "- 改动要生效,**必须经 `memory_doc_write` 回中心** —— 直接改这里不会有任何效果。\n"
            "- 换机零迁移:重新下发即可。\n\n"
            "见 `docs/design/1-citizens/bodies.md` §6。\n")
    return {"project_ref": "project://%s" % project, "root": target_root,
            "files": len(written), "units": wanted}
