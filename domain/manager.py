"""`Manager` —— 一级公民的**操作面**(ADR 0103)。

一个类两个身份:

  ① 这个域对外的方法面 —— `brain-mcp/kernel/boundary/citizen_reflect.py` 反射成 MCP 面
  ② 这个域的 **profile 定义** —— `roster.yaml` 与 `profile_ask` 的白名单是它的投影

②是 manager 同步问题的解:今天 `manager.profile` 写在 manifest、role 写在 roster、
白名单写在 `profile_ask.py`,三处手工对齐;收成一个类之后**没有第二份可漂**。

## 三种方法 kind(闭集,不要加第四种)

    @read(address=...)   有稳定地址 → MCP resource;没地址(要查询)→ tool
    @write(...)          改 truth。声明 approval/校验/落点;invoke 负责受管写入与回滚
    @compile(gate=...)   把判断素材 join 好交给【手的】LLM。服务端不下判断

`@read` 的分流判据来自 `disclosure-plane.md` 主张一:**有没有地址**。
由 `address=` 有没有给自动判,不用人裁。

approval 上下文与 mutation audit 是 brain-mcp 的横切安全边界,由运行时适配器执行;
领域层不反向 import 它们。所有适配器都必须调用 `Manager.invoke()`,不能直调方法体。

## ⚠️ 方法体不许是 `...`

论文那条「`...` 由 LLM 补全」需要拥有 agent loop —— OC 不拥有手的 loop,
而声明层的写必须确定性。`domain/ops/` 里这是断言,不是注释。
"""
import inspect

from .operation import WRITE_KINDS, OperationSpec, operation_context

# 方法 kind 闭集:读 · 编译 · 写族四种(write / transition / append / document)。
# 写族由 operation.WRITE_KINDS 定义 —— **别在这里另抄一份**。
_KINDS = ("read", "compile", *WRITE_KINDS)


class HumanConfirmation:
    """`approval=HumanConfirmation` —— 写前必须有人看过草案并点头。

    对应 manifest 的 `approval: explicit-human-confirmation`,落
    `records://approval:<surface>:<name>:<confirmation_id>` 回执。
    """

    name = "explicit-human-confirmation"


# `name` 不能直接写成 `fn.__name__` —— 那会**覆盖函数真名**,而工具名 = 方法名。
# 元数据里的 name 存成 `__name_meta__`。
_ATTR_ALIASES = {"name": "name_meta"}


def _mark(kind, *, operation=None, **attrs):
    def decorate(fn):
        fn.__kind__ = kind
        fn.__operation__ = operation or OperationSpec(kind=kind)
        for key, value in attrs.items():
            setattr(fn, "__%s__" % _ATTR_ALIASES.get(key, key), value)
        return fn
    return decorate


def read(*, address=None, visibility="scoped", name=None, title=None,
         list_title=None, priority=0.8, listing=None,
         mime="application/json", audience=("assistant",), status="implemented"):
    """读面。给了 `address` 就是 resource(零常驻),没给就是查询型 tool。

    `name` / `title` / `priority` 是 MCP `resources/templates` 的条目元数据;
    `list_title` 是 `resources/list` 里那条的标题(与模板标题**刻意可以不同** ——
    模板面向协议、列表面向人)。

    `listing() -> [(key, 标题)]` 只有**模板型**地址(带 `{}`)需要:
    它让 `resources/list` 能把每个实例列出来。不给就只列模板本身。

    ⚠️ `resources/list` 的次序 = **静态地址按定义序在前,模板实例按定义序在后**。
    这不是随意约定,它复刻的是 `goal_resources.list_()` 的既有次序(打样对等性证明 #3)。

    `mime` 是这条 resource 的载荷类型。**缺省 `application/json`** ——
    goal/project/team 恰好全是它,所以前三次迁移都没压到这一条。
    context 是第一个带非 JSON 读面的公民(6 个模板是 `text/markdown` 与
    `application/vnd.one-creator.artifact+json`),而 **MCP 客户端是按 mimeType
    决定怎么解析载荷的** —— 硬编码成 JSON 不是装饰性差异,
    是「客户端拿到 markdown 却按 JSON 解析」(2026-08-10 · lane-b handoff 023)。

    `audience` 是 MCP `annotations.audience`:**这份内容给谁看**。
    它与 `visibility` 是两回事 —— 那个是「调用方**有权**看什么」,这个是
    「这份东西**是写给谁的**」。context 的 `repo://` / `work://` / `artifact://`
    三个模板是 `["user", "assistant"]`(人也读那些正文),
    其余是 `["assistant"]`。缺省 `("assistant",)`,所以已迁的域零漂移。
    """
    return _mark("read", operation=OperationSpec("read", status=status),
                 address=address, visibility=visibility, name=name,
                 title=title, list_title=list_title, priority=priority,
                 listing=listing, mime=mime, audience=tuple(audience))


