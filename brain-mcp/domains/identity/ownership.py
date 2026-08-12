"""brain-mcp · tenancy/ownership -- a side table tracking ownership for
**resources owned by an upstream system**.

## Why not just add an `owner` field to the record

Some resources have a source of truth that isn't in OC's hands:
  - **cron job** -- the source of truth is hermes-agent's `cron.jobs`
    (`jobs.json`); webui and OC are two **peer consumers** of it, and
    the upstream `create_job()` only accepts seven parameters.

Card/DAG doesn't need this side table: they live in the OC Backlog, and
owner is derived from the WorkItem binding.

Stuffing an OC-private field into an upstream data structure would
break the anti-corruption-layer discipline (only `hermes_native` is
allowed to know Hermes's package across all of OC), and an upstream
update could wipe that field out at any time -- ownership would then be
**lost silently**, showing up as "all my scheduled jobs disappeared"
with nothing pointing at the root cause.

So ownership lives in **OC's own side table** instead: `(kind, id) ->
owner`. Whatever the upstream does, ownership survives.

## Where it lives

The physical address is provided by the Storage Catalog's
`platform.ownership`, at the same level as the platform tables. It's a
**cross-user** fact (who owns what), so it can't live inside any single
principal's scope -- if it did, that user could edit someone else's
ownership.

## Semantics

- `owner_of(kind, id)` -> `str | None`. **None means unowned**, not
  "owned by the founder." Callers decide how to handle that (usually:
  don't show it in anyone's list). This distinction must never be
  loosened -- treating unowned as "belongs to someone" by default would
  silently paper over a real bug in the write path.
- `claim` is idempotent; `release` cleans up the record when a resource
  is deleted, though failing to clean up just leaves a harmless orphan
  record.
"""
import json
import os
import sys
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import oc_filelock  # noqa: E402
import users_store  # noqa: E402

try:
    import storage_port  # noqa: E402
except ImportError:  # pragma: no cover - standalone legacy CLI only.
    storage_port = None

FILE = "ownership.json"
SCHEMA_VERSION = 1

# The known resource kinds. **A closed set** -- adding a new kind requires explicitly listing it here, so a typo can't silently create a namespace nobody ever reads from.
KINDS = frozenset({"cron", "hand"})


class OwnershipError(RuntimeError):
    pass


def path():
    if storage_port is not None and storage_port.configured():
        return storage_port.location("platform.ownership")
    return os.path.join(users_store.root(), FILE)


def _lock_path():
    return os.path.join(users_store.root(), ".ownership.lock")


def _check_kind(kind):
    value = str(kind or "").strip()
    if value not in KINDS:
        raise OwnershipError("未知资源族:%s(闭集 %s)" % (value, sorted(KINDS)))
    return value


def _load():
    try:
        with open(path(), encoding="utf-8") as stream:
            doc = json.load(stream)
    except (OSError, ValueError):
        return {"schema_version": SCHEMA_VERSION, "own": {}}
    if not isinstance(doc, dict) or not isinstance(doc.get("own"), dict):
        return {"schema_version": SCHEMA_VERSION, "own": {}}
    return doc


def _save(doc):
    directory = users_store.root()
    os.makedirs(directory, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".ownership-", suffix=".json", dir=directory)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(doc, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path())
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _key(kind, resource_id):
    return "%s:%s" % (_check_kind(kind), str(resource_id or "").strip())


def owner_of(kind, resource_id):
    """Owner id, or **None if unowned** (not the founder -- see the module docstring)."""
    return _load()["own"].get(_key(kind, resource_id)) or None


def owned_by(kind, resource_id, owner):
    """Whether this resource belongs to `owner`. Unowned -> False (belongs to no one)."""
    who = owner_of(kind, resource_id)
    return bool(who) and who == str(owner or "")


