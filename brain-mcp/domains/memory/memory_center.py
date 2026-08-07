"""brain-mcp · native/memory/memory_center —— 中心 Memory 空间的**业务层**。

设计见 [`docs/design/memory-plane.md`](../../../docs/design/memory-plane.md)。

## 它管什么

`memory_space` 管**布局**(路径怎么拼、ref 怎么解),本模块管**业务**:
谁能看、谁能写、写进去合不合契约。引擎(Basic Memory)管**索引**,在 `bm_engine`。
三层分开是刻意的 —— 换引擎只动第三层。

## 两根轴,别合并(ADR 0091 §2)

| 轴 | 落在 | 语义 | 本模块怎么用 |
|---|---|---|---|
| **owner** | 每篇 frontmatter 的 `owner` | 这篇是**谁写的** | 只记录 + 写侧判 |
| **visibility** | `project.members` | 谁能**看**这个项目 | 读写都先过它 |

**可见性判据不另写第二份** —— 复用 `workitem_dispatch.OwnerResolver` 已经在用的
`projects_registry.members_of()`,与 `work_next` / 快照裁剪同一条规则。
在这里另写一份,就会出现"手读得到但座舱看不见"这种最难查的不一致。

## fail-closed 同貌

看不见 · 不存在 · 语法不合 —— 三者一律 `MemoryNotFound`。
能区分"没有这个项目"与"有但不给你看"本身就是一条信息泄漏(同 `scope.py` 纪律)。
⚠️ 但**读门本身坏了 ≠ 对象不存在**:那是部署故障,原样上抛。
"""
import io
import os

from ports import PortSet
import memory_space as SPACE

MAX_BYTES = 262144          # 单次读上限,与 context_reader 的 byte budget 同量级
MAX_WRITE_BYTES = 1048576   # 单篇正文上限:1 MiB。超了大概率是把二进制/日志当正文写
_PORTS = PortSet(project_members=lambda slug: [])


def register_project_members(fn):
    _PORTS.configure(project_members=fn)


class MemoryError_(Exception):
    """基类。刻意不叫 `MemoryError`(那是 Python 内建的 OOM 异常)。"""


class MemoryNotFound(MemoryError_):
    """缺席 / 无权 / 语法不合 —— 三者同貌(ADR 0078)。"""


class MemoryRejected(MemoryError_):
    """契约不过(frontmatter / 体积 / 单元名)。**与 not_found 不同貌**是对的:
    这条是调用方自己写错了,告诉他错在哪不泄漏任何别人的东西。"""


# ── 可见性 ───────────────────────────────────────────────────────────────────

def _members_of(slug):
    try:
        return (_PORTS.get("project_members") or (lambda _slug: []))(str(slug or "")) or []
    except Exception:  # noqa: BLE001 —— 声明层读不到 = 判不出,不猜
        return []


def can_see(project, principal):
    """`principal` 能不能看这个项目的 Memory。

    三档,与 `workitem_dispatch.visible()` 的第 ②③ 档逐字同构:
      · 匿名 → 一律不可见
      · 声明了 `members` → 必须在里面
      · **没声明 `members` → 可见**(声明期的留白不是拒绝,0091 §2)

    ⚠️ 第三档是刻意的:今天 5 个声明项目里 0 个写了 `members`,读成空集会让
    每个项目的 Memory 对所有人消失。想隔离就去项目声明里写 `members` —— 一处声明立刻生效。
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


# ── 读 ───────────────────────────────────────────────────────────────────────

def read(ref, principal, *, byte_budget=MAX_BYTES):
    """`work://<project>/<unit>[/<file>]` → 正文(或目录清单)。

    目录 ref 返回**清单**,文件 ref 返回**正文** —— 与 `context_reader._work_ref` 同形,
    因为它们读的是同一批文件;那边是 MCP Resource 面,这边是业务面。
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
        # ⚠️ 两侧都过 `realpath`:`SPACE.resolve()` 走 `Path.resolve()`(会展开 Windows 的
        #    8.3 短名与符号链接),而 `iter_documents` 走 `os.walk` 的原始拼接 ——
        #    不归一就会在**恰好含短名的路径上**静默返回空清单(temp 目录就是这种)。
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


# ── 写 ───────────────────────────────────────────────────────────────────────

def _render(front, body):
    import yaml
    ordered = {k: front[k] for k in SPACE.FRONTMATTER_KEYS if k in front}
    ordered.update({k: v for k, v in front.items() if k not in ordered})
    head = yaml.safe_dump(ordered, allow_unicode=True, sort_keys=False).rstrip("\n")
    return "---\n%s\n---\n\n%s" % (head, body.lstrip("\n"))


def write(ref, principal, *, body, front=None, engine=None):
    """写一篇。**owner 由调用者身份决定,不由入参自称。**

    这是 `tenancy.md` §7 那条教训的直接应用:会话工具原本把 owner 作为调用方传参,
    修法是**把参数删掉**而不是加校验 —— 加了校验参数还在,签名仍然诱导下一个人照抄。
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
    front["owner"] = who                     # ← 永远盖掉入参,见 docstring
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


# ── 搜 ───────────────────────────────────────────────────────────────────────

def search(query, principal, *, project=None, limit=20, engine=None):
    """全文搜。结果**逐条过可见性** —— 引擎不认识 owner,闸在这一层(memory-plane §5 边界一)。"""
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


# ── 单元 ─────────────────────────────────────────────────────────────────────

def create_unit(project, unit, principal, *, engine=None):
    """建一个单期 Context 单元(目录骨架)。幂等。"""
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


# ── 手侧 cache 下发 ──────────────────────────────────────────────────────────

def cache_dir(project, unit=None, base=None):
    """手侧可丢弃工作副本的落点。

    **名字里带 `cache` 是刻意的** —— 目录名要自己说出它不是真相。
    此前那个位置叫 `~/.oc/work`,而"work"读起来像"我的工作在这儿",于是它
    真的变成了手侧第一份不可重建的真相(ADR 0096 的已知代价)。改名不是洁癖:
    一个叫 cache 的目录,人不会犹豫要不要删。
    """
    root = base or os.environ.get("OC_CACHE_ROOT") or os.path.join(
        os.path.expanduser("~"), ".oc", "cache")
    parts = [os.path.abspath(os.path.expanduser(root)), str(project)]
    if unit:
        parts.append(str(unit))
    return os.path.join(*parts)


def export_cache(project, principal, *, unit=None, base=None):
    """把这个 principal 看得见的单元下发成本地 cache。

    **按可见性下发,不是全量拷贝** —— 中心按 `project.members` 判,手上因此
    物理上就不存在别人的东西。这是"暴露机被攻陷也没有真相"那条的兑现方式。

    幂等:整份覆盖。cache 是可丢弃的,没有"合并本地改动"这回事 ——
    本地改动要生效必须经 `memory_doc_write` 回中心(memory-plane.md §6)。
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
    # 一张说明牌,防止有人把 cache 当成可提交的工作目录。
    if written:
        io.open(os.path.join(target_root, "README-CACHE.md"), "w",
                encoding="utf-8", newline="\n").write(
            "# 这是可丢弃的工作副本,不是真相\n\n"
            "- 真相在中心 Memory 空间;这里随时可删、不备份、不进 git。\n"
            "- 改动要生效,**必须经 `memory_doc_write` 回中心** —— 直接改这里不会有任何效果。\n"
            "- 换机零迁移:重新下发即可。\n\n"
            "见 `docs/design/memory-plane.md` §6。\n")
    return {"project_ref": "project://%s" % project, "root": target_root,
            "files": len(written), "units": wanted}