def write(*, target, fields, mode="upsert", idempotency=None, idempotent_on=(),
          key_source="given", injected=(), precondition=None, approval=None,
          revalidate=(), writes=(), exposure="tool", status="implemented"):
    """写面。目标、可改字段、校验和落点共同组成一个 `OperationSpec`。

    `exposure="internal"` = **不上 MCP 工具面**,只在实现层存在。
    用于「一个手写 façade 在底下分派到两个 typed 写」这种形状:
    两个都注册就等于给手的 LLM 同一件事两个动词。

    `mode="create"` = **只建不改**。撞上既有的 key 时不覆盖:
    `idempotent_on` 那几个字段逐字相同就当同一个请求的重放(no-op),
    否则 `ConflictError`。`idempotency` 是携带幂等键的参数名(如 `request_id`)。

    `key_source="derived"` = **主键由系统派生**,签名里没有 key 参数。
    让调用方给一个它算不出来的值,只会得到一个假参数。

    `injected=(...)` = **宿主注入的参数**,在签名里但**不上工具面**。
    调用者身份是典型:`created_by_ref` 能被调用方指定,就等于能替别人建活,
    而 owner 是后面所有过滤的根。
    """
    spec = OperationSpec("write", target=target, patch_fields=tuple(fields),
                         mode=mode, idempotency_param=idempotency,
                         idempotent_on=tuple(idempotent_on),
                         key_source=key_source, injected=tuple(injected),
                         precondition=precondition,
                         approval=approval, validators=tuple(revalidate),
                         writes=tuple(writes), exposure=exposure, status=status)
    # 保留旧属性是为了让迁移期的静态工具可读;值全部来自同一个 typed spec。
    return _mark("write", operation=spec, approval=spec.approval,
                 revalidate=spec.validators, writes=spec.writes)


def transition(*, target, state_field, to, from_=(), sets=(), approval=None,
               revalidate=(), writes=(), precondition=None, exposure="tool",
               status="implemented"):
    """**状态迁移** —— 把 `state_field` 从 `from_` 之一迁到 `to`。

    与 `@write` 的分工是硬的:`@write` 改**数据字段**,`transition` 改**状态**,
    两者不许混(`OperationSpec` 会拒 `transition` 带 `patch_fields`)。
    要在迁移的同时改数据?**拆成两个操作** —— 否则"这次调用到底改了什么"取决于参数,
    而那正是 typed 契约要消灭的东西。

    被改的状态字段应声明成 `transition_only`:`@write` 碰不到它,只有这里能。
    `from_` 为空表示不限来源(慎用 —— 状态机的价值一半在"不许从哪来")。

    ## `sets=` —— 与状态**同时**写下的证据字段

    上面那条"不许混"有一个例外,而它不是妥协、是同一条规则的另一半:
    有些字段**只在某次迁移发生时才有值**,它们不是可编辑数据,是那次迁移的**证据**。

        @transition(target=WorkItem, state_field="status", to="accepted",
                    sets=("artifact_index_ref",), …)

    `artifact_index_ref` 不能拆成"先 accept 再 patch":那会多一个 revision,
    并留下一个「已 accepted 但还没有 index」的中间态 —— 而那个状态被
    `accepted_requires_evidence` 判为非法,**拆了根本落不下去**。

    硬规则原样保留:`sets` 里的字段**必须是 `transition_only`**(类创建期检查)。
    也就是说 `@write` 仍然碰不到它们,能写它们的只有这一次特定的迁移。
    普通数据字段进 `sets` 会当场拒 —— 那才是"要改就拆成两个操作"管的东西。
    """
    spec = OperationSpec("transition", target=target, state_field=state_field,
                         to_state=to, from_states=tuple(from_), sets=tuple(sets),
                         approval=approval, exposure=exposure,
                         validators=tuple(revalidate), writes=tuple(writes),
                         precondition=precondition, status=status)
    return _mark("transition", operation=spec, approval=spec.approval,
                 revalidate=spec.validators, writes=spec.writes)


