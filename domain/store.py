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
import re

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
    hit, end_of_list, top_level = None, len(lines), 0
    for i in range(start, len(lines)):
        if _is_top_key(lines[i]):
            end_of_list = i
            break
        if lines[i].startswith("- "):                 # 零缩进 = 目标列表自己的项
            top_level += 1
        if lines[i].rstrip("\n") == f"- {id_key}: {name}":
            hit = i

    # ★ 格式闸:**零缩进列表项的条数必须等于解析出来的条目数**
    #   (lane-b 2026-08-10 报的基座缺陷,判据换过一次 —— 见下)。
    #
    # 本函数定位既有条目靠一次**精确、零缩进**的匹配。列表项若有缩进它永不命中,
    # 于是走「新增」分支、在末尾追加一个零缩进块 —— 产出**不可解析的 YAML**。
    # 那是把两件不同的事(条目不存在 / 文件格式不受支持)混为一谈,而且不报错。
    #
    # ⚠️ **不能靠"有没有缩进的 `- `"来判**:条目**内部**的嵌套列表
    # (`ledger:` 下面那些)天然就是缩进的 `- `,那样会误伤。缩进在这里是二义的。
    # 改用**结构比对**:数零缩进的 `- ` 行,与 YAML 解析出的条目数对不上,
    # 就说明这个文件的顶层项不全是顶格 —— 那才是真正不受支持的那件事。
    #
    # 今天兜底的是 `Citizen.upsert` 写后 revalidate + 整文件回滚,所以后果是
    # 「每次写必失败」而非落盘损坏 —— **但那道兜底是下游的**:哪个公民将来声明了
    # 空 revalidate,坏 YAML 就会落盘。所以要在这里挡。
    #
    # 受影响的真实文件:`infra/core/{machines,hands,components}.yaml` 与
    # `architecture/core/{axes,vocabulary}.yaml` 都是 2 缩进(两者今天 mutations 均为空,
    # 所以碰不到;谁给它们加写口就会踩)。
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
    """一个 YAML 文件里的一个顶层列表,按 `key` 字段索引。

    `version_key` / `siblings` 描述**这个文件的容器形状**。默认是 goal/project 的
    形状(`{version, <一个列表>}`),但那不是普遍的:

      · `architecture/core/*.yaml` 用 `schema_version`;
      · `vocabulary.yaml` **一个文件两个列表**(`node_kinds` + `edge_rels`),
        彼此是对方的 sibling;
      · `axes.yaml` 除 `axes` 外还有一个 `card_domain_axis` 映射。

    原来这三样都会被 `document_errors()` 判成「有未声明顶层字段」/「缺 version」——
    那是把打样期两个文件的形状当成了契约(2026-08-10 · A-4 撞上)。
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

    # ── 写 ───────────────────────────────────────────────────────────────
    def lock(self, key=None):
        """按**目标文件**分闸(ADR 0097 W6)。共享一份声明文件的写必须整体互斥。

        `key` 收下但忽略 —— 接口与 `YamlDir` 统一,让 `Citizen.upsert` 不必分支。
        这边一份共享文件,**按 key 分闸是错的**(两个 slug 会同时改同一个文件)。
        """
        return _atomic.file_lock(self.path + ".lock")

    def snapshot(self, key=None):
        with open(self.path, encoding="utf-8") as stream:
            return stream.read()

    def restore(self, text, key=None):
        """整文件回滚 —— 校验红了不留半成品。"""
        _atomic.write_text(self.path, text)
        self.invalidate()

    def write_entry(self, name, entry, expected=None):
        """文本手术 + 原子写。返回是否新增。**调用方负责持锁。**

        `expected` 收下但忽略 —— 接口与 `InjectedStore` 统一。文件 store 的互斥
        靠 `lock()` + 整文件回滚,不需要行级 CAS;**声明它是为了让 `Citizen` 不必分支**。
        """
        original = self.snapshot()
        new_text, created = upsert_entry(original, self.list_key, name, entry, self.key)
        _atomic.write_text(self.path, new_text)
        self.invalidate()
        return created


class YamlDir:
    """一个**目录**,每个实例一份 `<key>.yaml`,文档本身就是条目(扁平映射)。

    `project/core/` 是这一形态:`idea-factory.yaml` · `one-creator.yaml` … 每份一个项目,
    外加 `labels.yaml`(值域登记表)与 `project.schema.json` —— **后两个不是实例,必须排除**。

    ## 与 `YamlList` 的两处根本不同

    ① **条目边界 == 文件边界**,所以不需要文本手术:重写这一条 = 重写这个文件。
    ② 代价是**手写注释会被吃掉**。这是 `appliers._apply_project` 的**既有行为**
       (它写 `header + yaml.safe_dump(data)`),迁移期逐字节保留 ——
       但它与 `YamlList` 保注释的行为**不一致**,是一处真欠账:
       今天 `project/core/idea-factory.yaml` 里那段手写的「★ 归属领域」注释,
       只要有人跑一次 `project_upsert` 就会消失。修它属于「补齐」,不属于迁移。

    ## 锁的粒度

    **按单个文件分闸** —— 不同 slug 互不阻塞(同 `_apply_project` 的 `_target_lock(path)`)。
    这与 `YamlList` 相反:那边一份共享文件,必须整体互斥。
    """

    def __init__(self, directory, key="slug", exclude=(), header=None, env=None):
        self._declared = directory
        self._env = env
        self.key = key
        self.exclude = frozenset(exclude)
        self.header = header            # (key, entry) -> str,给 provenance 头用

    @property
    def path(self):
        return _resolve(self._declared, self._env)

    def path_for(self, key):
        return os.path.join(self.path, "%s.yaml" % key)

    # ── 读 ───────────────────────────────────────────────────────────────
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
        """全部实例(list[dict]),**按文件名排序** —— 次序必须稳定,否则派生物会抖。"""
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
        """容器级契约:每份文件必须是 object,且它的 key 必须与文件名一致。

        第二条是 `YamlList` 没有的问题 —— 那边条目没有独立身份,这边**文件名也是身份**,
        两个身份对不上时按哪个算?不许出现这种情况。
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

    # ── 写 ───────────────────────────────────────────────────────────────
    def lock(self, key=None):
        if key is None:
            raise StoreError("YamlDir 的锁必须按 key 分闸(不同实例互不阻塞)")
        return _atomic.file_lock(self.path_for(key) + ".lock")

    def snapshot(self, key=None):
        """不存在返回 None —— 新建时没有可回滚的旧内容,这不是错误。"""
        path = self.path_for(key)
        if not os.path.isfile(path):
            return None
        with open(path, encoding="utf-8") as stream:
            return stream.read()

    def restore(self, text, key=None):
        path = self.path_for(key)
        if text is None:
            if os.path.isfile(path):
                os.remove(path)                    # 新建失败 → 连文件一起撤掉
        else:
            _atomic.write_text(path, text)
        self.invalidate()

    def write_entry(self, name, entry, header=None, expected=None):
        """整文件重写(条目边界 == 文件边界)。返回是否新增。**调用方负责持锁。**

        `expected` 同 `YamlList`:收下但忽略,接口统一用。

        ⚠️ **主键要写回文档且排在最前。** `Citizen.upsert` 传进来的 `entry` 是**不含主键**的
        (那边 key 由 `render_entry` 补)。这边文档本身就是条目,主键不写回去,
        下次 `read()` 就认不出它是谁 —— `document_errors` 那条「文件名也是身份」
        正是为这种情况准备的。排最前是为了与 `_apply_project` 的 `{"slug": slug, …}` 同序。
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
    """**实现由运行期注入**的 store —— truth 不在 git 里的公民用它。

    ## 为什么不是 `SqliteStore`

    摸排 §3.1 写「workitem 要 `SqliteStore`」。读完才发现那个名字承诺错了东西:
    workitem 的 truth 是 `$HERMES_HOME/oc.db` —— **按 principal 分库**、带 WAL、
    带写时导出、**5 张表共用一个 kernel**(`brain-mcp/kernel/oc_store.py`)。
    把那套搬进 `domain/` 会让声明层依赖 sqlite + tenancy + 导出机制,
    **违反 ADR 0103 ⑥「声明层零新依赖(stdlib + PyYAML)」这条硬约束**。

    > 判据:**truth 在不在仓里?** 在 → store 自带实现(`YamlList`/`YamlDir`);
    > 不在 → **只声明契约,实现注入**。

    ## 它沿用同一套 store 接口,所以 `Citizen` 一行不用改

    `read / lock / snapshot / restore / write_entry` 五件套的语义对文件与对数据库
    是同构的 —— 只是「快照」从**文件文本**变成**那一行**:

        YamlList     snapshot(key) → 整个文件的文本      restore → 写回文本
        InjectedStore snapshot(key) → 那一行的 dict       restore → 写回那一行

    这是 S1 冻结之后第三个样本没有逼base 改形状的原因:接口本来就抽对了。

    ## CAS 落到 DB,不在这一层做 check-then-act

    `write_entry(key, entry, expected=)` 把期望版本**传下去**,由实现在一条
    SQL 里比对(`WorkItemStore.replace(ref, doc, expected_revision)` 就是这么做的)。
    只在 `_begin_write` 里比一次是 check-then-act,两个并发写会都通过。
    """

    def __init__(self, name, key="ref"):
        self.name = name
        self.key = key
        self._impl = None

    # ── 注入 ─────────────────────────────────────────────────────────────
    def bind(self, impl):
        """brain-mcp 在 composition root 注入实现。

        `impl` 要提供:`rows()` · `get_row(key)` · `put_row(key, entry, expected)` ·
        `lock(key)`(可选,不给就用进程内锁)。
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
        """给返回值里的 `file` 字段用。数据库没有"文件",给个可读的标识。"""
        return getattr(self._impl, "label", None) or ("store://%s" % self.name)

    # ── 读 ───────────────────────────────────────────────────────────────
    def read(self):
        return list(self.impl.rows())

    def document_errors(self):
        """容器级契约:数据库自己保证 schema,这里无可校验的"文档形状"。"""
        return []

    def invalidate(self):
        invalidate = getattr(self._impl, "invalidate", None)
        if invalidate:
            invalidate()

    # ── 写 ───────────────────────────────────────────────────────────────
    def lock(self, key=None):
        own = getattr(self._impl, "lock", None)
        if own:
            return own(key)
        # 实现没给锁 → 用进程内锁兜底。**不是跨进程互斥** ——
        # 真正的互斥应由实现(DB 事务)提供,这里只防同进程内的交错。
        return _atomic.file_lock(os.path.join(
            os.path.expanduser("~"), ".oc-injected-%s.lock" % self.name))

    def snapshot(self, key=None):
        """回滚基准 = **那一行**(不存在返回 None,与 `YamlDir` 同义)。"""
        return self.impl.get_row(key)

    def restore(self, value, key=None):
        self.impl.put_row(key, value, expected=None)

    def write_entry(self, name, entry, expected=None):
        """返回是否新增。`expected` 是 CAS 期望值,由实现在一条语句里比对。"""
        return self.impl.put_row(name, entry, expected=expected)


