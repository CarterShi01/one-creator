#!/usr/bin/env python3
"""`domain/` 基类的**结构闸**(ADR 0103)。

守的是那几条「类型系统表达不了、但必须成立」的性质。**纪律必须是断言,不能是注释。**

    python3 domain/ops/selftest_domain_kernel.py
"""
import ast
import glob
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from domain import Citizen, Manager, schema                      # noqa: E402
from domain import citizen_registry, manager_registry            # noqa: E402

OK = []


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "  | got: %r" % (got,)))
    OK.append(bool(cond))


def _import_citizens():
    """把已迁的公民导进来。未迁的不在这里 —— 迁一个加一行。"""
    loaded = []
    try:
        import goal.manager                                       # noqa: F401
        loaded.append("goal")
    except ImportError as error:
        print("  (goal 未迁或导入失败:%s)" % error)
    return loaded


def main():
    loaded = _import_citizens()
    print("已迁公民:%s" % (loaded or "无"))

    # ── ① 依赖面:声明层不许碰 pydantic / brain-mcp ──────────────────────
    banned = ("pydantic", "brain_mcp")
    leaked = [m for m in banned if m in sys.modules]
    chk("声明层没有引入禁用依赖(pydantic / brain-mcp)", not leaked, leaked)

    # ── ② 每个 Citizen 必须有 store 与 key ──────────────────────────────
    for name, cls in citizen_registry().items():
        chk("%s 有 store" % name, cls.__store__ is not None)
        chk("%s 有 key" % name, bool(cls.__key__))
        chk("%s 有 key Field 契约" % name, cls.__key_field__ is not None)

    # ── ②b 每个 Document 必须有 store(单例没有 key,②的后两条对它不成立)──
    from domain import document_registry
    for name, cls in document_registry().items():
        chk("%s(单例文档)有 store" % name, cls.__store__ is not None)

    # ── ③ 每个 Citizen / Document 必须被某个 Manager 拥有 ────────────────
    owned = {c.__name__ for m in manager_registry().values() for c in m.__owns__}
    for name in (*citizen_registry(), *document_registry()):
        chk("%s 有 manager" % name, name in owned, sorted(owned))

    # ── ④ 方法体不许是 `...` ────────────────────────────────────────────
    for mname, mcls in manager_registry().items():
        for fname, fn in mcls.methods():
            chk("%s.%s 方法体不是 `...`" % (mname, fname), not schema.body_is_ellipsis(fn))

    # ── ⑤ @write 参数里不许出现 write-locked 字段 ───────────────────────
    for mname, mcls in manager_registry().items():
        leaks = schema.write_locked_leaks(mcls)
        chk("%s 的 @write 无 write-locked 泄漏" % mname, not leaks, leaks)
        for opname, fn in mcls.methods(kind="write"):
            operation = fn.__operation__
            chk("%s.%s target 由本 Manager 拥有" % (mname, opname),
                operation.target in mcls.__owns__)
            chk("%s.%s validators 全部类型化且脚本存在" % (mname, opname),
                all(validator.argv and os.path.isfile(os.path.join(REPO, validator.argv[0]))
                    for validator in operation.validators), operation.validators)

    # ── ⑥ 每个 Manager 必须声明 profile 与 domain ───────────────────────
    for mname, mcls in manager_registry().items():
        chk("%s 声明了 profile" % mname, bool(mcls.__profile__))
        chk("%s 声明了 domain" % mname, bool(mcls.__domain__))
        chk("%s 有 summary(L0 那一行)" % mname, bool(mcls.summary()))

    # ── ⑦ 每个公共方法必须有 docstring(L1/L2 的文案源)─────────────────
    for mname, mcls in manager_registry().items():
        for fname, fn in mcls.methods():
            chk("%s.%s 有 docstring" % (mname, fname), bool(schema.summary(fn)))

    # ── ⑧ 主键形状闸与 ingress 的那份必须逐字相同 ───────────────────────
    #    两份正则(声明层的 KEY_RE / 入境的 SLUG_RE)是有意的重复:
    #    一个是领域约束,一个是安全边界,住在不同的依赖层。
    #    **重复必须是断言,不能是注释。**
    from domain.citizen import KEY_RE
    ingress_path = os.path.join(REPO, "brain-mcp", "kernel", "boundary", "ingress.py")
    ingress_src = open(ingress_path, encoding="utf-8").read()
    match = re.search(r'^SLUG_RE\s*=\s*re\.compile\(r"([^"]+)"\)', ingress_src, re.M)
    chk("ingress.SLUG_RE 找得到", bool(match))
    if match:
        chk("domain.KEY_RE 与 ingress.SLUG_RE 逐字相同",
            KEY_RE.pattern == match.group(1), (KEY_RE.pattern, match.group(1)))

    # ── ⑨ 已退化为委派的 resource 模块不许含 URI 字面量 ─────────────────
    #    `goal_resources.py` 现在是零逻辑适配器。哪天有人往里塞回一段
    #    "临时"实现,这条当场红 —— 它守的是「只有一份实现」。
    for delegated in (os.path.join(REPO, "brain-mcp", "domains", "goal", "goal_resources.py"),
                      os.path.join(REPO, "brain-mcp", "domains", "project",
                                   "project_resources.py")):
        if not os.path.isfile(delegated):
            continue
        src = open(delegated, encoding="utf-8").read()
        body = "\n".join(ln for ln in src.splitlines()
                         if not ln.lstrip().startswith("#"))
        body = re.sub(r'""".*?"""', "", body, flags=re.S)          # 去掉 docstring
        leaked = re.findall(r'"(?:area|goal|project)://[^"]*"', body)
        chk("%s 已是纯委派(无 URI 字面量)" % os.path.basename(delegated),
            not leaked, leaked)

    # ── ⑩ Manager 抛的异常必须在**边界翻得出来的族**里 ────────────────────
    #    边界(如 `workitem_api._citizen_code`)按异常族翻错误码:
    #      CitizenNotFound → not-found · ConflictError → conflict
    #      InvariantError / CitizenError → validation · 其余 → 兜底
    #    兜底的意思是「服务挂了」,调用方会**盲重试**。所以一条契约拒绝若抛了
    #    族外的 `ValueError` / 裸 `RuntimeError`,它就从"你传错了"退化成"稍后再试"
    #    —— 重试多少次都一样。
    #
    #    2026-08-10 实测:workitem 的 accept 四道前置 + `_reject_unknown_refs`
    #    全抛 ValueError,G5 起一直报成 `workitem-runtime-unavailable`。
    #    这条闸就是为了不再靠人逐个方法读出来。
    #
    #    豁免:`_port()` 那种**真的是运行期没接好**的,裸 RuntimeError 正确。
    family_exempt = {"未知端口", "端口未注入"}
    #    ⚠️ `domain/manager.py` **不算** —— 它是基座(装饰器定义),里面的 TypeError
    #    是**声明期**错误:`@write` 写错了会在 import 时就炸,永远到不了请求边界。
    #    把它一起算进来会逼人给声明期错误也套公民异常族,那是把两种东西混成一种。
    for manager_py in sorted(glob.glob(os.path.join(REPO, "*", "manager.py"))):
        if os.path.basename(os.path.dirname(manager_py)) == "domain":
            continue
        tree = ast.parse(open(manager_py, encoding="utf-8").read(), filename=manager_py)
        stray = []
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call)):
                continue
            name = getattr(node.exc.func, "id", None)
            if name not in ("ValueError", "RuntimeError", "TypeError", "Exception"):
                continue
            text = ast.get_source_segment(open(manager_py, encoding="utf-8").read(), node) or ""
            if any(mark in text for mark in family_exempt):
                continue
            stray.append("%s:%d %s" % (os.path.basename(os.path.dirname(manager_py)),
                                       node.lineno, name))
        chk("%s/manager.py 只抛边界翻得出来的异常族"
            % os.path.basename(os.path.dirname(manager_py)), not stray, stray)

    print("\ndomain kernel selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