def append(*, target, into, identity=(), entries=None, approval=None, revalidate=(),
           writes=(), precondition=None, exposure="tool", status="implemented"):
    """**追加**一条进数组字段 —— 只增不改,按 `identity` 去重。

    台账/审计这一类:「同一条关注点可以先 shifted 后 broken,两条都要留着,
    因为它是怎么一步步变坏的正是人补上理解的那部分」(`workitem_service.append_ledger`)。
    读侧要"当前怎样"自己取末条,**写侧不许覆盖**。

    元素里的服务端字段(`at` 时钟 · `acked` 初值)声明成 `server_managed`,由基座填。

    `entries=` 点名**哪个参数装着要追加的条目**。省略时要求签名里恰好有一个额外参数 ——
    那是单参数场景的省写。一旦还有别的辅助参数(如整批共用的 `card_ref`),
    就必须点名,否则"哪个是条目"只能靠猜,而猜错是静默的。
    """
    spec = OperationSpec("append", target=target, into=into, identity=tuple(identity),
                         entries_param=entries, exposure=exposure,
                         approval=approval, validators=tuple(revalidate),
                         writes=tuple(writes), precondition=precondition, status=status)
    return _mark("append", operation=spec, approval=spec.approval,
                 revalidate=spec.validators, writes=spec.writes)


def document(*, target, fields, approval=None, revalidate=(), writes=(),
             exposure="tool", status="implemented"):
    """**单例文档 patch** —— 改 `Document` 的若干字段(lane-b 007 请求 C)。

    与 `@write` 的区别只有一处但很硬:**没有主键参数**。
    目标是 `Document` 子类(`goal/core/focus.yaml` 那种全系统一份的东西),
    「哪一份」这个问题不存在,所以签名里不该有一个假的 key 占位。

    合并语义也不同:`@write` 的"没给 = 保留旧值"是因为它兼管新建;
    `@document` 只改既有文档,**"没给 = 不碰"**,要清空得给显式空值。

        @document(target=Focus, fields=["main_thread", "week_top", "not_doing"],
                  approval=HumanConfirmation, revalidate=[validator("goal")])
        def focus_update(self, main_thread=None, week_top=None, not_doing=None):
            ...
    """
    spec = OperationSpec("document", target=target, patch_fields=tuple(fields),
                         approval=approval, validators=tuple(revalidate),
                         writes=tuple(writes), exposure=exposure, status=status)
    return _mark("document", operation=spec, approval=spec.approval,
                 revalidate=spec.validators, writes=spec.writes)