class BodyFile:
    """公民的**长正文侧车** —— `<dir>/<key>.md`,与声明行一一对应,**可缺席**。

    ## 它不是 store,是 store 的伴生物

    `team/core/roles/*.md` 一度被当成「第三种 store」(摸排 §3.1 那样写的),
    读完内容才发现不是:**声明在 `roster.yaml`,md 只是那一条的正文**。
    实测 39 份 md 全是 roster 45 条的子集,**零孤儿** —— 它没有独立身份,
    所以不该有自己的 `Citizen`。

    判据:**能不能脱离声明行单独存在?** 不能 → 侧车,不是 store。

    ## 为什么正文不做成一个普通字段

    ① 它是 markdown 不是 YAML 标量,塞进声明行会让 `roster.yaml` 变成一坨墙;
    ② 它有自己的 frontmatter(角色的 `persona`/`version`、skill 的 `license` …),
       那是**正文的元数据**,不是声明字段;
    ③ 缺席是**合法**的 —— 45 条 role 里 6 条没有正文(`goal-manager` 等新角色)。
       字段模型里"缺席合法"要靠 `| None`,而这里缺席意味着"这个角色还没写 prompt",
       是一种状态不是一个空值。

    ## ⚠️ 已知的一处不一致(不是本类的问题)

    `team/core/skills/*.md` 有 **4 份孤儿**(`deploy-beijing-exposed` ·
    `learn-from-*` 三份)—— 有正文却没在 `catalog.yaml` 登记。
    roles 侧零孤儿,skills 侧有 4 个。**这是 team 迁移时要处置的欠账**,
    本类只如实报出来(`orphans()`),不替它决定。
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
        """有正文的那些 key。目录不存在 → 空集(正文全缺席是合法状态)。"""
        directory = self.path
        if not os.path.isdir(directory):
            return set()
        return {name[:-len(self.suffix)] for name in os.listdir(directory)
                if name.endswith(self.suffix)
                and name[:-len(self.suffix)] not in self.exclude}

    def read(self, key):
        """`(frontmatter dict, 正文)`;文件不存在 → `(None, None)`,**不抛**。

        缺席是合法状态,不是错误 —— 与 `Citizen.get()` 的 fail-loud 刻意不同:
        那个是"你要的东西不在",这个是"这条还没写正文"。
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
        """原子写。`frontmatter` 给了才出 —— 空 frontmatter 与没有不是一回事。"""
        head = ""
        if frontmatter:
            head = "---\n%s---\n" % yaml.safe_dump(
                dict(frontmatter), allow_unicode=True,
                default_flow_style=False, sort_keys=False)
        _atomic.write_text(self.path_for(key), head + (body or ""))

    def orphans(self, declared_keys):
        """有正文却没被声明的 key —— 如实报,不替调用方决定怎么处置。"""
        return sorted(self.keys() - set(declared_keys))

    def missing(self, declared_keys):
        """被声明却没有正文的 key。**不是错误**,是"还没写"。"""
        return sorted(set(declared_keys) - self.keys())


