"""Persistence backends for first-class citizens.

Two shapes are enough:

    YamlList("declarations/goals.yaml", "goals") one top-level list in one file,
                                                indexed by key
    YamlDoc("declarations/focus.yaml")           one file is one singleton document

Writes are text surgery, never a yaml round-trip: `safe_load` + `safe_dump` would
eat the hundreds of comment lines in catalog / roster / goals.yaml that carry the
design reasoning. The accepted cost is that inline comments on the *one* updated
entry are lost, which is visible in the diff and caught by review.

List items must be at zero indentation (`- slug:` flush left). An indented item
is never matched, so upsert takes the insert branch and duplicates the entry.
Do not reformat these files.

stdlib + yaml + `domain/atomic_file.py`. Never import brain-mcp.
"""
import copy
import os
import re

import yaml

from . import atomic_file as _atomic

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class StoreError(RuntimeError):
    """Write failed, or the declaration file has the wrong shape. Never degrade
    silently: if it cannot be written, say so loudly."""


# ── Text surgery ────────────────────────────────────────────────────────────

def render_entry(name, entry, id_key="name"):
    """Entry dict → YAML list-item text (`- <id_key>: X` first, the rest indented 2).

    `id_key` lets one piece of text surgery serve several tables: team's roster
    keys on `name`, goal's goals.yaml on `slug`.
    """
    d = {id_key: name}
    d.update({k: v for k, v in entry.items() if k != id_key})
    body = yaml.safe_dump(d, allow_unicode=True, default_flow_style=False,
                          sort_keys=False).rstrip("\n")
    return "".join(("- " if i == 0 else "  ") + ln + "\n"
                   for i, ln in enumerate(body.split("\n")))


def upsert_entry(text, list_key, name, entry, id_key="name"):
    """Upsert one `- <id_key>: <name>` entry inside the `<list_key>:` list, keeping
    the comments in the rest of the file.

    Returns `(new text, was inserted)`.
    """
    lines = text.splitlines(keepends=True)
    start = None
    for i, ln in enumerate(lines):
        if ln.rstrip("\n") == f"{list_key}:":
            start = i + 1
            break
    if start is None:
        raise StoreError(f"声明文件里找不到 `{list_key}:` 段")

    def _is_top_key(ln):
        return bool(ln.strip()) and ln[0] not in (" ", "-", "#")

    block = render_entry(name, entry, id_key)
    hit, end_of_list, top_level = None, len(lines), 0
    for i in range(start, len(lines)):
        if _is_top_key(lines[i]):
            end_of_list = i
            break
        if lines[i].startswith("- "):                 # zero indent = an item of the target list
            top_level += 1
        if lines[i].rstrip("\n") == f"- {id_key}: {name}":
            hit = i

    # Format gate: the number of zero-indent list items must equal the number of
    # entries YAML parsed.
    #
    # Locating an existing entry is an exact zero-indent match. An indented item
    # never matches, so the insert branch appends a zero-indent block and produces
    # unparseable YAML — conflating "entry does not exist" with "file format
    # unsupported", silently.
    #
    # Don't judge by "is there an indented `- `": nested lists *inside* an entry are
    # naturally indented `- `, so indentation is ambiguous here. Compare structure
    # instead — a mismatch means this file's top-level items are not all flush
    # left, which is the genuinely unsupported case.
    #
    # `Citizen.upsert`'s post-write revalidate plus whole-file rollback happens to
    # catch this downstream today, so the symptom is "every write fails" rather
    # than corruption — but that backstop is downstream, and a citizen declaring
    # an empty revalidate would persist broken YAML. Block it here.
    #
    # Files at 2-space indent today: `infra/core/{machines,hands,components}.yaml`
    # and `architecture/core/{axes,vocabulary}.yaml`. Their mutations are empty,
    # so nothing reaches this; adding a write port to them would.
    try:
        parsed = (yaml.safe_load(text) or {}).get(list_key) or []
    except yaml.YAMLError as error:
        raise StoreError("声明文件解析不了:%s" % error) from error
    if len(parsed) != top_level:
        raise StoreError(
            "`%s:` 有 %d 条,但只有 %d 条是**零缩进**列表项 —— 本函数只支持顶格列表项。\n"
            "  零缩进是保注释文本手术的硬前提,写在 goal/core/*.yaml 与 roster.yaml 的文件头。\n"
            "  要给这个文件加写口,先把列表项改成顶格,或给它换一种 store。"
            % (list_key, len(parsed), top_level))

    if hit is None:                                   # insert at the end of the list
        return "".join(lines[:end_of_list]) + block + "".join(lines[end_of_list:]), True

    stop = end_of_list                                # existing: replace the whole block
    for j in range(hit + 1, end_of_list):
        if lines[j].startswith("- ") or _is_top_key(lines[j]):
            stop = j
            break
    return "".join(lines[:hit]) + block + "".join(lines[stop:]), False