def amend(*, target, into, select, sets, approval=None, revalidate=(), writes=(),
          precondition=None, exposure="tool", status="implemented"):
    """**原地修订数组元素的受限键集** —— `@append` 的对偶。

    ## 它与 append-only 不矛盾,但只在一种情况下

    台账是历史:`ref`/`verdict`/`one_line`/`at` 一个字都不许改,`@append` 守着这条。
    但 `acked` **不是历史的一部分** —— 它是一张**回执**:「有人看过这一条了」。
    它记的是注意力,不是判定。把回执和判定塞进同一条 append-only 规则,
    结果是要么回执写不了,要么整条历史敞开。

    所以 `sets=` 是**必填**且是白名单:`amend` 只能改声明的那几个键。
    不声明就等于开放整条改写,而那正是 append-only 要防的 —— `OperationSpec` 当场拒。

    `select=` 是那个装着「选中哪几条」的参数名(下标数组 / 谓词都行,由方法体解释)。
    **越界与不满足条件必须抛,不许静默跳过** —— 静默跳过比报错更糟,
    人会以为自己 ack 掉了一条 broken,实际那条还在队列里
    (`workitem_service.ack_ledger` 的原注释,逐字成立)。

    ## 为什么值得为一处用法开一个 kind

    我在 handoff 013 说过「一个只服务一处的 kind 是坏味道」。这里仍然只有一处
    (workitem 的 `acked`),lane-b 也确认 team 没有同型。开它的理由不是通用性,
    是**别的表达方式都会说谎**:塞进 `@write` 等于开放 `ledger` 整列改写;
    塞进 `@append` 等于把"改"叫成"增";留在 brain-mcp 手写等于 manifest 少说一条。
    """
    spec = OperationSpec("amend", target=target, into=into, select_param=select,
                         amend_keys=tuple(sets), approval=approval,
                         validators=tuple(revalidate), writes=tuple(writes),
                         precondition=precondition, exposure=exposure, status=status)
    return _mark("amend", operation=spec, approval=spec.approval,
                 revalidate=spec.validators, writes=spec.writes)


def compile(*, gate=None, status="implemented"):             # noqa: A001
    """编译面 —— 返回**判断素材**,不返回结论。

    门上的动词名故意与 builtin 同名(同 `architecture/api.py::map`、`team/…/api.py::compile`)。
    `gate(manager) -> bool`:不满足就不列进 L1 阶段档(状态门控,不是权限)。
    """
    return _mark("compile", operation=OperationSpec("compile", status=status), gate=gate)


