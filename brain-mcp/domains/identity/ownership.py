"""brain-mcp · tenancy/ownership — **上游拥有的资源**的归属旁表(实施计划 W2)。

## 为什么不直接给记录加一个 `owner` 字段

有些资源的真相源不在 OC 手里:
  · **cron job** —— 真相源是 hermes-agent 的 `cron.jobs`(`jobs.json`),
    webui 与 OC 是两个**平级消费者**;上游的 `create_job()` 只收七个参数。

Card/DAG 不用本旁表：它们在 OC Backlog，owner 由 WorkItem 绑定派生。

给上游的数据结构塞一个 OC 私有字段,会破 ADR 0033 的反腐层纪律(「全 OC 只有
`hermes_native` 认识 Hermes 的包」),而且上游一次升级就可能把它洗掉 —— 那时归属**静默丢失**,
表现为"我的定时任务全不见了",且没有任何报错指向根因。

所以归属落**OC 自己的旁表**:`(kind, id) → owner`。上游随便怎么改,归属都在。

## 落点与平台表同级

物理地址由 Storage Catalog 的 `platform.ownership` 提供。它是**跨用户**的事实
(谁拥有什么),不能住在任何一个 principal scope 里 —— 住进去那个用户就能改别人的归属。

## 语义

- `owner_of(kind, id)` → `str | None`。**None = 未归属**,不是"属于创始人"。
  调用方据此决定处置(通常是:不出现在任何人的列表里)。这条不能松:
  一旦把未归属兜底成某个人，写入契约的错误就会被静默掩盖。
- `claim` 幂等;`release` 用于资源被删时清账,不清也只是留一条孤儿记录(无害)。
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

# 已知的资源族。**闭集** —— 新增一族要显式加进来,免得拼写错造出一个谁也读不到的命名空间。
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
    """归属者 id,**未归属返回 None**(不是创始人,见模块 docstring)。"""
    return _load()["own"].get(_key(kind, resource_id)) or None


def owned_by(kind, resource_id, owner):
    """这个资源是不是 `owner` 的。未归属 → False(谁都不是)。"""
    who = owner_of(kind, resource_id)
    return bool(who) and who == str(owner or "")


def claim(kind, resource_id, owner):
    """记一条归属。幂等;同 id 重复 claim 会**覆盖**(资源被删后 id 复用的场景)。"""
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
    """资源没了就清账。清不掉只是留一条孤儿记录,无害 —— 故失败静默。"""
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
    """某个用户在某一族里拥有的全部 id。"""
    prefix = _check_kind(kind) + ":"
    who = str(owner or "")
    return sorted(key[len(prefix):] for key, value in _load()["own"].items()
                  if key.startswith(prefix) and value == who)


def filter_mine(kind, records, owner, id_key="id"):
    """把一批上游记录滤成"我的"。未归属的一律滤掉(不猜)。"""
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
