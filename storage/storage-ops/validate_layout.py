#!/usr/bin/env python3
"""Validate the Storage Catalog schema and cross-field invariants."""

from __future__ import annotations

import argparse
import copy
import sys
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from storage.validation import DEFAULT_LAYOUT, load_document, validation_errors  # noqa: E402


def _selftest(document):
    checks = []

    def red(name, mutate, needle):
        probe = copy.deepcopy(document)
        mutate(probe)
        errors = validation_errors(probe)
        ok = any(needle in item for item in errors)
        checks.append(ok)
        print(("PASS " if ok else "FAIL ") + name)
        if not ok:
            print("  expected %r in %r" % (needle, errors))

    def store(probe, sid):
        return next(item for item in probe["stores"] if item["id"] == sid)

    red("绝对路径会红", lambda p: store(p, "desk.files").update(path="/tmp/desk"),
        "path must be relative")
    red("路径穿越会红", lambda p: store(p, "project.memory").update(path="../memory/{project}"),
        "traversal")
    red("global Desk 不能偷偷加入 principal 变量", lambda p: store(p, "desk.files").update(path="durable/desks/{principal}"),
        "requires template vars []")
    red("模板转换语法会红",
        lambda p: store(p, "desk.files").update(path="durable/desks/{principal!r}"),
        "conversions and format specs")
    red("非 provider 不得落 providers", lambda p: store(p, "cache.local").update(path="providers/cache"),
        "non-provider store")
    red("cache 不得搭备份车",
        lambda p: store(p, "cache.local")["recovery"].update(strategy="git-push"),
        "must not ride backup")
    red("recovery export 不得成为正常读面",
        lambda p: store(p, "recovery.record-export")["custody"].update(normal_read=True),
        "custody.normal_read=false")
    red("两个 store 不得写同一路径",
        lambda p: store(p, "ledger.usage").update(path="durable/git/ledgers/audit"),
        "physical path collides")
    red("Desk 必须是 global/filesystem/git",
        lambda p: store(p, "desk.files")["backend"].update(versioning="none"),
        "desk.files must be")
    red("普通 Git 不接含 secret 的 store",
        lambda p: store(p, "platform.users")["custody"].update(
            secret_policy="contains-secrets"),
        "must not use ordinary Git")
    red("SQLite 不能声明 Git versioning",
        lambda p: store(p, "oc.object-db")["backend"].update(versioning="git"),
        "sqlite backend must be relational and unversioned")
    red("provider-native 必须由 provider 管版本",
        lambda p: store(p, "provider.hermes.home")["backend"].update(versioning="none"),
        "provider-native format requires provider versioning")

    print("\nlayout validator selftest: %d 过 · %d 败" % (
        sum(checks), len(checks) - sum(checks)))
    return all(checks)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--layout", default=str(DEFAULT_LAYOUT))
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    try:
        document = load_document(args.layout)
        errors = validation_errors(document)
    except Exception as exc:  # environment/unreadable schema is a hard failure
        print("FAIL Storage layout unreadable: %s" % exc)
        return 1
    if errors:
        for error in errors:
            print("FAIL " + error)
        return 1
    print("PASS Storage layout (%d stores, version %s)" % (
        len(document["stores"]), document["layout_version"]))
    return 0 if not args.selftest or _selftest(document) else 1


if __name__ == "__main__":
    raise SystemExit(main())