class Manager:
    __owns__ = ()
    __profile__ = None
    __domain__ = None
    __manifest__ = {}

    def __init_subclass__(cls, *, owns=(), profile=None, domain=None,
                          manifest=None, **kw):
        """`manifest=` 装**类自己说不出来的那几项**(ADR 0103 G7)。

        绝大多数 manifest 字段由反射得到(mutations ← `@write`、resources ← `@read`、
        refs ← 拥有的公民、manager ← 本类)。剩下这几项不是类的性质,必须显式声明:

            title / summary        —— 给人看的域名与一句话(不是 docstring 首行:
                                       那一行是给 **agent** 的 L0 路标,两个受众不同)
            truth_kind             —— 存储介质语义(declaration-yaml / sqlite-store / …)
            providers/api_bindings —— brain-mcp 侧的落点路径(运行期的事,类不该知道)
            hand / skills / tasks  —— profile 的治理属性(⑥ 治理面,不是操作面)
            commands               —— 命令是 team 的工件,域只登记它引用了哪条

        判据:**能从方法与字段推出来的一律不写在这里。** 这个 dict 越长,
        说明还有东西没被类表达出来 —— 那是下一轮要收的。
        """
        super().__init_subclass__(**kw)
        cls.__owns__ = tuple(owns)
        cls.__profile__ = profile
        cls.__domain__ = domain or cls.__name__.replace("Manager", "").lower()
        cls.__manifest__ = dict(manifest or {})
        cls._validate_operations()
        _REGISTRY[cls.__name__] = cls

    @classmethod
    def _validate_operations(cls):
        """类创建时就拒绝漂移的写契约,不把错误拖到一次线上调用。

        **签名与契约必须逐字对上** —— 这是整套设计的地基:manifest、MCP schema、
        写路径三者都从同一个 `OperationSpec` 出,签名一旦和它不一致,
        那三样就开始各说各的。三种写形态各有各的"应有签名":

            write       key + patch_fields                       (+ 前置参数)
            transition  key                          (+ 额外证据参数,+ 前置参数)
            append      key + 一个装条目的参数           (+ 前置参数)
            document    patch_fields  ——  **没有 key**(单例文档问"哪一份"没有意义)
        """
        for name, fn in cls.methods():
            spec = fn.__operation__
            if not spec.writes_truth:
                continue
            if spec.target not in cls.__owns__:
                raise TypeError("%s.%s target 不在 owns" % (cls.__name__, name))
            fields = spec.target.__fields__
            parameters = set(inspect.signature(fn).parameters) - {"self", "cls"}
            # 签名里用的是 **`__key_param__`(参数名)**,不是 `__key__`(存储键名)——
            # 两者默认同名,workitem 是唯一分开的(`ref` vs `workitem_ref`)。
            # 单例文档没有主键 —— 别在这里 `getattr(..., None)` 兜底,
            # 那会把"这个类型根本没有主键"和"忘了声明主键"混成同一件事。
            if spec.kind == "document" or spec.key_source == "derived":
                expected = set()          # 单例没有主键;派生主键不由调用方给
            else:
                expected = {spec.target.__key_param__}
            expected |= set(spec.injected)
            if spec.precondition is not None:
                expected.add(spec.precondition.param)
                if spec.precondition.field not in fields:
                    raise TypeError("%s.%s 的 CAS 字段不存在:%s"
                                    % (cls.__name__, name, spec.precondition.field))

            if spec.kind == "write":
                unknown = set(spec.patch_fields) - set(fields)
                if unknown:
                    raise TypeError("%s.%s 声明了未知字段:%s"
                                    % (cls.__name__, name, sorted(unknown)))
                protected = {f for f in spec.patch_fields if fields[f].write_locked}
                if protected:
                    raise TypeError("%s.%s 暴露 write-locked 字段:%s"
                                    % (cls.__name__, name, sorted(protected)))
                expected |= set(spec.patch_fields)
                if spec.mode == "create" and spec.idempotency_param:
                    expected.add(spec.idempotency_param)
                if parameters != expected:
                    raise TypeError("%s.%s 签名与 OperationSpec 不一致:%s != %s"
                                    % (cls.__name__, name, sorted(parameters), sorted(expected)))

            elif spec.kind == "transition":
                target_field = fields.get(spec.state_field)
                if target_field is None:
                    raise TypeError("%s.%s 的 state_field 不存在:%s"
                                    % (cls.__name__, name, spec.state_field))
                # 状态字段必须是 transition_only —— 否则 @write 也能改它,
                # 状态机就只是一个"建议",而不是约束。
                if not target_field.transition_only:
                    raise TypeError("%s.%s 迁移的 %s 必须声明成 transition_only"
                                    % (cls.__name__, name, spec.state_field))
                allowed = set(target_field.choices or ())
                bad = ({spec.to_state} | set(spec.from_states)) - allowed if allowed else set()
                if bad:
                    raise TypeError("%s.%s 的状态不在 %s.choices 里:%s"
                                    % (cls.__name__, name, spec.state_field, sorted(bad)))
                unknown = set(spec.sets) - set(fields)
                if unknown:
                    raise TypeError("%s.%s 的 sets 里有未知字段:%s"
                                    % (cls.__name__, name, sorted(unknown)))
                loose = sorted(f for f in spec.sets if not fields[f].transition_only)
                if loose:
                    # 普通数据字段混进 sets = 绕开"不许混"。证据字段必须 transition_only,
                    # 那样 `@write` 仍然碰不到它,能写它的只有这一次迁移。
                    raise TypeError("%s.%s 的 sets 只收 transition_only 字段,这些不是:%s"
                                    % (cls.__name__, name, loose))
                expected |= set(spec.sets)
                # transition 允许带额外证据参数(如 evidence),只要求必含 key/sets/前置
                if not expected <= parameters:
                    raise TypeError("%s.%s 签名缺 %s"
                                    % (cls.__name__, name, sorted(expected - parameters)))

            elif spec.kind == "document":
                expected |= set(spec.patch_fields)
                unknown = set(spec.patch_fields) - set(fields)
                if unknown:
                    raise TypeError("%s.%s 声明了未知字段:%s"
                                    % (cls.__name__, name, sorted(unknown)))
                protected = {f for f in spec.patch_fields if fields[f].write_locked}
                if protected:
                    raise TypeError("%s.%s 暴露 write-locked 字段:%s"
                                    % (cls.__name__, name, sorted(protected)))
                if parameters != expected:
                    raise TypeError("%s.%s 签名与 OperationSpec 不一致:%s != %s"
                                    % (cls.__name__, name, sorted(parameters), sorted(expected)))

            elif spec.kind == "amend":
                into = fields.get(spec.into)
                if into is None:
                    raise TypeError("%s.%s 的 into 字段不存在:%s"
                                    % (cls.__name__, name, spec.into))
                shape = (into.item.shape if into.item is not None else None) or {}
                unknown = sorted(set(spec.amend_keys) - set(shape)) if shape else []
                if unknown:
                    raise TypeError("%s.%s 的 sets 里有元素 shape 之外的键:%s"
                                    % (cls.__name__, name, unknown))
                expected.add(spec.select_param)
                if not expected <= parameters:
                    raise TypeError("%s.%s 签名缺 %s"
                                    % (cls.__name__, name, sorted(expected - parameters)))

            elif spec.kind == "append":
                into = fields.get(spec.into)
                if into is None:
                    raise TypeError("%s.%s 的 into 字段不存在:%s"
                                    % (cls.__name__, name, spec.into))
                if not expected <= parameters:
                    raise TypeError("%s.%s 签名缺 %s"
                                    % (cls.__name__, name, sorted(expected - parameters)))
                if spec.entries_param:
                    if spec.entries_param not in parameters:
                        raise TypeError("%s.%s 的 entries 参数不在签名里:%s"
                                        % (cls.__name__, name, spec.entries_param))
                elif len(parameters - expected) != 1:
                    raise TypeError("%s.%s 有多个额外参数,必须用 entries= 点名"
                                    "哪个装条目,得到:%s"
                                    % (cls.__name__, name, sorted(parameters - expected)))

    # ── 反射入口 ─────────────────────────────────────────────────────────
    @classmethod
    def methods(cls, kind=None):
        """公共方法面,按**定义顺序**返回 `[(name, fn)]`。"""
        out = []
        for name, member in inspect.getmembers(cls, inspect.isfunction):
            member_kind = getattr(member, "__kind__", None)
            if member_kind in _KINDS and (kind is None or member_kind == kind):
                out.append((name, member))
        out.sort(key=lambda pair: getattr(pair[1], "__code__").co_firstlineno)
        return out

    @classmethod
    def summary(cls):
        """L0 常驻那一行 = 类 docstring 首行。"""
        return (cls.__doc__ or "").strip().splitlines()[0] if cls.__doc__ else ""

    @classmethod
    def description(cls):
        """roster 里那条 description = 完整 docstring。"""
        return inspect.cleandoc(cls.__doc__ or "")

    def invoke(self, name, *args, **kwargs):
        """统一操作入口。写操作在上下文中执行,让 Citizen 只接受受管写入。"""
        methods = dict(self.__class__.methods())
        if name not in methods:
            raise KeyError("%s 没有操作 %s" % (self.__class__.__name__, name))
        fn = methods[name]
        spec = fn.__operation__
        if spec.status != "implemented":
            raise NotImplementedError("%s.%s 状态是 %s"
                                      % (self.__class__.__name__, name, spec.status))
        if spec.kind == "compile":
            gate = getattr(fn, "__gate__", None)
            if gate is not None and not gate(self):
                raise RuntimeError("%s.%s 当前不可用" % (self.__class__.__name__, name))
        if spec.writes_truth:
            with operation_context(spec):
                return fn(self, *args, **kwargs)
        return fn(self, *args, **kwargs)


_REGISTRY = {}


def registry():
    """全部已声明的 manager。`domain/ops/` 的结构闸与 roster 投影用它。"""
    return dict(_REGISTRY)
