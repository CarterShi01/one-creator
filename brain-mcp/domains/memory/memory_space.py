"""brain-mcp - native/memory/memory_space: the single path-resolution
site for the central memory space.

## What this is

Cell three of the storage-plane design: tier-1 single-episode Context
and tier-3 long-term project memory merged into one centralized
markdown space. This module owns Memory ref and traversal semantics;
the physical address is injected by the composition layer from the
top-level storage catalog. Every other module imports this one to
resolve paths, never assembling one independently — the same discipline
already applied to a native module owning the kanban database and a
store module owning the shared database.

## Layout

    <storage>/durable/git/
      projects/<project>/memory/               tier 3, long-term per project
        *.md
      projects/<project>/work/<wi_id>-<slug>/  tier 1, single-episode Context
        context/{spec,plan,acceptance}.md
        reports/<role>/*.md
        outputs/
        artifact-index.yaml
      global/memory/                           cross-project: global notes, shared resources

A real Brain server always configures and activates a storage root
environment variable. This module's local-directory fallback when
unwired only serves explicit unit tests — it's never a production
compatibility path, a dual-read path, or a rollback path.

## Three consequences of centralization — don't reason from the old model

1. Location is a constant, not state. An older set of fields —
   locations, shared-at, shared-revision, and a sharing-required check —
   lost their reason to exist once centralized, and were removed. Any
   field asking "which machine is this on" should never come back.
2. A hand only ever has a disposable cache, never ground truth —
   carrying the word cache in its name is deliberate.
3. It's never partitioned by home. Unlike the shared database, memory
   is partitioned by project, with ownership carried in each
   document's own frontmatter and visibility governed by a project's
   members. Partitioning by owner instead would make two members of the
   same project unable to see each other's conclusions — cutting the
   whole point of compounding shared knowledge in half.

"""
import io
import os
import re
from pathlib import Path

# an underscore-prefixed name, the same convention used elsewhere: it's
# never any real project's name, and a project slug's own pattern
# forbids a leading underscore, so a collision with a real project is
# structurally impossible
GLOBAL_SPACE = "_global"

UNIT_DIR = "context"
REPORTS_DIR = "reports"
OUTPUTS_DIR = "outputs"
ARTIFACT_INDEX = "artifact-index.yaml"

# a unit name is a work-item-id-slug pair. Deliberately permissive,
# since the slug is derived from a title — only control characters and
# path separators are blocked
_UNIT = re.compile(r"^wi_[a-z0-9][a-z0-9._-]{0,126}$")
_PROJECT = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")

TIERS = (1, 3)
FRONTMATTER_KEYS = ("doc", "tier", "owner", "workitem_ref")

# the physical-address port must be injected as one complete unit —
# never allowing a half-migrated state where project memory has cut
# over but work units are still landing under the old root
_STORAGE = {}


class MemorySpaceError(ValueError):
    pass


def register_storage_locations(*, projects_root, project_memory, global_memory,
                               work_units, work_unit):
    """Inject the complete Storage location graph from the composition root."""
    ports = {
        "projects_root": projects_root,
        "project_memory": project_memory,
        "global_memory": global_memory,
        "work_units": work_units,
        "work_unit": work_unit,
    }
    if not all(callable(fn) for fn in ports.values()):
        raise MemorySpaceError("storage location ports must all be callable")
    _STORAGE.clear()
    _STORAGE.update(ports)


def storage_managed():
    return bool(_STORAGE)


def root():
    """The root of the whole project collection. Comes from the storage
    catalog once storage is wired in; otherwise an isolated test must
    pin it explicitly.

    Deliberately doesn't go through a per-principal home resolution —
    this is intentional, not an oversight. Memory is centralized: one
    deployment, one space, partitioned by project, never by user, per
    the module docstring's third point above. This runs the opposite
    direction from a database module's own per-home partitioning
    elsewhere — don't copy that pattern here.
    """
    if _STORAGE:
        return os.fspath(_STORAGE["projects_root"]())
    override = os.environ.get("OC_MEMORY_ROOT")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    raise MemorySpaceError(
        "Storage locations are not configured; set OC_MEMORY_ROOT only for an isolated test")


def is_unit(name):
    return bool(_UNIT.fullmatch(str(name or "")))


