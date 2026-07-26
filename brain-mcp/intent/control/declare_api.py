"""brain-mcp · declare_api — 声明层写工具(ADR 0072 补 0071 在隧道路径上的缺口)。

**为什么需要它**:ADR 0071 裁定功能对等、让公网能建 project / 改 team 声明,但那条链路是
「公网 → bus 意图 → dumper/apply.py」。ADR 0072 把主路换成隧道直调 brain-mcp 之后,
这两个能力**在 MCP 工具面上并不存在** —— brain-mcp 有 memory_write / squad_set / team_commit,
唯独没有"建项目"和"改 team 声明"。不补,0071 的对等在新主路上就落空了。

**不重写实现**:两个工具直接调 `dumper/apply.py` 的 `_apply_project` / `_apply_team` ——
那里已经有全部该有的东西(声明层落盘 · category/division 值域对账 · exposure 单向门保护 ·
team 改动过 validate_roster 否则整文件回滚 · 保留注释的文本手术 · 派生视图重生)。
bus 路径与隧道路径**共用同一份 applier**,两条路不可能漂移。

座舱面工具(改的是团队与项目名册,属治理动作,不进手面失明集)。
"""
from __future__ import annotations   # 注解延迟求值 → 无 mcp 的 selftest 也能 import

import os
import sys

try:
    from mcp.server.fastmcp import Context
except ModuleNotFoundError:          # selftest 环境无 mcp
    Context = object

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))   # intent/control → intent → brain-mcp → repo


def _appliers():
    """惰性接 dumper(它自带 _bootstrap)。返回 (apply 模块, intents 模块)。"""
    d = os.path.join(_REPO, "dumper")
    if d not in sys.path:
        sys.path.insert(0, d)
    import _bootstrap  # noqa: F401
    import apply as A
    import intents as I
    return A, I


def project_upsert(slug, description, title=None, category=None, division=None, intent_id=None):
    """建/改一个项目声明 → `project/core/<slug>.yaml`(ADR 0069 声明层,在 git 里)。

    幂等 upsert。**exposure 不可由本工具设** —— 它是数据 scope 的单向门,只能创始人在私域改
    (ADR 0071 §4);已存在项目的 exposure 原样保留。
    """
    A, I = _appliers()
    it = I.validate({
        "id": intent_id or "mcp-project", "target": "project", "op": "upsert",
        "slug": slug, "title": title, "category": category, "division": division,
        "content": description,
    })
    return A._apply_project(it)


def team_upsert(scope, name, body, intent_id=None):
    """建/改一条 team 声明。scope=resource → resources.yaml;scope=role → roster.yaml。

    `body` = 该条目的 YAML 映射体(**不含 name**,name 从参数来)。
    写入后跑 `validate_roster.py`,**红则整文件回滚并报错** —— 安全不靠"不让写",
    靠既有的 as-code 闸(ADR 0071 §五二)。
    """
    A, I = _appliers()
    it = I.validate({
        "id": intent_id or "mcp-team", "target": "team", "op": "upsert",
        "scope": scope, "slug": name, "content": body,
    })
    return A._apply_team(it)


def register(mcp, *, io, persona=None):
    @mcp.tool()
    async def project_upsert_tool(slug: str, description: str, title: str | None = None,
                                  category: str | None = None, division: str | None = None,
                                  ctx: Context | None = None) -> dict:
        """建/改项目声明(project/core/<slug>.yaml)。exposure 不可由此设(单向门,私域改)。"""
        return await io(project_upsert, slug, description, title, category, division)

    @mcp.tool()
    async def team_upsert_tool(scope: str, name: str, body: str,
                               ctx: Context | None = None) -> dict:
        """建/改 team 声明。scope=resource|role;body=条目 YAML 体(不含 name)。过 validate_roster 否则回滚。"""
        return await io(team_upsert, scope, name, body)

    # 工具名对外是 project_upsert / team_upsert(去掉 _tool 后缀由 FastMCP 按函数名取,
    # 这里显式改名以对齐 persona.DECLARE 的声明)。
    project_upsert_tool.__name__ = "project_upsert"
    team_upsert_tool.__name__ = "team_upsert"


def selftest():
    """离线自检:两个纯函数可调、走的是 dumper 的同一份 applier、非法输入被既有闸挡。"""
    import tempfile
    ok = []

    def chk(d, c, got=None):
        print(("  ✓ " if c else "  ✗ ") + d + ("" if c else f"  | got: {got!r}"))
        ok.append(bool(c))

    A, I = _appliers()
    chk("复用 dumper 的 applier(不是第二份实现)",
        A._apply_project.__module__ == "apply" and A._apply_team.__module__ == "apply")

    core = os.path.join(_REPO, "project", "core")
    slug = "selftest-declare-api"
    path = os.path.join(core, f"{slug}.yaml")
    hh = tempfile.mkdtemp(prefix="oc-declare-")
    saved = {k: os.environ.get(k) for k in ("HERMES_HOME", "OC_PROJECTS_ROOT")}
    for k in saved:
        os.environ.pop(k, None)
    os.environ["HERMES_HOME"] = hh
    try:
        r = project_upsert(slug, "自检:经 MCP 工具建的项目", title="Declare API", category="lab")
        chk("project_upsert 落到声明层", r.get("created") and os.path.isfile(path), r)
        import yaml as _y
        doc = _y.safe_load(open(path, encoding="utf-8"))
        chk("exposure 一律 private(工具设不了)", doc.get("exposure") == "private", doc)

        try:
            project_upsert(slug + "-bad", "x", category="NOT-A-CATEGORY")
            chk("非法 category 被既有闸挡", False)
        except I.Rejected:
            chk("非法 category 被既有闸挡", True)

        try:
            team_upsert("resource", "selftest-declare-skill", "description: 缺 labels 的条目\n")
            chk("team 改动过不了 validate_roster 时应拒", False)
        except I.Rejected:
            chk("team 改动过不了 validate_roster 时应拒", True)
    finally:
        for p in (path, os.path.join(core, f"{slug}-bad.yaml")):
            if os.path.isfile(p):
                os.remove(p)
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        import subprocess
        subprocess.run([sys.executable, os.path.join(_REPO, "project", "materialize",
                                                     "compile", "views", "gen-projects-view.py")],
                       capture_output=True, text=True, timeout=60)

    print(f"\ndeclare_api selftest: {sum(ok)} 过 · {len(ok) - sum(ok)} 败")
    return all(ok)


if __name__ == "__main__":
    sys.exit(0 if selftest() else 1)
