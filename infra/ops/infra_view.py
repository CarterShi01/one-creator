#!/usr/bin/env python3
"""infra_view.py — infra/system.yaml → 能力注册表的声明读面(ADR 0067)。

产能视角(cockpit 基础设施 tab 的 read-model):按 category(+ mechanism 的 domain)分组,
每个能力原子给两组同构字段(契约见 docs/briefs/infra-abstraction-registry-and-recon.md §9):
  说明书(静态)   what · category · domain · layer · declared_in · recover_how
  管理指标(存量)  presence · health(ok/red/skip)· critical · freshness_hours

不重复造轮子:health 直接复用 doctor.py 的 run_check(同一份 check 分发,零逻辑分叉)。
只读声明,不碰 doctor.py / gen-system-view.py(拓扑读面照旧,互不影响 —— 双组织,同一份
system.yaml 各投各的)。

用法:
  python3 infra/ops/infra_view.py         # 打印按 category 分组的人读视图
  python3 infra/ops/infra_view.py --json  # 打印 build() 的 JSON(cockpit 消费用)
"""
import json
import os
import sys

try:
    import yaml
except ImportError:
    sys.exit("ERROR: 需要 PyYAML")

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))   # infra/ops/ → 仓库根

sys.path.insert(0, HERE)
import doctor  # noqa: E402  同目录的 doctor.py,复用 run_check(零逻辑分叉)

CATEGORY_ORDER = ["machine", "hardware", "agent", "mechanism", "account"]
CATEGORY_LABEL = {"machine": "机器", "hardware": "硬件", "agent": "手",
                   "mechanism": "脑的机制", "account": "账号"}
DOMAIN_ORDER = ["scheduling", "knowledge-storage", "io-access", "routing", "runtime-substrate"]
DOMAIN_LABEL = {"scheduling": "调度·编排", "knowledge-storage": "知识·存储",
                "io-access": "接入·IO", "routing": "路由·调用",
                "runtime-substrate": "运行时基底"}


def _freshness_hours(check):
    """backup-age:<dir>:<小时> → 实际新鲜度(小时);其余 check 类型无此度量 → None。"""
    if not check or not check.startswith("backup-age:"):
        return None
    _, _, spec = check.partition(":")
    ok, detail = doctor.check_backup_age(spec)
    import re
    m = re.search(r"([\d.]+)h 前", detail)
    return float(m.group(1)) if m else None


def _atom(c):
    check = (c.get("doctor") or {}).get("check")
    health, detail = doctor.run_check(check)
    return {
        # 说明书(静态)
        "name": c.get("name"),
        "category": c.get("category", "mechanism"),   # 缺省视同既有条目未升级前的隐式态
        "domain": c.get("domain"),
        "layer": c.get("layer"),
        "declared_in": c.get("declared_in"),
        "recover_how": (c.get("recovery") or {}).get("how"),
        # 管理指标(存量)
        "presence": c.get("presence"),
        "health": health,
        "health_detail": detail,
        "critical": bool(c.get("critical")),
        "freshness_hours": _freshness_hours(check),
    }


def build(system_yaml=None):
    sy = system_yaml or os.path.join(REPO, "infra", "system.yaml")
    comps = (yaml.safe_load(open(sy, encoding="utf-8")) or {}).get("components", []) or []
    atoms = [_atom(c) for c in comps]
    buckets = {}
    for a in atoms:
        buckets.setdefault(a["category"], []).append(a)
    for cat, rows in buckets.items():
        rows.sort(key=lambda a: (a.get("domain") or "", a["name"]))
    return {"buckets": buckets, "n": len(atoms)}


def _print_human(view):
    for cat in CATEGORY_ORDER + [c for c in view["buckets"] if c not in CATEGORY_ORDER]:
        rows = view["buckets"].get(cat)
        if not rows:
            continue
        print(f"\n== {CATEGORY_LABEL.get(cat, cat)}({cat}) ==")
        for a in rows:
            icon = {"ok": "✓", "red": "✗", "skip": "·"}.get(a["health"], "?")
            crit = "★" if a["critical"] else " "
            dom = f"[{DOMAIN_LABEL.get(a['domain'], a['domain'])}] " if a.get("domain") else ""
            pres = f" · presence: {a['presence']}" if a.get("presence") else ""
            print(f"  {icon}{crit} {dom}{a['name']:<24} {a['health_detail']}{pres}")
    print(f"\n共 {view['n']} 个能力原子")


def main():
    view = build()
    if "--json" in sys.argv:
        print(json.dumps(view, ensure_ascii=False, indent=2))
    else:
        _print_human(view)


if __name__ == "__main__":
    main()