# ── Backends ────────────────────────────────────────────────────────────────

_CACHE = {}


def _abs(path):
    return path if os.path.isabs(path) else os.path.join(REPO, path)


def _stat_key(path):
    """mtime + size as the cache key, as in the OC App WorkItem repository."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size)


OVERRIDE_FLAG = "OC_ALLOW_DECL_OVERRIDE"


def _resolve(path, env):
    """Declaration source path. An `env` redirect only takes effect when explicitly
    enabled.

    The redirect exists so tests can run fixtures through the path that is
    actually registered. It is fail-closed because these paths are also the write
    paths (`Citizen.upsert` lands here): a typo'd environment variable in
    production silently rewriting where declarations land would be a disaster.
    """
    if not env:
        return _abs(path)
    target = os.environ.get(env)
    if not target:
        return _abs(path)
    if os.environ.get(OVERRIDE_FLAG) != "1":
        raise StoreError("%s 需要 %s=1 才生效(声明源重定向 fail-closed)" % (env, OVERRIDE_FLAG))
    return os.path.abspath(os.path.expanduser(target))


class YamlList:
    """One top-level list in one YAML file, indexed by the `key` field.

    `version_key` / `siblings` describe *this file's* container shape. The default
    is goal/project's shape (`{version, <one list>}`), which is not universal:

      · `architecture/core/*.yaml` uses `schema_version`;
      · `vocabulary.yaml` holds two lists in one file (`node_kinds` +
        `edge_rels`), each the other's sibling;
      · `axes.yaml` carries a `card_domain_axis` mapping besides `axes`.

    Without these, `document_errors()` would report all three as having
    undeclared top-level fields or a missing version.
    """

    def __init__(self, path, list_key, key="slug", env=None,
                 version_key="version", siblings=()):
        self._declared = path
        self._env = env
        self.list_key = list_key
        self.key = key
        self.version_key = version_key
        self.siblings = tuple(siblings)

    @property
    def path(self):
        return _resolve(self._declared, self._env)

    # ── Read ─────────────────────────────────────────────────────────────
    def _cache_key(self):
        return ("list", self.path, self.list_key, self.key)

    def document(self):
        """An isolated copy of the raw YAML document. The cache never hands a mutable
        object to a caller."""
        stat = _stat_key(self.path)
        cache_key = self._cache_key()
        hit = _CACHE.get(cache_key)
        if hit and hit[0] == stat:
            return copy.deepcopy(hit[1])
        if stat is None:
            raise StoreError("声明源不存在:%s" % self.path)
        with open(self.path, encoding="utf-8") as stream:
            document = yaml.safe_load(stream)
        _CACHE[cache_key] = (stat, document)
        return copy.deepcopy(document)

    def read(self):
        """All raw rows. mtime-cached, because dereferencing calls it many times."""
        document = self.document()
        if not isinstance(document, dict):
            return []
        rows = [dict(r) for r in (document.get(self.list_key) or []) if isinstance(r, dict)]
        return rows

    def document_errors(self, *, version=1, min_items=1):
        """Strict container-level contract: the root-object constraints."""
        document = self.document()
        label = os.path.relpath(self.path, REPO)
        if not isinstance(document, dict):
            return ["%s 根必须是 object" % label]
        errors = []
        allowed = {self.version_key, self.list_key, *self.siblings}
        extra = sorted(set(document) - allowed)
        if extra:
            errors.append("%s 有未声明顶层字段:%s" % (label, extra))
        if self.version_key not in document:
            errors.append("%s 缺 %s" % (label, self.version_key))
        elif (not isinstance(document[self.version_key], int)
              or isinstance(document[self.version_key], bool)
              or document[self.version_key] != version):
            errors.append("%s %s 必须恒为 %s" % (label, self.version_key, version))
        if self.list_key not in document:
            errors.append("%s 缺 %s" % (label, self.list_key))
            return errors
        rows = document[self.list_key]
        if not isinstance(rows, list):
            errors.append("%s.%s 必须是 array" % (label, self.list_key))
            return errors
        if len(rows) < min_items:
            errors.append("%s.%s 至少 %s 项" % (label, self.list_key, min_items))
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                errors.append("%s.%s[%d] 必须是 object" % (label, self.list_key, index))
        return errors

    def invalidate(self):
        _CACHE.pop(self._cache_key(), None)

    # ── Write ────────────────────────────────────────────────────────────
    def lock(self, key=None):
        """Lock per target *file*: writes sharing one declaration file must be mutually
        exclusive as a whole.

        `key` is accepted and ignored, so the interface matches `YamlDir` and
        `Citizen.upsert` needs no branch. Locking per key would be wrong here —
        two slugs would edit the same file concurrently.
        """
        return _atomic.file_lock(self.path + ".lock")

    def snapshot(self, key=None):
        with open(self.path, encoding="utf-8") as stream:
            return stream.read()

    def restore(self, text, key=None):
        """Whole-file rollback: a failed validation leaves nothing half-written."""
        _atomic.write_text(self.path, text)
        self.invalidate()

    def write_entry(self, name, entry, expected=None):
        """Text surgery plus atomic write. Returns whether it inserted. The caller
        holds the lock.

        `expected` is accepted and ignored, so the interface matches
        `InjectedStore`. File stores get mutual exclusion from `lock()` plus
        whole-file rollback and need no row-level CAS; it is declared only so
        `Citizen` needs no branch.
        """
        original = self.snapshot()
        new_text, created = upsert_entry(original, self.list_key, name, entry, self.key)
        _atomic.write_text(self.path, new_text)
        self.invalidate()
        return created


class YamlDir:
    """A directory holding one `<key>.yaml` per instance; the document *is* the
    entry (a flat mapping).

    `project/core/` has this shape: one file per project, plus `labels.yaml` and
    `project.schema.json`, which are not instances and must be excluded.

    Two fundamental differences from `YamlList`:

    1. Entry boundary == file boundary, so no text surgery is needed: rewriting
       the entry is rewriting the file.
    2. The cost is that hand-written comments are eaten — this writes
       `header + yaml.safe_dump(data)`. That is inconsistent with `YamlList`
       keeping comments, and is a known debt: a hand-written comment in
       `project/core/*.yaml` disappears the first time `project_upsert` runs.

    Lock granularity is per file, so different slugs never block each other. The
    opposite of `YamlList`, where one shared file forces whole-file exclusion.
    """

    def __init__(self, directory, key="slug", exclude=(), header=None, env=None):
        self._declared = directory
        self._env = env
        self.key = key
        self.exclude = frozenset(exclude)
        self.header = header            # (key, entry) -> str, for the provenance header

    @property
    def path(self):
        return _resolve(self._declared, self._env)

    def path_for(self, key):
        return os.path.join(self.path, "%s.yaml" % key)

    # ── Read ─────────────────────────────────────────────────────────────
    def _files(self):
        directory = self.path
        if not os.path.isdir(directory):
            raise StoreError("声明源目录不存在:%s" % directory)
        return sorted(
            os.path.join(directory, name)
            for name in os.listdir(directory)
            if name.endswith(".yaml") and name[:-5] not in self.exclude)

    def _cache_key(self):
        return ("dir", self.path, self.key)

    def read(self):
        """All instances, sorted by filename: the order must be stable or derived
        artifacts churn."""
        files = self._files()
        stat = tuple((p, _stat_key(p)) for p in files)
        cache_key = self._cache_key()
        hit = _CACHE.get(cache_key)
        if hit and hit[0] == stat:
            return copy.deepcopy(hit[1])
        rows = []
        for path in files:
            with open(path, encoding="utf-8") as stream:
                document = yaml.safe_load(stream)
            if isinstance(document, dict):
                rows.append(document)
        _CACHE[cache_key] = (stat, rows)
        return copy.deepcopy(rows)

    def document_errors(self):
        """Container contract: each file must be an object whose key matches the
        filename.

        The second half does not arise in `YamlList`, where entries have no
        independent identity. Here the filename is also identity, and there is no
        answer to which one wins when they disagree.
        """
        errors = []
        for path in self._files():
            label = os.path.relpath(path, REPO)
            with open(path, encoding="utf-8") as stream:
                document = yaml.safe_load(stream)
            if not isinstance(document, dict):
                errors.append("%s 根必须是 object" % label)
                continue
            stem = os.path.basename(path)[:-5]
            if document.get(self.key) != stem:
                errors.append("%s 的 %s=%r 与文件名 %r 不一致(文件名也是身份)"
                              % (label, self.key, document.get(self.key), stem))
        return errors

    def invalidate(self):
        _CACHE.pop(self._cache_key(), None)

    # ── Write ────────────────────────────────────────────────────────────
    def lock(self, key=None):
        if key is None:
            raise StoreError("YamlDir 的锁必须按 key 分闸(不同实例互不阻塞)")
        return _atomic.file_lock(self.path_for(key) + ".lock")

    def snapshot(self, key=None):
        """None when absent: on create there is no old content to roll back to, which is
        not an error."""
        path = self.path_for(key)
        if not os.path.isfile(path):
            return None
        with open(path, encoding="utf-8") as stream:
            return stream.read()

    def restore(self, text, key=None):
        path = self.path_for(key)
        if text is None:
            if os.path.isfile(path):
                os.remove(path)                    # failed create: remove the file too
        else:
            _atomic.write_text(path, text)
        self.invalidate()

    def write_entry(self, name, entry, header=None, expected=None):
        """Whole-file rewrite (entry boundary == file boundary). Returns whether it
        inserted. The caller holds the lock.

        `expected` is accepted and ignored, as in `YamlList`.

        The primary key must be written back into the document, first. The `entry`
        `Citizen.upsert` passes in does not contain it (there `render_entry` adds
        it), and here the document is the entry: without the key written back, the
        next `read()` cannot tell which instance it is. First, to keep field order
        stable.
        """
        path = self.path_for(name)
        created = not os.path.isfile(path)
        document = {self.key: name}
        document.update({k: v for k, v in entry.items() if k != self.key})
        body = yaml.safe_dump(document, allow_unicode=True,
                              default_flow_style=False, sort_keys=False)
        prefix = header if header is not None else (
            self.header(name, entry) if self.header else "")
        _atomic.write_text(path, prefix + body)
        self.invalidate()
        return created


class InjectedStore:
    """A store whose implementation is injected at runtime, for citizens whose truth
    does not live in git.

    Not a `SqliteStore`: workitem's truth is `$HERMES_HOME/oc.db` — one database
    per principal, WAL, export-on-write, five tables sharing one kernel. Pulling
    that into `domain/` would make the declaration layer depend on sqlite,
    tenancy and the export mechanism, breaking its zero-new-dependency
    constraint (stdlib + PyYAML).

    > Criterion: is the truth in the repo? Yes → the store carries its own
    > implementation (`YamlList`/`YamlDir`). No → declare the contract only and
    > inject the implementation.

    It reuses the same store interface, so `Citizen` needs no change. The five
    operations mean the same thing for a file and for a database; only "snapshot"
    differs, from file text to that one row:

        YamlList      snapshot(key) → the whole file's text   restore → write text
        InjectedStore snapshot(key) → that row's dict          restore → write row

    CAS is pushed down to the database rather than done here:
    `write_entry(key, entry, expected=)` passes the expected version down so the
    implementation compares it in one SQL statement. Comparing only in
    `_begin_write` is check-then-act, and two concurrent writes would both pass.
    """

    def __init__(self, name, key="ref"):
        self.name = name
        self.key = key
        self._impl = None

    # ── Injection ────────────────────────────────────────────────────────
    def bind(self, impl):
        """brain-mcp injects the implementation at the composition root.

        `impl` must provide `rows()`, `get_row(key)`,
        `put_row(key, entry, expected)` and optionally `lock(key)`; without the
        last one an in-process lock is used.
        """
        self._impl = impl
        return self

    @property
    def impl(self):
        if self._impl is None:
            raise StoreError(
                "%s 的 store 实现未注入 —— truth 不在仓里的公民,实现由 brain-mcp 提供"
                "(ADR 0103:声明层不自带 sqlite)" % self.name)
        return self._impl

    @property
    def path(self):
        """For the `file` field in return values. A database has no file, so give a
        readable identifier."""
        return getattr(self._impl, "label", None) or ("store://%s" % self.name)

    # ── Read ─────────────────────────────────────────────────────────────
    def read(self):
        return list(self.impl.rows())

    def document_errors(self):
        """Container contract: the database enforces its own schema, so there is no
        document shape to validate here."""
        return []

    def invalidate(self):
        invalidate = getattr(self._impl, "invalidate", None)
        if invalidate:
            invalidate()

    # ── Write ────────────────────────────────────────────────────────────
    def lock(self, key=None):
        own = getattr(self._impl, "lock", None)
        if own:
            return own(key)
        # No lock from the implementation: fall back to an in-process lock. This
        # is not cross-process exclusion — real exclusion comes from the
        # implementation's transactions; this only prevents in-process interleaving.
        return _atomic.file_lock(os.path.join(
            os.path.expanduser("~"), ".oc-injected-%s.lock" % self.name))

    def snapshot(self, key=None):
        """The rollback baseline is that row; None when absent, as in `YamlDir`."""
        return self.impl.get_row(key)

    def restore(self, value, key=None):
        restore = getattr(self.impl, "restore_row", None)
        if restore:
            return restore(key, value)
        self.impl.put_row(key, value, expected=None)

    def write_entry(self, name, entry, expected=None):
        """Returns whether it inserted. `expected` is the CAS expectation, compared by
        the implementation in one statement."""
        return self.impl.put_row(name, entry, expected=expected)


class InjectedDocumentStore:
    """Adapt one fixed repository row to the singleton Document store contract."""

    def __init__(self, name, key="current"):
        self.name = name
        self.key = key
        self._rows = InjectedStore(name, key="id")

    def bind(self, impl):
        self._rows.bind(impl)
        return self

    @property
    def path(self):
        return self._rows.path

    def read(self):
        row = self._rows.impl.get_row(self.key)
        if row is None:
            raise StoreError("%s singleton is missing" % self.name)
        return {key: value for key, value in row.items()
                if key not in ("id", "owner_ref", "revision", "created_at", "updated_at")}

    def document_errors(self):
        return []

    def invalidate(self):
        self._rows.invalidate()

    def lock(self, key=None):
        return self._rows.lock(self.key)

    def snapshot(self, key=None):
        return self._rows.impl.get_row(self.key)

    def restore(self, value, key=None):
        return self._rows.impl.restore_row(self.key, value)

    def patch(self, changes, order=()):
        old = self._rows.impl.get_row(self.key)
        if old is None:
            raise StoreError("%s singleton is missing" % self.name)
        document = dict(old)
        document.update({key: value for key, value in changes.items() if value is not None})
        document["revision"] = int(old["revision"]) + 1
        from datetime import datetime, timezone
        document["updated_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        self._rows.impl.put_row(self.key, document, expected=int(old["revision"]))
        return self.read()


class BodyFile:
    """A citizen's long-body sidecar: `<dir>/<key>.md`, one per declaration row, and
    optionally absent.

    Not a store but a store's companion. The declaration lives in the YAML; the md
    is only that row's body. Criterion: can it exist without the declaration row?
    No → sidecar, not a store, and it gets no `Citizen` of its own.

    The body is not an ordinary field because it is markdown rather than a YAML
    scalar; it has its own frontmatter, which is metadata *of the body*, not
    declaration fields; and absence is legal and means "no prompt written yet",
    a state rather than an empty value.

    Bodies with no declaration are reported by `orphans()` rather than decided
    here.
    """

    _FRONTMATTER = re.compile(r"^---\n(.*?)\n---\n?", re.S)

    def __init__(self, directory, suffix=".md", exclude=(), env=None):
        self._declared = directory
        self._env = env
        self.suffix = suffix
        self.exclude = frozenset(exclude)

    @property
    def path(self):
        return _resolve(self._declared, self._env)

    def path_for(self, key):
        return os.path.join(self.path, "%s%s" % (key, self.suffix))

    def keys(self):
        """Keys that have a body. A missing directory yields the empty set, since all
        bodies being absent is a legal state."""
        directory = self.path
        if not os.path.isdir(directory):
            return set()
        return {name[:-len(self.suffix)] for name in os.listdir(directory)
                if name.endswith(self.suffix)
                and name[:-len(self.suffix)] not in self.exclude}

    def read(self, key):
        """`(frontmatter dict, body)`; `(None, None)` when the file is absent, no raise.

        Absence is a legal state, deliberately unlike `Citizen.get()`'s fail-loud:
        that means "what you asked for is not there", this means "this row has no
        body yet".
        """
        path = self.path_for(key)
        if not os.path.isfile(path):
            return None, None
        with open(path, encoding="utf-8") as stream:
            text = stream.read()
        match = self._FRONTMATTER.match(text)
        if not match:
            return {}, text
        return (yaml.safe_load(match.group(1)) or {}), text[match.end():]

    def write(self, key, body, frontmatter=None):
        """Atomic write. `frontmatter` is emitted only when given: an empty frontmatter
        is not the same as none."""
        head = ""
        if frontmatter:
            head = "---\n%s---\n" % yaml.safe_dump(
                dict(frontmatter), allow_unicode=True,
                default_flow_style=False, sort_keys=False)
        _atomic.write_text(self.path_for(key), head + (body or ""))

    def orphans(self, declared_keys):
        """Keys with a body but no declaration. Reported, not decided."""
        return sorted(self.keys() - set(declared_keys))

    def missing(self, declared_keys):
        """Keys declared with no body. Not an error — not written yet."""
        return sorted(set(declared_keys) - self.keys())


class YamlDoc:
    """One file is one singleton document (e.g. `goal/core/focus.yaml`): no primary
    key, no list.

    Writing has a different shape from the list stores. There the write is "upsert
    one entry among many"; here it is "patch some fields of this one document", so
    there is no `write_entry(key, …)`, only `patch(changes)`. The matching
    operation kind is `@document`.

    Not modelled as a one-entry `YamlList`, which would force a fake primary key
    onto a thing that has no identity — there is exactly one current focus. A fake
    key would make refs like `focus://<something>` imaginable, inventing a concept
    that does not exist.
    """

    def __init__(self, path, env=None):
        self._declared = path
        self._env = env

    @property
    def path(self):
        return _resolve(self._declared, self._env)

    def read(self):
        stat = _stat_key(self.path)
        cache_key = ("doc", self.path)
        hit = _CACHE.get(cache_key)
        if hit and hit[0] == stat:
            return copy.deepcopy(hit[1])
        if stat is None:
            raise StoreError("声明源不存在:%s" % self.path)
        with open(self.path, encoding="utf-8") as stream:
            doc = yaml.safe_load(stream) or {}
        _CACHE[cache_key] = (stat, doc)
        return copy.deepcopy(doc)

    def invalidate(self):
        _CACHE.pop(("doc", self.path), None)

    def document_errors(self):
        """Container contract: the root must be an object. A singleton document has
        neither the `version` nor the list constraint."""
        document = self.read()
        if not isinstance(document, dict):
            return ["%s 根必须是 object" % os.path.relpath(self.path, REPO)]
        return []

    # ── Write ────────────────────────────────────────────────────────────
    def lock(self, key=None):
        return _atomic.file_lock(self.path + ".lock")

    def snapshot(self, key=None):
        with open(self.path, encoding="utf-8") as stream:
            return stream.read()

    def restore(self, text, key=None):
        """Whole-file rollback, as in `YamlList`: a failed validation leaves nothing
        half-written."""
        _atomic.write_text(self.path, text)
        self.invalidate()

    def patch(self, changes, order=()):
        """Patch fields into this document. The caller holds the lock.

        This eats comments. A singleton document has no entry boundary, so text
        surgery has nothing to cut on and `safe_dump` rewriting the whole file is
        the only option: the header comments disappear on the first tool write.
        Keeping them requires giving it a header, as `YamlDir` has.
        """
        document = dict(self.read())
        document.update({k: v for k, v in changes.items() if v is not None})
        ordered = {k: document[k] for k in order if k in document}
        ordered.update({k: v for k, v in document.items() if k not in ordered})
        _atomic.write_text(self.path, yaml.safe_dump(
            ordered, allow_unicode=True, default_flow_style=False, sort_keys=False))
        self.invalidate()
        return ordered
