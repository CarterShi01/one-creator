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
class Precondition:
    """写之前必须成立的条件 —— 目前只有 CAS(乐观锁)一种。

    `field` 是被比对的实例字段(`revision`),`param` 是方法签名里携带期望值的参数名
    (`expected_revision`)。两者分开,是因为**它们不该同名**:
    参数是"调用方以为的版本",字段是"实际的版本",混成一个名字会让 diff 看不出方向。

    来自 A1a:workitem 六条里有四条带 CAS,而 goal 一条都没有 ——
    打样期没暴露这个缺口。
    """

    kind: str
    field: str
    param: str

    def __post_init__(self):
        if self.kind != "cas":
            raise ValueError("目前只支持 cas 前置,收到:%s" % self.kind)
        if not self.field or not self.param:
            raise ValueError("Precondition 必须有 field 与 param")


def cas(field="revision", param=None):
    """乐观锁前置:`field` 的当前值必须等于调用方给的 `param`。"""
    return Precondition("cas", field, param or ("expected_%s" % field))


# 写族:三种都改 truth,所以都能带 target/validators/writes/approval/precondition。
# `read` 与 `compile` 不属于写族,声明写契约会被拒。
WRITE_KINDS = ("write", "transition", "append", "document")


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
    precondition: "Precondition | None" = None
    # kind="transition" 专用:改哪个字段、迁到什么、允许从哪些状态来(空 = 不限)
    state_field: str | None = None
    to_state: str | None = None
    from_states: tuple[str, ...] = ()
    # kind="append" 专用:追加进哪个数组字段、按哪几个键去重(空 = 不去重)
    into: str | None = None
    identity: tuple[str, ...] = ()
    # kind="write" 专用:upsert(缺省)| create(只建不改,配幂等键)
    mode: str = "upsert"
    idempotency_param: str | None = None
    # 写族通用:这个写**上不上手的 MCP 工具面**
    #   tool      注册成 MCP 工具(缺省)
    #   internal  只在实现层存在 —— 反射**不注册工具**,manifest 里 command_exposure=hidden
    # 与 `command_exposure` 正交:后者只管"进不进 L3 披露包",工具照样注册。
    # 需要 internal 的场景:一个手写 façade(`team_upsert(scope=...)`)在底下分派到
    # 两个 typed 写。两个都上工具面就等于给手的 LLM 同一件事两个动词 —— 那正是要压的熵。
    exposure: str = "tool"

    def __post_init__(self):
        object.__setattr__(self, "patch_fields", tuple(self.patch_fields))
        object.__setattr__(self, "validators", tuple(self.validators))
        object.__setattr__(self, "writes", tuple(self.writes))
        object.__setattr__(self, "from_states", tuple(self.from_states))
        object.__setattr__(self, "identity", tuple(self.identity))
        if self.kind not in ("read", "compile", *WRITE_KINDS):
            raise ValueError("未知 operation kind:%s" % self.kind)
        if self.status not in ("implemented", "planned", "deprecated"):
            raise ValueError("未知 operation status:%s" % self.status)
        if self.exposure not in ("tool", "internal"):
            raise ValueError("未知 operation exposure:%s" % self.exposure)
        if self.exposure != "tool" and self.kind not in WRITE_KINDS:
            raise ValueError("exposure 只对写族有意义 —— 读面的暴露由 @read(visibility=) 管")
        if any(not isinstance(item, str) or not item for item in (*self.patch_fields, *self.writes)):
            raise TypeError("patch_fields/writes 必须是非空字符串")
        if len(set(self.patch_fields)) != len(self.patch_fields):
            raise ValueError("patch_fields 不得重复")

        writing = self.kind in WRITE_KINDS
        if writing and self.target is None:
            raise ValueError("%s operation 必须声明 target" % self.kind)
        if not writing and any(
                (self.target, self.patch_fields, self.approval, self.validators,
                 self.writes, self.precondition)):
            raise ValueError("只有写族 operation 可以声明写契约")
        if any(not isinstance(item, ValidatorSpec) for item in self.validators):
            raise TypeError("validators 必须是 ValidatorSpec")
        if self.precondition is not None and not isinstance(self.precondition, Precondition):
            raise TypeError("precondition 必须是 Precondition")

        # ── 每种写形态自己的必填项 ────────────────────────────────────────
        if self.kind == "transition":
            if not (self.state_field and self.to_state):
                raise ValueError("transition 必须声明 state_field 与 to_state")
            if self.patch_fields:
                raise ValueError("transition 不改普通字段 —— 要改就拆成两个操作")
        if self.kind == "append":
            if not self.into:
                raise ValueError("append 必须声明 into(追加进哪个数组字段)")
            if self.patch_fields:
                raise ValueError("append 不改普通字段")
        if self.kind == "document":
            if not self.patch_fields:
                raise ValueError("document 必须声明 fields(要 patch 哪几个字段)")
            if self.precondition is not None:
                raise ValueError("document 暂不支持 CAS —— 单例没有 revision 字段的先例,"
                                 "要加就先给目标文档长一个 server_managed 计数器")
        if self.kind == "write":
            if self.mode not in ("upsert", "create"):
                raise ValueError("未知 write mode:%s" % self.mode)
            if self.mode != "create" and self.idempotency_param:
                raise ValueError("idempotency_param 只对 mode=create 有意义")
        elif self.mode != "upsert" or self.idempotency_param:
            raise ValueError("mode/idempotency_param 只对 kind=write 有意义")

    # ── 反射用 ────────────────────────────────────────────────────────────
    @property
    def command_exposure(self):
        """manifest 里那个 `command_exposure`。internal 的写不进 L3 披露包。"""
        return "l3" if self.exposure == "tool" else "hidden"

    @property
    def writes_truth(self):
        return self.kind in WRITE_KINDS

    @property
    def manifest_kind(self):
        """manifest 里那个 `kind` 字段 —— 比 OperationSpec.kind 细一档。

        对齐既有 manifest 的词汇(`upsert` / `create` / `cas-update` /
        `terminal-<state>` / `append-<into>`),迁移期不改这些字符串。
        """
        if self.kind == "write":
            if self.mode == "create":
                return "create"
            return "cas-update" if self.precondition else "upsert"
        if self.kind == "transition":
            return "terminal-%s" % self.to_state
        if self.kind == "append":
            return "append-%s" % self.into
        if self.kind == "document":
            return "patch"
        return self.kind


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


__all__ = ["OperationSpec", "Precondition", "ValidatorSpec", "WRITE_KINDS",
           "cas", "current_operation", "operation_context"]
