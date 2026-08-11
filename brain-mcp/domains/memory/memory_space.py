"""brain-mcp · native/memory/memory_space —— 中心 Memory 空间的**唯一**路径解析站点。

设计见 [`docs/design/memory-plane.md`](../../../docs/design/memory-plane.md)。

## 它是什么

`storage-plane.md` 的第 ③ 格:tier1 单期 Context 与 tier3 项目长期记忆合并成的一个
**中心化 markdown 空间**。本模块拥有 Memory ref/遍历语义；物理地址由组装层注入顶层
Storage Catalog。其余模块一律 `import memory_space` 取路径,不自己拼。与
`hermes_native` 收口 `kanban_db`、`oc_store` 收口 `oc.db` 是同一条纪律(ADR 0033)。

## 布局

    <storage>/durable/git/
      projects/<project>/memory/          tier3 · 项目长期
        *.md
      projects/<project>/work/<wi_id>-<slug>/  tier1 · 单期 Context
        context/{spec,plan,acceptance}.md
        reports/<role>/*.md
        outputs/
        artifact-index.yaml
      global/memory/                      跨项目:global-notes · 共享 resources

未配置 `OC_STORAGE_ROOT` 时保留旧 `<HERMES_HOME>/memory` 解析，只服务迁移窗口与独立测试；
这是启动时二选一，不双读、不双写。生产切换由 app/wiring 一次性注入整组地址。

## 中心化的三个后果(别按旧模型推理)

1. **位置是常量,不是状态。** ADR 0096 那套 `locations[]`/`shared_at`/`shared_revision`/
   `sharing_required()` 在中心化之后失去存在理由,已随 storage-convergence M3 删除。
   任何"这份在哪台机上"的字段都不该复活。
2. **手侧只有可丢弃 cache**(`~/.oc/cache/`),不是真相 —— 名字里带 `cache` 是刻意的。
3. **它不按 home 分家。** 与 `oc.db` 不同:Memory 按 **project** 切目录,归属靠每篇
   frontmatter 的 `owner`,可见性靠 `project.members`。按 owner 切目录会让同项目两个成员
   的结论互相看不见 —— 那正好把"复利"减半(memory-plane.md §3)。
"""
import io
import os
import re
from pathlib import Path

# `_global` 前缀下划线,与 `_platform` 同一条纪律:它不是任何项目的名字,
# 且 project slug 的正则不允许下划线开头,故永不可能与真项目撞名。
GLOBAL_SPACE = "_global"

UNIT_DIR = "context"
REPORTS_DIR = "reports"
OUTPUTS_DIR = "outputs"
ARTIFACT_INDEX = "artifact-index.yaml"

# 单元名 = `<wi_id>-<slug>`。刻意宽(slug 由标题派生),只挡控制字符与路径分隔。
_UNIT = re.compile(r"^wi_[a-z0-9][a-z0-9._-]{0,126}$")
_PROJECT = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")

TIERS = (1, 3)
FRONTMATTER_KEYS = ("doc", "tier", "owner", "workitem_ref")

# 物理地址端口必须整组注入，禁止 project memory 已切而 work unit 仍落旧根的半切状态。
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
    """项目集合根。Storage 已接线时来自 Catalog；否则走 legacy Memory 根。

    ⚠️ **不经 `home_for(principal)`** —— 这是刻意的,不是漏接。Memory 是中心化的:
    一个部署一个空间,按 project 切、不按 user 切(见模块 docstring 第 3 条)。
    与 `oc_store.db_path()` 的按家分区**方向不同**,别照抄。
    """
    if _STORAGE:
        return os.fspath(_STORAGE["projects_root"]())
    override = os.environ.get("OC_MEMORY_ROOT")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    home = os.environ.get("HERMES_HOME")
    if not home:
        here = os.path.dirname(os.path.abspath(__file__))
        home = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(here))),
                            "hermes-home")
    return os.path.join(os.path.abspath(os.path.expanduser(home)), "memory")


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


ARCHIVE_DIR = "_archive"      # 下划线开头 → `is_unit` 认不出 → `units()` 天然不列它


