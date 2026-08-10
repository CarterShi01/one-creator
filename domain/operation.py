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
WRITE_KINDS = ("write", "transition", "append", "document", "amend")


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
    # 与状态一起、在**同一次 CAS 替换**里写下的字段。只收 `transition_only`,
    # 语义是「这次迁移的**证据**」而不是「顺便改的数据」—— 见 `manager.transition`。
    sets: tuple[str, ...] = ()
    # kind="append" 专用:追加进哪个数组字段、按哪几个键去重(空 = 不去重)
    into: str | None = None
    identity: tuple[str, ...] = ()
    # 哪个参数装着要追加的条目。空 = 签名里恰好那一个额外参数(单参数时的省写)。
    entries_param: str | None = None
    # kind="amend" 专用:哪个参数装着"选中哪几条"、允许改元素的哪几个键。
    select_param: str | None = None
    amend_keys: tuple[str, ...] = ()
    # kind="write" 专用:upsert(缺省)| create(只建不改,配幂等键)
    mode: str = "upsert"
    idempotency_param: str | None = None
    # 判"是不是同一个请求的重放"要比哪几个字段。空 = 不做幂等,撞上既有的一律 ConflictError。
    idempotent_on: tuple[str, ...] = ()
    # 主键**谁定**:given = 调用方给(goal/project 的 slug),derived = 系统派生
    # (workitem 的 `wi_<hex>`)。derived 时签名里没有 key 参数 —— 让调用方给一个
    # 它算不出来的值,只会得到一个假参数。
    key_source: str = "given"
    # **宿主注入的参数**,不上工具面:调用者身份 · 请求上下文 · 出处。
    # 它们在签名里,但反射时不生成参数 —— `created_by_ref` 能被调用方指定,
    # 就等于能替别人建活,而 owner 是后面所有过滤的根。
    injected: tuple[str, ...] = ()
    # 写族通用:这个写在手面上的**三种可见度**。原来只有前后两档,
    # 而 workitem 证明了中间那档真实存在(`workitem_cancel` 是注册好的工具,
    # 但刻意不进 L3 披露包 —— 座舱专属,手不该在阶段档里看见它)。
    #   tool     注册成工具,进 L3 披露包(缺省)
    #   hidden   **注册成工具,但不进 L3** —— 有能力、不主动摆在手面前
    #   internal 只在实现层存在,反射**不注册工具**(façade 底下的 typed 写)
    # 需要 internal 的场景:一个手写 façade(`team_upsert(scope=...)`)在底下分派到
    # 两个 typed 写。两个都上工具面就等于给手的 LLM 同一件事两个动词 —— 那正是要压的熵。
    exposure: str = "tool"

    def __post_init__(self):
        object.__setattr__(self, "patch_fields", tuple(self.patch_fields))
        object.__setattr__(self, "validators", tuple(self.validators))
        object.__setattr__(self, "writes", tuple(self.writes))
        object.__setattr__(self, "from_states", tuple(self.from_states))
        object.__setattr__(self, "sets", tuple(self.sets))
        object.__setattr__(self, "idempotent_on", tuple(self.idempotent_on))
        object.__setattr__(self, "injected", tuple(self.injected))
        object.__setattr__(self, "amend_keys", tuple(self.amend_keys))
        object.__setattr__(self, "identity", tuple(self.identity))
        if self.kind not in ("read", "compile", *WRITE_KINDS):
            raise ValueError("未知 operation kind:%s" % self.kind)
        if self.status not in ("implemented", "planned", "deprecated"):
            raise ValueError("未知 operation status:%s" % self.status)
        if self.exposure not in ("tool", "hidden", "internal"):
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
            if len(set(self.sets)) != len(self.sets):
                raise ValueError("sets 不得重复")
            if self.state_field in self.sets:
                raise ValueError("state_field 已经由 to= 决定,不该再出现在 sets 里")
        elif self.sets:
            raise ValueError("sets 只对 kind=transition 有意义")
        if self.kind == "append":
            if not self.into:
                raise ValueError("append 必须声明 into(追加进哪个数组字段)")
            if self.patch_fields:
                raise ValueError("append 不改普通字段")
        if self.kind == "amend":
            if not self.into:
                raise ValueError("amend 必须声明 into(改哪个数组字段的元素)")
            if not self.select_param:
                raise ValueError("amend 必须声明 select(哪个参数装着「选中哪几条」)")
            if not self.amend_keys:
                raise ValueError("amend 必须声明 sets(允许改元素的哪几个键)—— "
                                 "不声明就等于开放整条改写,而那正是 append-only 要防的")
            if self.patch_fields:
                raise ValueError("amend 不改公民自己的字段,只改数组元素的键")
        elif self.select_param or self.amend_keys:
            raise ValueError("select/sets(元素键)只对 kind=amend 有意义")
        if self.kind == "document":
            if not self.patch_fields:
                raise ValueError("document 必须声明 fields(要 patch 哪几个字段)")
            if self.precondition is not None:
                raise ValueError("document 暂不支持 CAS —— 单例没有 revision 字段的先例,"
                                 "要加就先给目标文档长一个 server_managed 计数器")
        if self.kind == "write":
            if self.mode not in ("upsert", "create"):
                raise ValueError("未知 write mode:%s" % self.mode)
            if self.mode != "create" and (self.idempotency_param or self.idempotent_on):
                raise ValueError("idempotency_param / idempotent_on 只对 mode=create 有意义")
            if self.key_source not in ("given", "derived"):
                raise ValueError("未知 key_source:%s" % self.key_source)
            if self.key_source == "derived" and self.mode != "create":
                raise ValueError("key_source=derived 只对 mode=create 有意义 —— "
                                 "改一条既有记录当然得说改哪条")
            if self.idempotent_on and not self.idempotency_param:
                raise ValueError("声明了 idempotent_on 就必须有 idempotency_param —— "
                                 "没有幂等键,「重放」这件事无从谈起")
            if set(self.injected) & set(self.patch_fields):
                raise ValueError("injected 与 fields 不得重叠 —— 一个参数要么是宿主注入的,"
                                 "要么是调用方给的字段,不能两者都是")
        elif self.mode != "upsert" or self.idempotency_param or self.idempotent_on:
            raise ValueError("mode/idempotency_param/idempotent_on 只对 kind=write 有意义")

    # ── 反射用 ────────────────────────────────────────────────────────────
    @property
    def command_exposure(self):
        """manifest 里那个 `command_exposure`。只有 `tool` 进 L3。"""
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
        if self.kind == "amend":
            if not self.into:
                raise ValueError("amend 必须声明 into(改哪个数组字段的元素)")
            if not self.select_param:
                raise ValueError("amend 必须声明 select(哪个参数装着「选中哪几条」)")
            if not self.amend_keys:
                raise ValueError("amend 必须声明 sets(允许改元素的哪几个键)—— "
                                 "不声明就等于开放整条改写,而那正是 append-only 要防的")
            if self.patch_fields:
                raise ValueError("amend 不改公民自己的字段,只改数组元素的键")
        elif self.select_param or self.amend_keys:
            raise ValueError("select/sets(元素键)只对 kind=amend 有意义")
        if self.kind == "document":
            return "patch"
        if self.kind == "amend":
            return "amend-%s" % self.into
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