class YamlDoc:
    """一个文件就是一份**单例文档**(如 `goal/core/focus.yaml`)—— 没有主键、没有列表。

    ## 写的形状与列表型不同

    列表型 store 的写是「在一堆条目里 upsert 一条」;单例文档的写是
    **「patch 这一份文档的若干字段」**。所以它没有 `write_entry(key, …)`,
    只有 `patch(changes)`。对应的操作 kind 是 `@document`(lane-b 007 请求 C)。

    ## 为什么不做成"只有一个条目的 YamlList"

    那会逼 `focus.yaml` 长出一个假主键,而它本来就没有身份 ——
    「当前焦点」全系统只有一份。假主键会让 `focus://<什么>` 这种 ref 变得可想象,
    那是发明了一个不存在的概念。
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
        """容器级契约:根必须是 object。单例文档没有 `version`/列表那两条。"""
        document = self.read()
        if not isinstance(document, dict):
            return ["%s 根必须是 object" % os.path.relpath(self.path, REPO)]
        return []

    # ── 写 ───────────────────────────────────────────────────────────────
    def lock(self, key=None):
        return _atomic.file_lock(self.path + ".lock")

    def snapshot(self, key=None):
        with open(self.path, encoding="utf-8") as stream:
            return stream.read()

    def restore(self, text, key=None):
        """整文件回滚 —— 与 `YamlList` 同款,校验红了不留半成品。"""
        _atomic.write_text(self.path, text)
        self.invalidate()

    def patch(self, changes, order=()):
        """把若干字段 patch 进这份文档。**调用方负责持锁。**

        ⚠️ **它吃注释。** 单例文档没有"条目边界",文本手术无处下刀 ——
        `safe_dump` 整份重写是唯一选择。`focus.yaml` 今天有 5 行头注释,
        第一次经工具写就会没。这是**已知代价**,写在这里而不是让它悄悄发生;
        要保住就得给它一份 header(同 `YamlDir`)。
        """
        document = dict(self.read())
        document.update({k: v for k, v in changes.items() if v is not None})
        ordered = {k: document[k] for k in order if k in document}
        ordered.update({k: v for k, v in document.items() if k not in ordered})
        _atomic.write_text(self.path, yaml.safe_dump(
            ordered, allow_unicode=True, default_flow_style=False, sort_keys=False))
        self.invalidate()
        return ordered
