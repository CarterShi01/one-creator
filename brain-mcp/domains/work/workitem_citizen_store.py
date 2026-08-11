"""`WorkItem.__store__` 的**实现**(ADR 0103 · A3 · G6)。

`InjectedStore` 只声明契约(`rows` / `get_row` / `put_row` / `lock` / `label`),
truth 在 Storage Catalog 的 `work.runtime-db` 的 `workitem` 表。这个文件是那份契约到
`WorkItemStore` 的适配器 —— **它是全部的适配代码**,不做任何领域判断。

## 为什么要一层适配而不是让 Citizen 直接用 WorkItemStore

两边的形状差三处,而每一处都不该由另一边迁就:

  · **`ref` 不在 manifest 里。** `_decode()` 返回的是 manifest 本身
    (`id` + `project_ref` 拼得出 ref,但不存 ref)。`Citizen` 要 `row[__key__]`,
    所以这里补上 —— 不是往 `oc.db` 里加列。
  · **建与改是两个方法。** store 的 `create(document)` / `replace(ref, doc, expected)`
    契约不同(后者校验 IDENTITY_FIELDS 不变、revision 恰好 +1);
    而 `put_row` 是一个口。用 `expected is None` 分派 —— 这与
    `Citizen.create`(不带 CAS)与 `upsert/transition/append/amend`(带 CAS)
    的调用方式**天然对齐**,不是巧合。
  · **缺失的表达不同。** store 抛 `WorkItemNotFound`,`InjectedStore.snapshot`
    约定「不存在返回 None」(与 `YamlDir` 同义)。

## 不做什么

不缓存、不校验、不改写。校验是 `WorkItemStore.create/replace` 的写时义务
(ADR 0097),再做一遍就是第二份事实源。
"""
from workitem_errors import WorkItemNotFound
import workitem_store


class WorkItemRows:
    """`oc.db:workitem` → `InjectedStore` 的行接口。"""

    label = "storage://work.runtime-db#workitem"

    def __init__(self, store=None):
        self._store = store

    @property
    def store(self):
        # 惰性:`WorkItemStore()` 会解析 home/db 路径,而多家模式下那要逐请求解析。
        # 注册期就构造会把某一次的 principal 定死在进程里。
        return self._store or workitem_store.WorkItemStore()

    def _with_ref(self, manifest, ref):
        return dict(manifest, ref=ref)

    def rows(self):
        store = self.store
        listed = store.list()
        return [self._with_ref(item, store.contract.workitem_ref(
            item["project_ref"], item["id"])) for item in listed["items"]]

    def get_row(self, key):
        try:
            return self._with_ref(self.store.get(key), key)
        except WorkItemNotFound:
            return None

    def put_row(self, key, entry, expected=None):
        """返回**是否新增**。`expected` 分派建/改,并把 CAS 交给 store 在事务里比。

        ⚠️ `ref` 不落库 —— 它是 `Citizen` 的主键视图,不是 manifest 的字段。
        带着它调 `create/replace` 会让 `_validate()` 报「未声明字段」。
        """
        document = {k: v for k, v in entry.items() if k != "ref"}
        if expected is None:
            self.store.create(document)
            return True
        self.store.replace(key, document, expected)
        return False

    def lock(self, key=None):
        """**不给锁** —— 互斥由 `oc.db` 的 `BEGIN IMMEDIATE` 事务提供(ADR 0097)。

        返回一个 no-op 上下文,让 `Citizen` 的 `with store.lock(key)` 照常成立。
        在这里再加一把文件锁只会制造「两套互斥、粒度不同」的假安全。
        """
        return _NOOP

    def invalidate(self):
        """无进程内缓存 —— 每次都读库。"""


class _Noop:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


_NOOP = _Noop()
