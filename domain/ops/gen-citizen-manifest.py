#!/usr/bin/env python3
"""`<citizen>/domain.yaml` 的**生成器**(ADR 0103 G7)。

    python3 domain/ops/gen-citizen-manifest.py goal            # 写
    python3 domain/ops/gen-citizen-manifest.py goal --check    # 漂移门(CI 用)

manifest 从**手写声明**降为**派生视图**:mutations ← `@write`、resources ← `@read`、
refs ← 拥有的公民、manager ← Manager 类。剩下的残留(title/providers/hand/commands…)
在 `Manager(manifest={...})` 里显式声明 —— 那个 dict 越长,说明还有东西没被类表达出来。

## 为什么仍然落一个 YAML 文件

反射是运行期的,但 `.gen/` 的 diff 闸是本仓**最便宜的一道闸**
(`declaration-modules.md` §5)。改了类没跑生成器 → CI 红。
而且另外六个公民还在用手写 manifest,`validate_domains` 得能一视同仁地校验七份。

## 依赖面

stdlib + PyYAML。裸 `python3` 跑得动 —— 它是 `ops` 的一员。
"""
import argparse
import os
import sys

import yaml

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

HEADER = """\
# {domain}/domain.yaml —— **本文件由 domain/ops/gen-citizen-manifest.py 生成,勿手编**(ADR 0103)。
#
# 真相在 {domain}/manager.py 与 {domain}/model.py:
#   mutations ← @write · resources ← @read · refs ← 拥有的公民 · manager ← Manager 类
#   剩下的残留在 Manager(manifest={{...}}) 里显式声明。
#
# 改完跑:python3 domain/ops/gen-citizen-manifest.py {domain}
# CI 闸:  python3 domain/ops/gen-citizen-manifest.py {domain} --check
"""

MANAGERS = {                                       # 迁一个加一行
    "goal": "goal.manager:GoalManager",
    "project": "project.manager:ProjectManager",
    "team": "team.manager:TeamManager",          # B4 · G7
    "workitem": "workitem.manager:WorkItemManager",   # A3 · G7
    "architecture": "architecture.manager:ArchitectureManager",   # A-4 · G7
    "infra": "infra.manager:InfraManager",       # B-2 · G7
    "context": "context.manager:ContextManager", # B-3 · G7
    "project-intent": "project-intent.manager:ProjectIntentManager", # ADR 0109
}


def _write_methods(manager_cls):
    """全部写族方法,**按 kind 定义序**。`manifest.mutations` 收的是"谁能改这个域的
    truth",四种写形态一视同仁 —— 只登记 `@write` 会漏掉状态机与台账。"""
    from domain.operation import WRITE_KINDS
    out = []
    for kind in WRITE_KINDS:
        out.extend(manager_cls.methods(kind=kind))
    return out


def _load(domain):
    module_name, class_name = MANAGERS[domain].split(":")
    module = __import__(module_name, fromlist=[class_name])
    return getattr(module, class_name)


