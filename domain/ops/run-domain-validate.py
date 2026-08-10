#!/usr/bin/env python3
"""跑**每个域自己声明的** `ops.validate`(ADR 0103)。

    python3 domain/ops/run-domain-validate.py            # 全部域
    python3 domain/ops/run-domain-validate.py workitem   # 只跑一个
    python3 domain/ops/run-domain-validate.py --list     # 只列不跑

## 为什么需要这个东西

`*/domain.yaml` 的 `ops.validate` 一直**没有执行者**。它进了 agent 面的 catalog
(`.gen/domain-capabilities.v1.json` → 域管理者 profile 读得到「本域怎么验」),
但 CI 是**各自硬编码**一份近似的命令 —— 于是同一件事有两份清单,而且:

  · 声明的那份没人跑 → 往里加一条闸,加了等于没加
  · CI 那份不在 manifest 里 → agent 读到的"怎么验本域"是不全的

2026-08-11 实测:守着整个公民迁移的三个闸
(`selftest_model` 117 条 · `selftest_manager` 35 条 · `selftest_citizen_path`
「直写恒为零」)**一个都不在 CI 里**,也不在任何域的 `ops.validate` 里 ——
它们只在有人手动想起来的时候跑。

⇒ 本脚本让声明成为**唯一**那份清单:CI 调它,agent 读同一份 manifest。

## 纪律

失败**不早退** —— 全部跑完再汇总。早退会让"还有几处坏"变成"至少一处坏",
而修的人需要前者(同 `_refuse_silent_shrink` 的判断)。

依赖面:stdlib + PyYAML。
"""
import os
import subprocess
import sys

import yaml

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def domains():
    """按域名排序返回 `(域, [命令…])` —— 只收声明了 `ops.validate` 的。"""
    out = []
    for name in sorted(os.listdir(REPO)):
        manifest = os.path.join(REPO, name, "domain.yaml")
        if not os.path.isfile(manifest):
            continue
        with open(manifest, encoding="utf-8") as stream:
            doc = yaml.safe_load(stream) or {}
        commands = ((doc.get("ops") or {}).get("validate")) or []
        if commands:
            out.append((name, list(commands)))
    return out


def main(argv):
    only = [a for a in argv if not a.startswith("-")]
    listing = "--list" in argv
    failures = []
    total = 0

    for name, commands in domains():
        if only and name not in only:
            continue
        print("── %s ─────────────────────────────────────────" % name)
        for command in commands:
            total += 1
            if listing:
                print("   · %s" % command)
                continue
            done = subprocess.run(command, shell=True, cwd=REPO,      # noqa: S602
                                  capture_output=True, text=True)
            ok = done.returncode == 0
            print("   %s %s" % ("✓" if ok else "✗", command))
            if not ok:
                tail = (done.stdout or "") + (done.stderr or "")
                for line in tail.strip().splitlines()[-6:]:
                    print("       %s" % line)
                failures.append((name, command))

    if listing:
        print("\n共 %d 条声明的校验命令。" % total)
        return 0
    print("\ndomain ops.validate: %d 条 · %d 败" % (total, len(failures)))
    for name, command in failures:
        print("   ✗ %s :: %s" % (name, command))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