def work_units_dir(project):
    slug = str(project or "")
    if not _PROJECT.fullmatch(slug):
        raise MemorySpaceError("bad project slug: %r" % project)
    if _STORAGE:
        return os.fspath(_STORAGE["work_units"](slug))
    return project_dir(slug)


def archive_dir(project):
    """`<work-units>/<project>/_archive` —— 退役单元的去处。"""
    return os.path.join(work_units_dir(project), ARCHIVE_DIR)


def unit_dir(project, unit):
    """单元目录。**活的优先,归档的兜底,都没有就给活的位置**(建单元时要用)。

    ★ 归档之后 ref 仍然解析得到(ADR 0096「ref 是身份」):
    `work://<project>/<unit>` 在关单前后指向同一份内容,只是内容搬到了 `_archive/` 下。
    这条兜底是「板会真的消失」与「ref 恒定」两个要求能同时成立的原因 ——
    少了它,关一次单就把那件活的历史 ref 全部打成死链。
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
    """把一个单元整体移进 `_archive/` —— 关单退役(ADR 0110 ①)。

    这是「板会真的消失」的兑现点:`units()` 只列活目录,所以搬完之后
    `known_boards()` 再也扫不到它,死板**真的**退出所有热路径 ——
    而不是像 Hermes 那样只能靠 `live_boards()` 那层补偿去过滤。

    **幂等**:已经在归档位就直接返回。目标已存在(重名)时**不覆盖、响亮报错** ——
    单元目录是那件活的全部产物,静默覆盖等于销毁历史。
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
    """→ `work://<project>/<unit>` —— **身份**,恒定不变。"""
    return "work://%s/%s" % (project, unit)


# ── ref ⇄ 路径 ───────────────────────────────────────────────────────────────

def parse_work_ref(ref):
    """`work://<project>/<unit>[/<relative>]` → `(project, unit, relative)`。

    不合语法 / 带 `..` → `None`。**与 `context/api.py::parse_ref` 是两道,不是一道**:
    那边守语法(注册表白名单),这边守布局(单元名 + 穿越)。两道都在,少一道都不减。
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
    """`work://…` → 绝对路径(**不保证存在**);不合法 → `None`。

    穿越用 `Path.resolve()` + `relative_to()` 兜第二道 —— 与 `context_reader._safe_file`
    同款。语法那道已在 `parse_work_ref`,两道叠加不减。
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
    """读 markdown 的 YAML frontmatter;没有 / 读不了 → `{}`(不抛)。"""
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
    except Exception:  # noqa: BLE001 —— 坏 frontmatter 不该让整次读崩
        return {}
    return loaded if isinstance(loaded, dict) else {}


def frontmatter_errors(front):
    """`memory-plane.md` §4 的契约校验。返回错误串列表(空 = 过)。"""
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
        # tier1 = 单期,必须锚回一件活;否则收割时无从判断它该不该退役。
        if not isinstance(ref, str) or not ref.startswith("workitem://"):
            errors.append("tier 1 requires workitem_ref (workitem://<project>/<id>)")
    elif ref is not None and not (isinstance(ref, str) and ref.startswith("workitem://")):
        errors.append("workitem_ref must be a workitem:// ref when present")
    return errors


def owner_of(path):
    """这篇是谁写的。**判不出返回 `""`,不兜底给创始人** —— 同 `ownership.owner_of` 纪律。"""
    return str(read_frontmatter(path).get("owner") or "")


def tier_of(path):
    value = read_frontmatter(path).get("tier")
    return value if value in TIERS else None


# ── 遍历 ─────────────────────────────────────────────────────────────────────

def iter_documents(project=None):
    """产出 `(abs_path, rel_path)`;`project=None` = 全空间。只出 `.md` 与 artifact-index。"""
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
    """某项目下的全部单期单元名。"""
    base = work_units_dir(project)
    if not os.path.isdir(base):
        return []
    return sorted(name for name in os.listdir(base)
                  if is_unit(name) and os.path.isdir(os.path.join(base, name)))


def projects():
    """空间里有哪些项目(不含 `_global`)。"""
    base = root()
    if not os.path.isdir(base):
        return []
    return sorted(name for name in os.listdir(base)
                  if name != GLOBAL_SPACE and _PROJECT.fullmatch(name)
                  and os.path.isdir(os.path.join(base, name)))
