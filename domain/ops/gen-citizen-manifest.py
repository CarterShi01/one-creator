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
            "command_exposure": operation.command_exposure,
            "validate_after": [validator.command() for validator in operation.validators],
            "status": operation.status,
        })

    ops = dict(extra.get("ops") or {})
    derived_validate = []
    for mutation in mutations:
        for command in mutation["validate_after"]:
            if command not in derived_validate:
                derived_validate.append(command)
    if derived_validate:
        ops = {"validate": derived_validate,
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
        },
        "refs": {"schemes": sorted({c.scheme() for c in owned})},
        "resources": {
            "providers": list(extra.get("providers") or []),
            "api_bindings": list(extra.get("api_bindings") or []),
            "read": read_items,
        },
        "mutations": mutations,
        "ops": ops,
        "manager": _manager_block(manager_cls, extra),
        "commands": list(extra.get("commands") or []),
        "disclosure": {
            "l0": {"route": "domain-summary"},
            "l1": {"command_bundle": (extra["commands"][0]["name"]
                                      if extra.get("commands") else domain)},
            "l2": {"resources": list(extra.get("disclosure_l2") or [])},
            # `exposure="internal"` 的写**仍进 mutations**(manifest 得如实说
            # 谁能改这个域的 truth),但**不进 L3 披露包** —— 手面上没有那个动词。
            "l3": {"tools": [m["name"] for m in mutations
                             if m["command_exposure"] == "l3"]},
        },
    }
    return document

def _manager_block(manager_cls, extra):
    """`manager` 段。`note` 给了才出 —— 空 note 与「没有 note」在 YAML 里不是一回事。"""
    block = {"status": "implemented", "profile": manager_cls.__profile__,
             "hand": extra["hand"], "skills": list(extra.get("skills") or []),
             "tasks": list(extra.get("tasks") or [])}
    if extra.get("manager_note"):
        block["note"] = extra["manager_note"]
    return block


def render(document, domain):
    body = yaml.safe_dump(document, allow_unicode=True, default_flow_style=False,
                          sort_keys=False, width=100)
    return HEADER.format(domain=domain) + body


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("domain", choices=sorted(MANAGERS))
    parser.add_argument("--check", action="store_true",
                        help="只比对,不写;有漂移则退出码 1")
    args = parser.parse_args(argv)

    manager_cls = _load(args.domain)
    text = render(build(manager_cls), args.domain)
    target = os.path.join(REPO, args.domain, "domain.yaml")

    current = open(target, encoding="utf-8").read() if os.path.isfile(target) else None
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
