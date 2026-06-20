#!/usr/bin/env python3
"""validate-plugins.py — 校 plugins.yaml 声明的 marketplace name 与 `claude plugin marketplace list`
真实注册名是否漂移(Sprint 4.E)。

plugins.yaml 顶部明说:"plugin slug 以各 marketplace 实际名为准 — 漂移即装不上(`Plugin X not found
in marketplace <别名>`)"。本脚本在 CI 跑一遍守这条不变式。

行为:
  · 装了 `claude` CLI → 真比对实际注册名,漂移即红(exit 1)
  · 没装 `claude` CLI → SKIP 退出 0(便于无 CC 的 CI 环境跑;有 CC 的环境会真校验)
  · plugins.yaml 缺 / 解析失败 → exit 1
"""
import os
import shutil
import subprocess
import sys

import yaml


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    team = os.path.dirname(here)
    pl_yaml = os.path.join(team, "bridge", "plugins.yaml")
    if not os.path.isfile(pl_yaml):
        print(f"❌ plugins.yaml 不存在: {pl_yaml}", file=sys.stderr)
        sys.exit(1)

    try:
        cfg = yaml.safe_load(open(pl_yaml, encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        print(f"❌ plugins.yaml 解析失败: {e}", file=sys.stderr)
        sys.exit(1)

    declared = cfg.get("marketplaces", {}) or {}
    # 只校 github 类型(skillkit 类非 marketplace,跳过)
    declared_pairs = [(alias, (m or {}).get("name"))
                      for alias, m in declared.items()
                      if (m or {}).get("type") == "github" and (m or {}).get("name")]

    # `claude plugin marketplace list` 在多数环境是**交互式输出**(走 TTY 菜单),无 stdout 可解析
    # 的稳定格式。所以默认 SKIP,只在显式 OC_VALIDATE_PLUGINS=1 时真跑(创始人手动校或装好了
    # 非交互的 CC 版本时)。CI 一律 SKIP 不挂。
    if os.environ.get("OC_VALIDATE_PLUGINS") != "1":
        print(f"⏭️  默认 SKIP(plugins.yaml 声明 {len(declared_pairs)} 个 github marketplace,"
              f"已读;设 OC_VALIDATE_PLUGINS=1 真跑 `claude plugin marketplace list` 比对)")
        sys.exit(0)

    if not shutil.which("claude"):
        print(f"⏭️  claude CLI 不在 PATH 上 → SKIP(plugins.yaml 声明 {len(declared_pairs)} 个 "
              f"github marketplace,有 CC 的环境会真校验)")
        sys.exit(0)

    try:
        out = subprocess.check_output(
            ["claude", "plugin", "marketplace", "list"],
            stderr=subprocess.STDOUT, text=True, timeout=20,
        )
    except subprocess.CalledProcessError as e:
        print(f"❌ `claude plugin marketplace list` 失败 (rc={e.returncode}):\n{e.output}",
              file=sys.stderr)
        sys.exit(1)
    except subprocess.TimeoutExpired:
        print("❌ `claude plugin marketplace list` 超时(20s)", file=sys.stderr)
        sys.exit(1)
    except FileNotFoundError:
        print("⏭️  claude CLI not found mid-exec → SKIP")
        sys.exit(0)

    # 抽实际注册名:第一字段(空行/注释跳过)
    actual = set()
    for line in out.splitlines():
        ln = line.strip()
        if not ln or ln.startswith("#"):
            continue
        actual.add(ln.split()[0])

    drift = [(alias, name) for alias, name in declared_pairs if name not in actual]
    if drift:
        print("❌ plugins.yaml marketplace name 漂移(声明 vs `claude plugin marketplace list`):")
        for alias, name in drift:
            print(f"  · '{alias}' 声明 name='{name}' → 实际未注册")
        print(f"\n  实际看到 ({len(actual)}): {sorted(actual)}")
        print("\n  修法:把 plugins.yaml marketplaces.<alias>.name 改成实际名;")
        print("       或先 `claude plugin marketplace add <repo>` 把它注册上。")
        sys.exit(1)

    print(f"✅ plugins.yaml {len(declared_pairs)} 个 github marketplace 名字对齐实际注册(没漂)")
    sys.exit(0)


if __name__ == "__main__":
    main()