def project_dir(project):
    slug = str(project or "")
    if not _PROJECT.fullmatch(slug):
        raise MemorySpaceError("bad project slug: %r" % project)
    if _STORAGE:
        return os.fspath(_STORAGE["project_memory"](slug))
    return os.path.join(root(), slug)


def global_dir():
    if _STORAGE:
        return os.fspath(_STORAGE["global_memory"]())
    return os.path.join(root(), GLOBAL_SPACE)


ARCHIVE_DIR = "_archive"      # a leading underscore means the unit
# check doesn't recognize it, so a live listing naturally excludes it


def work_units_dir(project):
    slug = str(project or "")
    if not _PROJECT.fullmatch(slug):
        raise MemorySpaceError("bad project slug: %r" % project)
    if _STORAGE:
        return os.fspath(_STORAGE["work_units"](slug))
    return project_dir(slug)


def archive_dir(project):
    """The retirement destination for a unit — where an archived unit lands."""
    return os.path.join(work_units_dir(project), ARCHIVE_DIR)


def unit_dir(project, unit):
    """A unit's directory. The live location takes priority, falling back to
    the archived one; if neither exists, returns the live location —
    used when creating a unit.

    A ref still resolves after archiving, since ref is identity: a work
    ref points to the same content before and after closing, only the
    content itself moved under the archive directory. This fallback is
    the reason "a board genuinely disappears" and "a ref stays constant"
    can both hold true at once — without it, closing a work item once
    would turn every historical ref to that work into a dead link.
    """
    if not is_unit(unit):
        raise MemorySpaceError("bad unit: %r" % unit)
    live = (os.fspath(_STORAGE["work_unit"](project, unit)) if _STORAGE
            else os.path.join(work_units_dir(project), unit))
    if os.path.isdir(live):
        return live
    archived = os.path.join(archive_dir(project), unit)
    if os.path.isdir(archived):
        return archived
    return live


def archive_unit(project, unit):
    """Moves a whole unit into the archive directory — retirement on close.

    This is the actual point where "a board genuinely disappears" gets
    delivered: a live listing only ever lists live directories, so once
    moved, an unbounded board listing can no longer find it at all — a
    dead board genuinely exits every hot path, rather than relying on a
    compensation layer to filter it out the way the old backend had to.

    Idempotent: already sitting in the archive location returns
    immediately. A name collision at the destination never overwrites
    and raises loudly instead — a unit's directory is that work's entire
    output, and silently overwriting it would mean destroying history.
    """
    if not is_unit(unit):
        raise MemorySpaceError("bad unit: %r" % unit)
    live = (os.fspath(_STORAGE["work_unit"](project, unit)) if _STORAGE
            else os.path.join(work_units_dir(project), unit))
    dest_root = archive_dir(project)
    dest = os.path.join(dest_root, unit)
    if os.path.isdir(dest) and not os.path.isdir(live):
        return {"ok": True, "already": True, "path": dest}
    if not os.path.isdir(live):
        return {"ok": False, "error": "no such unit: %s/%s" % (project, unit)}
    if os.path.exists(dest):
        raise MemorySpaceError(
            "归档位已被占用:%s —— 不覆盖(单元目录是那件活的全部产物)" % dest)
    os.makedirs(dest_root, exist_ok=True)
    os.rename(live, dest)
    return {"ok": True, "path": dest}


def unit_ref(project, unit):
    """Converts to a work ref — identity, constant regardless of state."""
    return "work://%s/%s" % (project, unit)


# ref to path, and back

def parse_work_ref(ref):
    """Parses a work ref into its project, unit, and relative-path components.

    Malformed syntax, or a path containing a parent-directory sequence,
    returns None. This is a second, separate gate from a similarly-named
    ref parser elsewhere, not a duplicate of it: that one guards syntax
    against a registry allowlist; this one guards layout — unit naming
    and traversal. Both stay in place; neither can be dropped without
    losing coverage.
    """
    text = str(ref or "").strip()
    if not text.startswith("work://"):
        return None
    rest = text[len("work://"):]
    if "?" in rest or "#" in rest:
        return None
    segments = [seg for seg in rest.split("/")]
    if len(segments) < 2 or any(seg in ("", "..", ".") for seg in segments):
        return None
    project, unit, relative = segments[0], segments[1], "/".join(segments[2:])
    if not _PROJECT.fullmatch(project) or not is_unit(unit):
        return None
    return project, unit, relative