def build(manager_cls):
    extra = manager_cls.__manifest__
    domain = manager_cls.__domain__
    owned = list(manager_cls.__owns__)

    # `truth_paths` 可被显式覆盖:project 的 truth 是一个 **glob**(`project/core/*.yaml`),
    # 而它的 store 声明的是**目录**(`project/core`)—— 从 store 推会推出目录名,
    # 与既有 manifest 不符。两者都对,只是粒度不同,所以让公民自己说。
    truth_paths = list(extra.get("truth_paths") or
                       [c.__store__._declared for c in owned])
    truth_paths += list(extra.get("truth_extra_paths") or [])

    read_items = []
    for _name, fn in manager_cls.methods(kind="read"):
        address = getattr(fn, "__address__", None)
        if not address:
            continue
        read_items.append({"uriTemplate": address,
                           "visibility": fn.__visibility__,
                           "status": fn.__operation__.status})
    # 按 uriTemplate 排序:列表次序在本 schema 里**无语义**(消费者一律按集合/字典用),
    # 排序让生成结果与方法定义顺序解耦 —— 否则重排方法就会诈出一个 manifest diff。
    read_items.sort(key=lambda item: item["uriTemplate"])

    mutations = []
    for name, fn in _write_methods(manager_cls):
        operation = fn.__operation__
        forbidden = sorted(field for field, spec in operation.target.__fields__.items()
                           if spec.write_locked)
        mutations.append({
            "name": name,
            "kind": operation.manifest_kind,
            "writes": list(operation.writes),
            "forbidden_fields": forbidden,
            "approval": (operation.approval.name if operation.approval else "none"),
            "tool": name,
            "api_binding": extra["mutation_api_binding"],
            "implemented_by": "%s/manager.py" % domain,
            # ★ 2026-08-11:`exposure` 此前**根本没落进 manifest** —— 而类上它有三档
            # (tool / internal / hidden)。少这一格的后果很具体:`ledger_append`、
            # `ledger_ack`(workitem)与 `role_upsert`、`resource_upsert`(team)
            # 都是 `internal`,manifest 却把它们和真工具混在一张表里,于是
            # `disclosure_catalog.mutation_tools()` 派生出的"工具面"多出四个
            # **压根没注册成工具**的名字。
            #
            # manifest 的唯一职责就是说清「这个域的面上有什么」。少一格 = 它在说假话
            # —— 与 infra 的 `mutate`、context §4.6、`_known_skills()` 并集同一族。
            #
            # ⚠️ 与 `command_exposure` 不是一回事,两个都要:
            #   exposure         = MCP **工具面**(注册不注册、进不进 L3 阶段档)
            #   command_exposure = **斜杠命令面**(/xxx 里看不看得见)
            "exposure": operation.exposure,
            "command_exposure": operation.command_exposure,
            "validate_after": [validator.command() for validator in operation.validators],
            "status": operation.status,
        })

    # ── 手写注册的工具(`extra_mutations`)─────────────────────────────────────
    #
    # ★ 2026-08-10(B4 G7):反射只看得见 Manager 上的写方法。但一个域可以有
    # **手写注册的门面工具** —— team 就是:裁决 A 之下 `team_upsert(scope, name, body)`
    # 住在 `declare_api` 里(它带判别参数 `scope`,类创建期硬闸表达不了),
    # 底下两个 typed 写是 `exposure="internal"`。
    #
    # 不给这一格的后果很具体:生成的 manifest 里 `l3.tools` 会是**空的**,
    # 而 `team_upsert` 是手面上**唯一**的那个动词 —— manifest 就不再说
    # 「这个工具能改本域的 truth」。那正是本仓已经撞过三次的
    # 「manifest 撒谎」(ADR 0104 的 infra `mutate` · context §4.6 ·
    # `_known_skills()` 并集),**不该为了少长一格而制造第四次**。
    #
    # 反射得出的那些**永远优先**:这一格只补反射看不见的,不许覆盖同名。
    reflected = {item["name"] for item in mutations}
    for item in list(extra.get("extra_mutations") or []):
        if item["name"] in reflected:
            raise SystemExit("extra_mutations 不许覆盖反射出的 %s —— "
                             "反射看得见的就该由反射说了算" % item["name"])
        # 手写门面**默认就在工具面上** —— 它们存在的理由正是"手面上的那个动词"。
        # 想说别的自己在 `extra_mutations` 里写明,不给默认值会让这一格重新变空。
        entry = dict(item)
        entry.setdefault("exposure", "tool")     # 追在末尾,`name` 仍是第一行
        mutations.append(entry)

    ops = dict(extra.get("ops") or {})
    derived_validate = []
    for mutation in mutations:
        for command in mutation["validate_after"]:
            if command not in derived_validate:
                derived_validate.append(command)
    if derived_validate:
        # ⚠️ 2026-08-10(B4 G7):这里原来是**替换** —— 把 `manifest={"ops":{"validate":…}}`
        # 里声明的那些整段丢掉,只留 mutation 的 `validate_after` 派生出来的。
        # goal/project 恰好没有"不挂在任何 mutation 上的 validate",所以没暴露;
        # team 有 —— `check_api_boundary.py` 是域级边界闸,不属于任何一条写。
        # 替换会**静默删掉一道闸**,而闸消失是不会有人喊的那种回归。改成合并:
        # 派生的在前(它们与写路径绑),声明的补在后,去重保序。
        merged = list(derived_validate)
        for command in ops.get("validate") or []:
            if command not in merged:
                merged.append(command)
        ops = {"validate": merged,
               **{key: value for key, value in ops.items() if key != "validate"}}

    document = {
        "schema_version": 1,
        "domain": domain,
        "title": extra["title"],
        "summary": extra["summary"],
        "truth": {
            "kind": extra["truth_kind"],
            "owner": domain,
            "paths": truth_paths,
            "public_read_boundary": extra["public_read_boundary"],
            # 归属声明:ADR 0104 同款判据「把沉默的矛盾变成被声明的选择」。
            # 不派生它 = 降派生那天把 context 好不容易填上的归属整段抹掉。
            **({"owns": list(extra["owns"])} if extra.get("owns") else {}),
            **({"does_not_own": list(extra["does_not_own"])}
               if extra.get("does_not_own") else {}),
        },
        # `refs_schemes` 显式声明优先于「从公民的 scheme() 推」。
        # ★ 2026-08-10(B-3):context 的六个 scheme(repo/work/memory/runlog/artifact/
        # context)是**读模板的地址空间**,而它的公民是 Carrier/ContextSlot/
        # HarvestSpecial —— **两件事不是 1:1**。硬推会把六个 scheme 换成一个 "context",
        # 而 `refs` 是生成器【认识】的键,拆弹器只查"整个键没了"、查不到"内容被换了"。
        "refs": {"schemes": (list(extra["refs_schemes"]) if extra.get("refs_schemes")
                             # 推的那一支只收**可寻址**的公民:architecture 的
                             # Axis/NodeKind/EdgeRel 是**词汇表条目**,全系统没有
                             # 一处写 `axis://declaration`。推出来会多三个谁都解析
                             # 不了的 scheme,而 `selftest_ref_schemes` 那道
                             # 「一个 scheme 要么五处都在、要么哪儿都不在」正防这个。
                             else sorted({c.scheme() for c in owned
                                          if getattr(c, "__addressable__", True)}))},
        "resources": {
            "providers": list(extra.get("providers") or []),
            "api_bindings": list(extra.get("api_bindings") or []),
            # `resources_read` 显式声明优先于 `@read` 反射。
            # ★ 2026-08-10(B-3):`citizen_reflect` 三处硬编码
            # `mimeType: "application/json"`,而 context 的 6 个模板是 text/markdown
            # 与 application/vnd.one-creator.artifact+json。反射会把它们**全部悄悄改掉**,
            # 而 MCP 客户端是按 mimeType 决定怎么解析载荷的 —— 那不是装饰性差异。
            # 等基座长出「@read 能带 mimeType」再迁,见交接槽 023。
            "read": (list(extra["resources_read"]) if extra.get("resources_read")
                     else read_items),
        },
        "mutations": mutations,
        "ops": ops,
        "manager": _manager_block(manager_cls, extra),
        "commands": list(extra.get("commands") or []),
        "disclosure": {
            "l0": {"route": "domain-summary"},
            # ⚠️ 2026-08-10(B-2):没有 commands 时原来落 `domain` —— 那是**凭空声称**
            # 有一个 `/<domain>` 命令包。infra 的 `commands: []`,手写 manifest 里
            # 这一格本来就是 `null`,生成器却把它填成 `infra`。没有的东西不许说有。
            "l1": {"command_bundle": (extra["commands"][0]["name"]
                                      if extra.get("commands") else None)},
            "l2": {"resources": list(extra.get("disclosure_l2") or [])},
            # `exposure="internal"` 的写**仍进 mutations**(manifest 得如实说
            # 谁能改这个域的 truth),但**不进 L3 披露包** —— 手面上没有那个动词。
            # `extra_l3_tools` = **进 L3 披露包但不是 mutation 的工具**(读面 façade)。
            # workitem 的 `workitem_get`/`workitem_list` 就是:它们在手面上
            # (ADR 0084 的 intake 三件),但它们不改 truth,进不了 `mutations[]`。
            # 不给这一格,降派生那天 L3 会**少两个手确实有的工具** ——
            # 与 `extra_mutations` 同一个形状的缺口,只是在读那一侧。
            #
            # ⚠️ lane-a 越界改了 lane-b 独占的 `domain/ops/`(交接槽 021 §2 说明理由):
            # 拦一次真实的披露面回归,比等一个来回更值。形状照抄 `extra_mutations`。
            "l3": {"tools": [m["name"] for m in mutations
                             if m["command_exposure"] == "l3"]
                            + list(extra.get("extra_l3_tools") or [])},
        },
    }
    return document

