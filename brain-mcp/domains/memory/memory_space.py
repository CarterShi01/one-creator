"""brain-mcp · native/memory/memory_space —— 中心 Memory 空间的**唯一**路径解析站点。

设计见 [`docs/design/memory-plane.md`](../../../docs/design/memory-plane.md)。

## 它是什么

`storage-plane.md` 的第 ③ 格:tier1 单期 Context 与 tier3 项目长期记忆合并成的一个
**中心化 markdown 空间**。全 OC 只有本模块知道它的物理布局 —— 其余模块一律
`import memory_space` 取路径,不自己拼。与 `hermes_native` 收口 `kanban_db`、
`oc_store` 收口 `oc.db` 是同一条纪律(ADR 0033)。

## 布局

    <center>/memory/
      <project>/                          tier3 · 项目长期
        *.md
      <project>/<wi_id>-<slug>/           tier1 · 单期 Context
        context/{spec,plan,acceptance}.md
        reports/<role>/*.md
        outputs/
        artifact-index.yaml
      _global/                            跨项目:global-notes · 共享 resources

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


class MemorySpaceError(ValueError):
    pass


def root():
    """中心 Memory 根。`OC_MEMORY_ROOT` > `<HERMES_HOME>/memory` > 仓内兜底。

    ⚠️ **不经 `home_for(principal)`** —— 这是刻意的,不是漏接。Memory 是中心化的:
    一个部署一个空间,按 project 切、不按 user 切(见模块 docstring 第 3 条)。
    与 `oc_store.db_path()` 的按家分区**方向不同**,别照抄。
    """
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
    return os.path.join(root(), slug)


def global_dir():
    return os.path.join(root(), GLOBAL_SPACE)


ARCHIVE_DIR = "_archive"      # 下划线开头 → `is_unit` 认不出 → `units()` 天然不列它


def archive_dir(project):
    """`<project>/_archive` —— 退役单元的去处。"""
    return os.path.join(project_dir(project), ARCHIVE_DIR)


def unit_dir(project, unit):
    """单元目录。**活的优先,归档的兜底,都没有就给活的位置**(建单元时要用)。

    ★ 归档之后 ref 仍然解析得到(ADR 0096「ref 是身份」):
    `work://<project>/<unit>` 在关单前后指向同一份内容,只是内容搬到了 `_archive/` 下。
    这条兜底是「板会真的消失」与「ref 恒定」两个要求能同时成立的原因 ——
    少了它,关一次单就把那件活的历史 ref 全部打成死链。
    """
    if not is_unit(unit):
        raise MemorySpaceError("bad unit: %r" % unit)
    live = os.path.join(project_dir(project), unit)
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
    live = os.path.join(project_dir(project), unit)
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
        candidate.relative_to(Path(root()).resolve())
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
    base = root() if project is None else project_dir(project)
    if not os.path.isdir(base):
        return
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for name in sorted(filenames):
            if not (name.endswith(".md") or name == ARTIFACT_INDEX):
                continue
            full = os.path.join(dirpath, name)
            yield full, os.path.relpath(full, base).replace(os.sep, "/")


def units(project):
    """某项目下的全部单期单元名。"""
    base = project_dir(project)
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
