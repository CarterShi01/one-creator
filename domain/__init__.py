"""`domain/` —— 一级公民的**元规范**(ADR 0101 建目录 · ADR 0103 收成基类)。

它回答一个问题:**什么算一个一级公民**。

    Citizen   实例类型:字段 · 持久化 · 不变量 · 幂等 upsert
    Manager   操作面:@read / @write / @compile,同时是这个域的 profile 定义
    Field     字段修饰:founder_only / transition_only / server_managed(三者合成
              Field.write_locked)· maxlen/truncate · nonempty · derived · invariant
    schema    类型注解 → JSON Schema(反射器与 gen-catalog 共用)

## 它自己不是一级公民

没有 `core/`、没有声明数据 —— 判据「有 `core/` ⟺ 有 as-code 声明源 ⟺ 是一级公民」
在目录形状上直接可见。

> ⚠️ 打样期 `domain/core/domain-manifest.schema.json` **仍在**:另外六个公民的
> `domain.yaml` 还靠它校验。删它是七个公民全迁完之后的事(ADR 0103 §落地)。

## 依赖面(硬约束)

stdlib + PyYAML。**不许 import pydantic,不许 import brain-mcp。**
依赖方向恒为 **brain-mcp → domain → citizen**,永不反向。
"""
from . import schema
from .operation import cas
from .citizen import (
    KEY_RE,
    BrokenRef,
    Citizen,
    CitizenError,
    CitizenNotFound,
    ConflictError,
    InvariantError,
    registry as citizen_registry,
    run_script,
)
from .document import (
    Document,
    registry as document_registry,
)
from .field import (
    MISSING,
    Field,
    derived,
    field,
    founder_only,
    invariant,
    item,
    maxlen,
    nonempty,
    server_managed,
    transition_only,
    truncate,
)
from .manager import (
    HumanConfirmation,
    amend,
    append,
    document,
    Manager,
    compile,  # noqa: A004 —— 门上的动词名,故意与 builtin 同名
    read,
    registry as manager_registry,
    transition,
    write,
)
from .operation import OperationSpec, ValidatorSpec, current_operation
from .store import BodyFile, InjectedStore, StoreError, YamlDir, YamlDoc, YamlList

__all__ = [
    "BrokenRef", "Citizen", "CitizenError", "CitizenNotFound", "ConflictError",
    "Document", "document", "document_registry",
    "InvariantError",
    "Field", "HumanConfirmation", "KEY_RE", "Manager", "MISSING", "OperationSpec",
    "StoreError", "ValidatorSpec",
    "BodyFile", "InjectedStore", "YamlDir", "YamlDoc", "YamlList",
    "citizen_registry", "compile", "derived", "field", "founder_only", "invariant",
    "current_operation", "item", "manager_registry", "maxlen", "nonempty", "read",
    "amend", "append", "cas", "run_script", "schema", "server_managed", "transition",
    "transition_only", "truncate", "write",
]
