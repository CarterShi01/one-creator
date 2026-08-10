"""一级公民操作的类型化契约。

`OperationSpec` 是一次操作的唯一描述:Manager 调用、Citizen 写后校验、manifest
生成和 MCP 反射都读取同一个对象,不再靠若干松散的 ``__dunder__`` 属性拼装。
"""
import shlex
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True)
class ValidatorSpec:
    """一条必须存在且必须成功的仓内校验命令。"""

    name: str
    argv: tuple[str, ...]

    def __post_init__(self):
        object.__setattr__(self, "argv", tuple(self.argv))
        if not self.name or not self.argv:
            raise ValueError("ValidatorSpec 必须有 name 与 argv")
        if any(not isinstance(item, str) or not item for item in self.argv):
            raise TypeError("ValidatorSpec.argv 必须是非空字符串")

    def command(self):
        return "python3 " + shlex.join(self.argv)


@dataclass(frozen=True)
class OperationSpec:
    """Manager 方法的静态契约。"""

    kind: str
    target: type | None = None
    patch_fields: tuple[str, ...] = ()
    approval: type | None = None
    validators: tuple[ValidatorSpec, ...] = ()
    writes: tuple[str, ...] = ()
    status: str = "implemented"

    def __post_init__(self):
        object.__setattr__(self, "patch_fields", tuple(self.patch_fields))
        object.__setattr__(self, "validators", tuple(self.validators))
        object.__setattr__(self, "writes", tuple(self.writes))
        if self.kind not in ("read", "write", "compile"):
            raise ValueError("未知 operation kind:%s" % self.kind)
        if self.status not in ("implemented", "planned", "deprecated"):
            raise ValueError("未知 operation status:%s" % self.status)
        if any(not isinstance(item, str) or not item for item in (*self.patch_fields, *self.writes)):
            raise TypeError("patch_fields/writes 必须是非空字符串")
        if len(set(self.patch_fields)) != len(self.patch_fields):
            raise ValueError("patch_fields 不得重复")
        if self.kind == "write" and self.target is None:
            raise ValueError("write operation 必须声明 target")
        if self.kind != "write" and any(
                (self.target, self.patch_fields, self.approval, self.validators, self.writes)):
            raise ValueError("只有 write operation 可以声明写契约")
        if any(not isinstance(item, ValidatorSpec) for item in self.validators):
            raise TypeError("validators 必须是 ValidatorSpec")


_CURRENT = ContextVar("domain_current_operation", default=None)


def current_operation():
    """当前 `Manager.invoke()` 正在执行的操作;没有则为 None。"""
    return _CURRENT.get()


@contextmanager
def operation_context(spec):
    token = _CURRENT.set(spec)
    try:
        yield spec
    finally:
        _CURRENT.reset(token)


__all__ = ["OperationSpec", "ValidatorSpec", "current_operation", "operation_context"]