def _manager_block(manager_cls, extra):
    """`manager` 段。`note` 给了才出 —— 空 note 与「没有 note」在 YAML 里不是一回事。"""
    # ★ 2026-08-10(ADR 0107):`tasks` 删了 —— **全仓零消费者**。
    #   活的那条链读的是 `manager.profile_ask.tasks`(disclosure_catalog),不是这里。
    #   留一个空数组等于换个形式说同一句没人读的话。
    block = {"status": "implemented", "profile": manager_cls.__profile__,
             "hand": extra["hand"], "skills": list(extra.get("skills") or []),
             }
    # ⚠️ 2026-08-10(B-2):`profile_ask` 必须跟着走。
    # `disclosure_catalog.profile_ask_management_profiles()` 就是从这一格派生
    # 「谁能进 management 模式」的闭集;而 `profile_ask.py` 已改成 fail-closed
    # (读不出闭集就拒)。所以派生时漏掉它 = **infra-manager 静默失去管理授权**,
    # 而且不会有任何一条闸喊 —— 它是"少了一格"不是"多了一格"。
    if extra.get("profile_ask"):
        block["profile_ask"] = dict(extra["profile_ask"])
    if extra.get("manager_note"):
        block["note"] = extra["manager_note"]
    return block


def render(document, domain):
    body = yaml.safe_dump(document, allow_unicode=True, default_flow_style=False,
                          sort_keys=False, width=100)
    return HEADER.format(domain=domain) + body