def claim(kind, resource_id, owner):
    """Records an ownership claim. Idempotent; claiming the same id again **overwrites** the previous owner (covers the case of an id being reused after its resource was deleted)."""
    key = _key(kind, resource_id)
    who = str(owner or "").strip()
    if not who:
        raise OwnershipError("owner 不能为空")
    with oc_filelock.exclusive(_lock_path()):
        doc = _load()
        doc["own"][key] = who
        _save(doc)
    return {"ok": True, "kind": kind, "id": resource_id, "owner": who}


def release(kind, resource_id):
    """Clears the ownership record once its resource is gone. Failing to clear just leaves a harmless orphan record, so failures here are silent."""
    key = _key(kind, resource_id)
    try:
        with oc_filelock.exclusive(_lock_path()):
            doc = _load()
            if key in doc["own"]:
                del doc["own"][key]
                _save(doc)
                return True
    except Exception:  # noqa: BLE001
        pass
    return False


def list_for(kind, owner):
    """All ids a given user owns within one resource kind."""
    prefix = _check_kind(kind) + ":"
    who = str(owner or "")
    return sorted(key[len(prefix):] for key, value in _load()["own"].items()
                  if key.startswith(prefix) and value == who)


def filter_mine(kind, records, owner, id_key="id"):
    """Filters a batch of upstream records down to "mine." Anything unowned is filtered out entirely (never guessed at)."""
    who = str(owner or "")
    if not who:
        return []
    table = _load()["own"]
    prefix = _check_kind(kind) + ":"
    return [r for r in (records or [])
            if table.get(prefix + str((r or {}).get(id_key) or "")) == who]


def selftest():
    import shutil
    ok = []

    def chk(desc, cond, got=None):
        ok.append(bool(cond))
        print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))

    tmp = tempfile.mkdtemp(prefix="oc-own-selftest-")
    saved = os.environ.get("OC_PLATFORM_ROOT")
    os.environ["OC_PLATFORM_ROOT"] = tmp
    try:
        chk("未归属返回 None,**不是**创始人", owner_of("cron", "job-1") is None)
        chk("未归属的 owned_by 对谁都是 False",
            not owned_by("cron", "job-1", "carter") and not owned_by("cron", "job-1", ""))

        claim("cron", "job-1", "carter")
        claim("cron", "job-2", "tseme")
        chk("claim 后读得回", owner_of("cron", "job-1") == "carter")
        chk("claim 幂等", claim("cron", "job-1", "carter")["ok"] and owner_of("cron", "job-1") == "carter")
        chk("owned_by 只对本人为真",
            owned_by("cron", "job-1", "carter") and not owned_by("cron", "job-1", "tseme"))

        chk("list_for 只列自己的", list_for("cron", "carter") == ["job-1"])

        records = [{"id": "job-1"}, {"id": "job-2"}, {"id": "job-orphan"}]
        mine = filter_mine("cron", records, "carter")
        chk("filter_mine 只留自己的", [r["id"] for r in mine] == ["job-1"], mine)
        chk("★ filter_mine 把**未归属**的也滤掉(不猜归属)",
            all(r["id"] != "job-orphan" for r in mine))
        chk("filter_mine 空 owner → 空列表(不是全放行)", filter_mine("cron", records, "") == [])

        chk("release 清账", release("cron", "job-1") and owner_of("cron", "job-1") is None)
        chk("release 不存在的不抛", release("cron", "nope") is False)

        try:
            _check_kind("bogus")
            kind_guarded = False
        except OwnershipError:
            kind_guarded = True
        chk("资源族是闭集(拼错不会造出隐形命名空间)", kind_guarded)

        chk("归属表与用户表同级,不在任何用户家之下",
            os.path.dirname(path()) == os.path.abspath(tmp))
    finally:
        if saved is None:
            os.environ.pop("OC_PLATFORM_ROOT", None)
        else:
            os.environ["OC_PLATFORM_ROOT"] = saved
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\nownership selftest: {sum(ok)} 过 · {len(ok) - sum(ok)} 败")
    return all(ok)


if __name__ == "__main__":
    sys.exit(0 if selftest() else 1)