def resolve(ref):
    """Converts a work ref into an absolute path — existence is never
    guaranteed; an invalid ref returns None.

    A second layer against traversal uses real-path resolution plus a
    relative-to check, the same pattern used by an equivalent safe-file
    function elsewhere. The syntax layer already lives in the ref
    parser above; the two layers stack without either being redundant.
    """
    parsed = parse_work_ref(ref)
    if parsed is None:
        return None
    project, unit, relative = parsed
    base = Path(unit_dir(project, unit)).resolve()
    candidate = (base / relative).resolve() if relative else base
    try:
        candidate.relative_to(base)
    except ValueError:
        return None
    return str(candidate)


# ── frontmatter ──────────────────────────────────────────────────────────────

_FM = re.compile(r"\A---\n(.*?)\n---\n?", re.S)


def read_frontmatter(path):
    """Reads a markdown file's YAML frontmatter; returns an empty dict when
absent or unreadable, never raising."""
    try:
        text = io.open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return {}
    match = _FM.match(text)
    if not match:
        return {}
    try:
        import yaml
        loaded = yaml.safe_load(match.group(1))
    except Exception:  # noqa: BLE001 — malformed frontmatter shouldn't
    # crash the whole read
        return {}
    return loaded if isinstance(loaded, dict) else {}


def frontmatter_errors(front):
    """The contract validation from the memory-plane design. Returns a list
of error strings; empty means it passed."""
    errors = []
    if not isinstance(front, dict):
        return ["frontmatter must be a mapping"]
    doc = front.get("doc")
    if not isinstance(doc, str) or not doc.strip():
        errors.append("doc is required")
    tier = front.get("tier")
    if tier not in TIERS:
        errors.append("tier must be one of %s" % (TIERS,))
    owner = front.get("owner")
    if not isinstance(owner, str) or not owner.strip():
        errors.append("owner is required")
    ref = front.get("workitem_ref")
    if tier == 1:
        # tier 1 is single-episode and must anchor back to a real piece
        # of work; without that, a harvest pass has no way to judge
        # whether it should be retired
        if not isinstance(ref, str) or not ref.startswith("workitem://"):
            errors.append("tier 1 requires workitem_ref (workitem://<project>/<id>)")
    elif ref is not None and not (isinstance(ref, str) and ref.startswith("workitem://")):
        errors.append("workitem_ref must be a workitem:// ref when present")
    return errors


def owner_of(path):
    """Who wrote this document. Returns an empty string when unresolvable,
never defaulting to the founder — the same discipline followed by an
ownership-resolution function elsewhere."""
    return str(read_frontmatter(path).get("owner") or "")


def tier_of(path):
    value = read_frontmatter(path).get("tier")
    return value if value in TIERS else None


# traversal

def iter_documents(project=None):
    """Yields (abs_path, rel_path) pairs; project=None means the whole
space. Only yields markdown files and the artifact index."""
    if not _STORAGE:
        roots = [(root() if project is None else project_dir(project), "")]
    elif project is not None:
        roots = [(project_dir(project), ""), (work_units_dir(project), "")]
    else:
        roots = [(global_dir(), GLOBAL_SPACE)]
        for slug in projects():
            roots.extend([(project_dir(slug), slug), (work_units_dir(slug), slug)])
    seen = set()
    for base, prefix in roots:
        if not os.path.isdir(base):
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
            for name in sorted(filenames):
                if not (name.endswith(".md") or name == ARTIFACT_INDEX):
                    continue
                full = os.path.join(dirpath, name)
                real = os.path.realpath(full)
                if real in seen:
                    continue
                seen.add(real)
                rel = os.path.relpath(full, base).replace(os.sep, "/")
                yield full, "/".join(part for part in (prefix, rel) if part)


def units(project):
    """Every single-episode unit name under one project."""
    base = work_units_dir(project)
    if not os.path.isdir(base):
        return []
    return sorted(name for name in os.listdir(base)
                  if is_unit(name) and os.path.isdir(os.path.join(base, name)))


def projects():
    """Which projects exist in the space, excluding the global namespace."""
    base = root()
    if not os.path.isdir(base):
        return []
    return sorted(name for name in os.listdir(base)
                  if name != GLOBAL_SPACE and _PROJECT.fullmatch(name)
                  and os.path.isdir(os.path.join(base, name)))