# ── 不许静默抹掉生成器不认识的顶层键 ─────────────────────────────────────────
#
# ★ 2026-08-10(B-3 前置):这道闸是 ADR 0105 那颗定时炸弹的拆弹器。
#
# 生成器只产出它认识的那些键。而 `context/domain.yaml` 手写着 **15 条 carriers +
# 3 条 context_slots**、`workitem/domain.yaml` 手写着 **4 条 carriers** ——
# 生成器**完全不认识 `carriers`**(全文件零处提及)。所以任何一次
# 「顺手把 manifest 降派生」都会把它们**整段抹掉**,而且:
#
#   · 不会有任何一条闸喊 —— 那是"少了一格"不是"多了一格";
#   · `carriers()` 扫的是全部 `*/domain.yaml`,少一个域就少一批载体,静默降级;
#   · 已降派生的 goal/project/team/infra 恰好都是 0 条,所以**至今没炸**。
#
# 与其等谁先手滑,不如让生成器**拒绝写**:发现自己会丢掉一个既有顶层键就退出,
# 并说清楚丢的是什么。要么给它一个 extra 让生成器学会产出,要么把数据搬去 `core/`。
_KNOWN_DROPPABLE = frozenset({"schema_version"})


def _refuse_silent_drop(current_text, document, domain):
    if not current_text:
        return
    try:
        committed = yaml.safe_load(current_text) or {}
    except yaml.YAMLError:
        return
    if not isinstance(committed, dict):
        return
    lost = sorted(set(committed) - set(document) - _KNOWN_DROPPABLE)
    if not lost:
        return
    detail = ", ".join("%s(%d 条)" % (key, len(committed[key]))
                       if isinstance(committed[key], list) else key for key in lost)
    raise SystemExit(
        "✗ 拒绝写 %s/domain.yaml —— 生成器会**静默抹掉**这些手写顶层键:%s\n"
        "   生成器不认识它们,写下去就没了,而且不会有闸喊(是'少了一格'不是'多了一格')。\n"
        "   两条路:① 给 Manager(manifest={...}) 一个对应的 extra,让生成器学会产出;\n"
        "         ② 把这些数据搬去 <domain>/core/,再让读它的地方改指那里。\n"
        "   见 ADR 0105 与交接槽 020。" % (domain, detail))


