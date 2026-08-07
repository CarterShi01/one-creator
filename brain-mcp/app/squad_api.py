"""brain-mcp · squad_api — 每项目 squad 的中心化读写(ADR 0039)。

squad = "本项目这只手开了哪些资源(profile/skill/mcp/plugin)"。真相**脑侧按 slug 存**于
`hermes-home/projects/<slug>/squad.yaml`(与 memory.md/project.yaml 同处,随 hermes-home git 备份),
手经 brain-mcp 按 slug 读、物化到平台原生可见位 —— 这样**手与脑不同机**、**项目非 git** 都成立,
session 断/换机按 slug 拉回即恢复。

squad 是**运行态、不进 as-code roster.yaml**(roster=队伍池子真相;squad=这项目开了谁)。
座舱面注册(/team enable/disable 是 founder 动作;不破 worker 9-意图失明,ADR 0011)。
"""
from __future__ import annotations   # 注解延迟求值 → 无 mcp 的 selftest 也能 import 本模块

import os

import projects_registry as REG
import project as P

try:
    from mcp.server.fastmcp import Context   # 类型注解;容器内由 FastMCP 解析做 ctx 注入
except ModuleNotFoundError:                  # selftest 环境无 mcp(不注册 tool,仅用纯函数)
    Context = object

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

# 手侧可开关的资源 kind(cli=共享态、toolset=Hermes 原生,不在手侧 toggle — 见 ADR 0038)。
KINDS = {"profile": "profiles", "skill": "skills", "mcp": "mcp", "cc-plugin": "plugins"}
_EMPTY = {"profiles": [], "skills": [], "mcp": [], "plugins": []}


def _read(slug):
    """读 squad.yaml → enabled dict(缺文件/缺段 → 空集)。"""
    path = REG.squad_path(slug)
    data = {}
    if yaml and os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
        except (OSError, yaml.YAMLError):
            data = {}
    enabled = (data.get("enabled") or {}) if isinstance(data, dict) else {}
    return {k: list(enabled.get(k) or []) for k in _EMPTY}


def _write(slug, enabled):
    """写回 squad.yaml(中心化权威;随 hermes-home git 备份)。"""
    path = REG.squad_path(slug)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    header = ("# OC project squad (brain-mcp/squad_api.py, ADR 0039)\n"
              "# 本项目手上开了哪些资源(运行态,按 slug,脑侧权威;手经 brain-mcp 物化)。\n")
    body = yaml.safe_dump({"enabled": enabled}, allow_unicode=True, sort_keys=True) \
        if yaml else ""
    with open(path, "w", encoding="utf-8") as f:
        f.write(header + body)


def register(mcp, *, io, persona=None):
    @mcp.tool()
    async def squad_get(project: str | None = None, ctx: Context | None = None) -> dict:
        """读本项目 squad(ADR 0039):返回这只手该开哪些 profile/skill/mcp/plugin。
        真相脑侧按 slug 存(`projects/<slug>/squad.yaml`);手在 SessionStart 按 slug 拉它、
        物化到平台可见位 → session 断/换机都能恢复。slug:显式 project=(主路径);老客户端可回落 launch 目录探测(roots,已废弃)。"""
        slug = await P.slug_only(ctx, project=project)
        if not slug:
            return {"error": "no project resolved:请显式传 project=(roots 自动探测已随 MCP SEP-2577 废弃,仅作兜底)"}
        # configured = squad.yaml 已存在(用户开过)。迁移期未配置时手侧 sync 应 no-op,不剪掉
        # apply 铺的 all-enabled(否则空 squad 会误删全部)。一旦 enable 过即 configured=True。
        return {"slug": slug, "enabled": _read(slug),
                "configured": os.path.isfile(REG.squad_path(slug))}

    @mcp.tool()
    async def squad_set(project: str | None = None, kind: str = "profile",
                        enable: list[str] | None = None, disable: list[str] | None = None,
                        ctx: Context | None = None) -> dict:
        """改本项目 squad(ADR 0039):把若干资源加进/移出本项目的"已开"集(脑侧权威,幂等)。
        kind ∈ {profile, skill, mcp, cc-plugin}(cli/toolset 不是手侧 toggle,不收)。
        '写进脑'即当场持久 + 任何手按同一 slug 都可见(故无需 /team save)。
        手侧物化(库↔可见位)由 adapter 在本调用后据返回的 enabled 集执行。"""
        if kind not in KINDS:
            return {"error": f"kind '{kind}' 非法(应 {sorted(KINDS)});cli/toolset 不在手侧 toggle"}
        slug = await P.slug_only(ctx, project=project)
        if not slug:
            return {"error": "no project resolved:请显式传 project=(roots 自动探测已随 MCP SEP-2577 废弃,仅作兜底)"}
        key = KINDS[kind]
        enabled = _read(slug)
        cur = enabled[key]
        for n in (enable or []):
            if n and n not in cur:
                cur.append(n)
        if disable:
            dset = set(disable)
            cur = [n for n in cur if n not in dset]
        enabled[key] = sorted(cur)
        _write(slug, enabled)
        # 动态触发:项目下拉 = 谁被 enable 进哪些项目 squad → profile 变即重物化 webui 视图(实时)。
        if kind == "profile":
            try:
                import projects_sync
                projects_sync.materialize_views()
            except Exception:
                pass   # 物化失败不拖垮 squad 写(下次 sync / install-team 自愈)
        return {"slug": slug, "kind": kind, "enabled": enabled}
