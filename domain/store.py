"""一级公民的**持久化后端**(ADR 0103)。

两种形态就够了:

    YamlList("goal/core/goals.yaml", "goals")   一个文件里的一个顶层列表,按 key 索引
    YamlDoc("goal/core/focus.yaml")             一个文件就是一份单例文档

## ★ 文本手术是从 `brain-mcp/usecases/appliers.py` 原样搬来的

`_render_team_entry` / `_upsert_yaml_entry` 一个字符没改,唯一的改动是
`raise ingress.Rejected(...)` → `raise StoreError(...)`(`ingress` 属 brain-mcp,
声明层不许依赖它)。

**为什么不能改成 yaml round-trip**(原注释的理由,原样保留):`safe_load` + `safe_dump`
会把 catalog / roster / goals.yaml 里**上百行承载设计理由的注释全部吃掉**。那是不可接受的破坏。
代价:被更新的**那一条**自身的行内注释会丢 —— diff 里看得见,由 review 兜。

⚠️ **列表项必须零缩进**(`- slug:` 顶格)。这条硬前提写在
`goal/core/{areas,goals}.yaml` 与 `team/core/roster.yaml` 的文件头注释里 ——
缩进了就 upsert 不到(会被当成新增,重复一条)。**不要"顺手格式化"这些文件。**

## 依赖面

stdlib + yaml + `domain/atomic_file.py`。不许 import brain-mcp。
"""
import copy
import os

import yaml

from . import atomic_file as _atomic

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class StoreError(RuntimeError):
    """落盘失败 / 声明文件形状不对。**不静默降级** —— 写不进去就响亮地说。"""


# ── 文本手术(自 appliers.py:280-336 原样搬入)────────────────────────────────

def render_entry(name, entry, id_key="name"):
    """条目 dict → YAML 列表项文本(`- <id_key>: X` 打头,其余缩进 2)。

    `id_key` 让同一段文本手术能服务多张表:team 的 roster 用 `name`,
    goal 的 goals.yaml 用 `slug`。
    """
    d = {id_key: name}
    d.update({k: v for k, v in entry.items() if k != id_key})
    body = yaml.safe_dump(d, allow_unicode=True, default_flow_style=False,
                          sort_keys=False).rstrip("\n")
    return "".join(("- " if i == 0 else "  ") + ln + "\n"
                   for i, ln in enumerate(body.split("\n")))


def upsert_entry(text, list_key, name, entry, id_key="name"):
    """在 `<list_key>:` 列表里按 `- <id_key>: <name>` upsert 一条,**保留文件其余部分的注释**。

    返回 `(新文本, 是否新增)`。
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
    hit, end_of_list = None, len(lines)
    for i in range(start, len(lines)):
        if _is_top_key(lines[i]):
            end_of_list = i
            break
        if lines[i].rstrip("\n") == f"- {id_key}: {name}":
            hit = i
    if hit is None:                                   # 新增:插在该列表末尾
        return "".join(lines[:end_of_list]) + block + "".join(lines[end_of_list:]), True

    stop = end_of_list                                # 既有:替换整块
    for j in range(hit + 1, end_of_list):
        if lines[j].startswith("- ") or _is_top_key(lines[j]):
            stop = j
            break
    return "".join(lines[:hit]) + block + "".join(lines[stop:]), False


# ── 后端 ─────────────────────────────────────────────────────────────────────

_CACHE = {}


def _abs(path):
    return path if os.path.isabs(path) else os.path.join(REPO, path)


def _stat_key(path):
    """mtime + size 当缓存键。同 `workitem/api.py` 的既有做法。"""
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size)


OVERRIDE_FLAG = "OC_ALLOW_DECL_OVERRIDE"


def _resolve(path, env):
    """声明源路径。`env` 给的重定向**只在显式放行时生效**。

    为什么要有重定向:测试必须能拿 fixture 跑**真正被注册的那条路径**。
    ADR 0103 之前 `goal_resources.py` 有 `OC_PROJECT_DECL`/`OC_GOAL_FOCUS` 两个口子,
    改走反射后那个能力一度丢了 —— 这里把它补回来,并且补成**通用**的。

    为什么 fail-closed:这些路径**写路径也会用**(`Citizen.upsert` 就落在这里)。
    一个生产环境的环境变量笔误若能静默改写声明落点,那是灾难。
    同 `appliers._project_core_dir()` 的既有纪律:要重定向就得显式按下开关。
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
    """一个 YAML 文件里的一个顶层列表,按 `key` 字段索引。"""

    def __init__(self, path, list_key, key="slug", env=None):
        self._declared = path
        self._env = env
        self.list_key = list_key
        self.key = key

    @property
    def path(self):
        return _resolve(self._declared, self._env)

    # ── 读 ───────────────────────────────────────────────────────────────
    def _cache_key(self):
        return ("list", self.path, self.list_key, self.key)

    def document(self):
        """原始 YAML 文档的隔离副本。缓存永不把可变对象直接交给调用方。"""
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
        """全部原始行(list[dict])。带 mtime 缓存 —— 解引用会把它调用很多次。"""
        document = self.document()
        if not isinstance(document, dict):
            return []
        rows = [dict(r) for r in (document.get(self.list_key) or []) if isinstance(r, dict)]
        return rows

    def document_errors(self, *, version=1, min_items=1):
        """容器级严格契约,对应旧 JSON Schema 的根对象约束。"""
        document = self.document()
        label = os.path.relpath(self.path, REPO)
        if not isinstance(document, dict):
            return ["%s 根必须是 object" % label]
        errors = []
        extra = sorted(set(document) - {"version", self.list_key})
        if extra:
            errors.append("%s 有未声明顶层字段:%s" % (label, extra))
        if "version" not in document:
            errors.append("%s 缺 version" % label)
        elif (not isinstance(document["version"], int)
              or isinstance(document["version"], bool)
              or document["version"] != version):
            errors.append("%s version 必须恒为 %s" % (label, version))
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

    # ── 写 ───────────────────────────────────────────────────────────────
    def lock(self):
        """按**目标文件**分闸(ADR 0097 W6)。共享一份声明文件的写必须整体互斥。"""
        return _atomic.file_lock(self.path + ".lock")

    def snapshot(self):
        with open(self.path, encoding="utf-8") as stream:
            return stream.read()

    def restore(self, text):
        """整文件回滚 —— 校验红了不留半成品。"""
        _atomic.write_text(self.path, text)
        self.invalidate()

    def write_entry(self, name, entry):
        """文本手术 + 原子写。返回是否新增。**调用方负责持锁。**"""
        original = self.snapshot()
        new_text, created = upsert_entry(original, self.list_key, name, entry, self.key)
        _atomic.write_text(self.path, new_text)
        self.invalidate()
        return created


class YamlDoc:
    """一个文件就是一份单例文档(如 `goal/core/focus.yaml`)。当前只读。"""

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