def _shrunk(committed, produced, path=""):
    """committed 里有、produced 里没了的**条目**(不只是键)。

    ★ 2026-08-10:拆弹器的第二半。第一半 `_refuse_silent_drop` 只比**顶层键的存在性**,
    所以它拦得住「`carriers` 整个不见了」,**拦不住「键还在、内容缩了」**。
    而本轮真实发生过的三次损失恰恰全是后者:

        context  refs.schemes    6 → 2   硬推 `citizen.scheme()`,而那六个是读模板的地址空间
        context  disclosure.l2   4 → 0   忘了声明 `disclosure_l2`
        team     ops.validate    少一条  生成器当时用【替换】而不是【合并】,
                                        把 `check_api_boundary` 这道域级闸静默删掉

    三次都是「少了一格」——**没有任何一条闸会喊**,因为 schema 只查"多了什么、形状对不对"。
    所以这里按**内容**比:凡 committed 有而 produced 没有的条目,逐条报出来。

    只报**缩**,不报**长** —— 加东西是迁移的正常产物(公民多了一条 mutation),
    而丢东西**永远值得看一眼**。
    """
    out = []
    if isinstance(committed, dict) and isinstance(produced, dict):
        for key in committed:
            here = "%s.%s" % (path, key) if path else key
            if key not in produced:
                out.append((here, committed[key], None))
            else:
                out.extend(_shrunk(committed[key], produced[key], here))
    elif isinstance(committed, list) and isinstance(produced, list):
        # 按可哈希化的内容比;条目是 dict 时用它的 name/id/token 当身份。
        def ident(item):
            if isinstance(item, dict):
                for k in ("name", "id", "token", "uriTemplate"):
                    if k in item:
                        return "%s=%s" % (k, item[k])
                return json.dumps(item, sort_keys=True, ensure_ascii=False)
            return item
        gone = [ident(x) for x in committed if ident(x) not in {ident(y) for y in produced}]
        if gone:
            out.append((path, gone, None))
    return out


def _refuse_silent_shrink(current_text, document, domain, allow):
    if not current_text:
        return
    try:
        committed = yaml.safe_load(current_text) or {}
    except yaml.YAMLError:
        return
    if not isinstance(committed, dict):
        return
    shrunk = [(where, gone) for where, gone, _ in _shrunk(committed, document)
              if where.split(".")[0] not in _KNOWN_DROPPABLE]
    if not shrunk:
        return
    lines = ["   · %s 少了:%s" % (where, gone if not isinstance(gone, list)
                                  else ", ".join(str(g)[:60] for g in gone[:6]))
             for where, gone in shrunk]
    if allow:
        print("⚠️ %s/domain.yaml 有 %d 处**内容变少**(--allow-shrink 已放行):"
              % (domain, len(shrunk)))
        print("\n".join(lines))
        return
    raise SystemExit(
        "✗ 拒绝写 %s/domain.yaml —— 生成出来的**内容比现在少**:\n%s\n"
        "   「少了一格」没有任何一条闸会喊,所以这里拦住。\n"
        "   确认是**有意**删的(比如按 ADR 删掉一条 mutation),加 --allow-shrink 重跑;\n"
        "   不是有意的,就是漏了一个 manifest extra —— 去 Manager(manifest={...}) 里补。"
        % (domain, "\n".join(lines)))


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("domain", choices=sorted(MANAGERS))
    parser.add_argument("--check", action="store_true",
                        help="只比对,不写;有漂移则退出码 1")
    parser.add_argument("--allow-shrink", action="store_true",
                        help="放行「生成结果比现在少」——**有意删东西时才用**,会打印少了什么")
    args = parser.parse_args(argv)

    manager_cls = _load(args.domain)
    document = build(manager_cls)
    text = render(document, args.domain)
    target = os.path.join(REPO, args.domain, "domain.yaml")

    current = open(target, encoding="utf-8").read() if os.path.isfile(target) else None
    _refuse_silent_drop(current, document, args.domain)
    if not args.check:
        _refuse_silent_shrink(current, document, args.domain, args.allow_shrink)
    if args.check:
        if current == text:
            print("✓ %s/domain.yaml 与类一致" % args.domain)
            return 0
        print("✗ %s/domain.yaml 漂移 —— 跑 "
              "`python3 domain/ops/gen-citizen-manifest.py %s`" % (args.domain, args.domain))
        import difflib
        for line in list(difflib.unified_diff((current or "").splitlines(),
                                              text.splitlines(),
                                              "committed", "reflected", lineterm=""))[:60]:
            print("  " + line)
        return 1

    with open(target, "w", encoding="utf-8") as stream:
        stream.write(text)
    print("✓ wrote %s/domain.yaml" % args.domain)
    return 0


if __name__ == "__main__":
    sys.exit(main())
