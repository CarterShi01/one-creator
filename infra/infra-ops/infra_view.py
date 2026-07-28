#!/usr/bin/env python3
"""infra_view.py — infra.api → 能力注册表的声明读面(ADR 0068)。

产能视角(cockpit 基础设施 tab 的 read-model):按 category(+ mechanism 的 domain)分组,
每个能力原子给两组同构字段(契约见 docs/briefs/infra-abstraction-registry-and-recon.md §9):
  说明书(静态)   what · category · domain · layer · declared_in · recover_how
  管理指标(存量)  presence · health(ok/red/skip)· critical · freshness_hours

不重复造轮子:health 直接复用 doctor.py。但分两种模式(2026-07-27):
  `build(live=True)`  — 实时跑 `doctor.run_check`。CLI 默认,人在终端看就该实时。
  `build(live=False)` — 只读 `doctor` 落的 `infra/.state/health.json`。座舱快照用
                        (那是 HTTP 请求路径,不能背全量探测的成本)。
两种模式下**声明字段都是实时读 yaml** —— 只有健康/新鲜度这两个指标分开。
只读声明,不碰 doctor.py / gen-system-view.py。Machine/Hand/Component 三份 core 声明经
infra.api 合成一次,本文件不感知 YAML 布局。

用法:
    python3 infra/infra-ops/infra_view.py           # 打印按 category 分组的人读视图(实时探测)
    python3 infra/infra-ops/infra_view.py --json    # 打印 build() 的 JSON
    python3 infra/infra-ops/infra_view.py --landed  # 不探测,只读落盘(= 座舱看到的那份)
"""
import json
import os
import sys

try:
    import yaml
except ImportError:
    sys.exit("ERROR: 需要 PyYAML")

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))   # infra/infra-ops/ → 仓库根

sys.path.insert(0, HERE)
sys.path.insert(0, REPO)
import doctor  # noqa: E402  同目录的 doctor.py,复用 run_check(零逻辑分叉)
import task_backend_resolver as backend_resolver  # noqa: E402
from infra import api as infra_api  # noqa: E402

CATEGORY_ORDER = ["machine", "hand", "mechanism", "hardware", "account"]
CATEGORY_LABEL = {"machine": "机器", "hand": "手", "hardware": "硬件",
                   "mechanism": "脑的机制", "account": "账号"}
DOMAIN_ORDER = ["scheduling", "knowledge-storage", "io-access", "routing", "runtime-substrate"]
DOMAIN_LABEL = {"scheduling": "调度·编排", "knowledge-storage": "知识·存储",
                "io-access": "接入·IO", "routing": "路由·调用",
                "runtime-substrate": "运行时基底"}


def _landed_results():
    """读 doctor 落的盘。**文件不存在就抛**。

    为什么不宽容成"空结果":那会让每个组件都退回 `skip`。而 `skip` 在本系统里有
    确切含义 —— "只声明、有意不检"。于是"体检压根没跑过"会被显示成
    "全部组件都不需要检" —— 一块看上去风平浪静的面板,而真相是你对系统健康
    一无所知。**会撒谎的判据比没有判据更危险。**

    为什么不新增一个 `unknown` 值:快照契约已经把这个字段钉死在 `ok|red|skip`
    (`brain-mcp/gate/egress.py` 与公网侧 `contract/snapshot.ts` 两处),凭空多一个值
    会当场打破契约。抛一下反而是现成且诚实的通道:调用方(projection)的 `probe()`
    会把它变成 `sources.infra.ok=false`,面板据此说"拿不到",与 `health` 源同一个口径。
    """
    if not os.path.isfile(doctor.STATE_PATH):
        raise FileNotFoundError(
            "体检结果不存在 —— 先在宿主跑一次 `python3 infra/infra-ops/doctor.py`"
            "(它会写 infra/.state/health.json)")
    with open(doctor.STATE_PATH, encoding="utf-8") as f:
        return (json.load(f) or {}).get("results") or {}


def _atom(c, live=True, landed=None):
    spec = c.get("doctor") or {}
    check = spec.get("check")
    if live:
        health, detail = doctor.run_check(check, timeout_s=spec.get("timeout_s"))
        fresh = doctor.freshness_hours(check, detail)
    else:
        # 读盘。这里的 `skip` 是真的"本次体检没覆盖到它" —— 因为能走到这一步,
        # 就意味着体检**确实跑过**(没跑过的情况已经在 `_landed_results()` 抛掉了)。
        r = (landed or {}).get(str(c.get("name"))) or {}
        health = r.get("state") or "skip"
        detail = r.get("detail") or "本次体检未覆盖该组件"
        fresh = r.get("freshness_hours")      # 老版 state 文件没这个键 → None
    return {
        # 说明书(静态)—— 纯声明层,无论哪种模式都是**实时读 yaml**
        "name": c.get("name"),
        "ref": c.get("ref"),
        "title": c.get("title"),
        "description": c.get("description"),
        "category": c.get("category", "mechanism"),   # 缺省视同既有条目未升级前的隐式态
        "domain": c.get("domain"),
        "layer": c.get("layer"),
        "platform": c.get("platform"),
        "engine": c.get("engine"),
        "machine_ref": c.get("machine_ref"),
        "status": c.get("status"),
        "modes": list(c.get("modes") or []),
        "declared_in": c.get("declared_in"),
        "recover_how": (c.get("recovery") or {}).get("how"),
        # 管理指标(存量)—— live 时现探,否则读 doctor 落的盘
        "presence": c.get("presence"),
        "health": health,
        "health_detail": detail,
        "critical": bool(c.get("critical")),
        "freshness_hours": fresh,
        "provides": list(c.get("provides") or []),
        "task_backend": c.get("task_backend"),
    }


def build(core_dir=None, live=True):
    """产能视角 read-model。

    `live=True`(CLI 默认):实时跑 `doctor.run_check` —— 人在终端手动看时就该是实时的。
    `live=False`(座舱快照):只读 `doctor` 落的盘。

    ★ 为什么要这个开关(2026-07-27):本函数被 `brain-mcp/projection/adapters/infra` 当库用,
      而那是 **HTTP 请求路径**。原来每个快照请求都会把 system.yaml 声明的全部组件
      现跑一遍 check(含多次 `docker ps` 与一次 `docker exec` 钻进别的容器)。
      那是运维探针的成本,不该压在页面请求上 —— 与 `adapters/health` 同一条纪律。
    """
    resources = infra_api.resources(core_dir)
    landed = None if live else _landed_results()
    atoms = [_atom(resource, live, landed) for resource in resources]
    health_by_name = {atom["name"]: atom["health"] for atom in atoms}
    backend_specs = {spec["ref"][len("infra://"):]: spec
                     for spec in infra_api.task_backend_specs(core_dir)}
    for atom in atoms:
        if atom.get("task_backend"):
            spec = backend_specs[atom["name"]]
            atom["task_backend"] = backend_resolver.provider_descriptor(
                spec, backend_resolver.provider_health(spec, health_by_name))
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
    try:
        view = build(live="--landed" not in sys.argv)
    except FileNotFoundError as e:
        # --landed 且还没落过盘。给一句人话,不甩栈。
        sys.exit(f"ERROR: {e}")
    if "--json" in sys.argv:
        print(json.dumps(view, ensure_ascii=False, indent=2))
    else:
        _print_human(view)


if __name__ == "__main__":
    main()
