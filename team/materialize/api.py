"""team/materialize/api.py — materialize 引擎的唯一公共门(ADR 0055 / docs/design/install-architecture.md §4)。

外部消费者(team-ops / brain-mcp / e2e / gateway / workflows)一律经此门用 materialize:

    from materialize import api          # 需 team/ 在 sys.path(包边界,稳定)
    roster = api.roster()                # 解析后的 roster
    v      = api.role_view(role, roster) # 单角色派生视图(hand/project/skills/mcp/description)
    tools  = api.tools_view()            # 资源→端点视图(mcp/cli)
    engines = api.hands()                # 引擎注册表(hands.yaml;位置由门屏蔽)
    api.usage.record(...)                # 运行态用量台账
    api.paths.resolve_hermes_home()      # 运行态路径解析
    api.validate()                       # 一致性闸 → (rc, output)
    api.compile()                        # 声明 → .gen 制品(profiles + views)

设计契约(§3):
- 本门是全仓**唯一**一处操作 materialize 内部 sys.path 的地方。消费者不再 sys.path.insert
  `.../materialize/model`;内部模块一移,只改本文件,消费者零感知。
- compile/deploy 有副作用(写 .gen / 落手);model/roster/hands/role_view/tools_view 纯读。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))   # team/materialize/
_TEAM = os.path.dirname(_HERE)                        # team/
_REPO = os.path.dirname(_TEAM)                        # repo root

# ── 内部 path 自举(全仓唯一一处 materialize 内部 sys.path 操作)──────────────────
# 把内部子目录加进 sys.path,让内部模块的裸 import(import roster_resolver / oc_paths / emit …)
# 继续工作。子目录若在阶段2重排,只改这一处清单。
for _sub in ("model", "compile", "state"):
    _p = os.path.join(_HERE, _sub)
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

# 重导内部模块(消费者可 api.resolver / api.emit / api.usage / api.paths;优先用下方便捷函数)
import roster_resolver as resolver   # noqa: E402
import emit                          # noqa: E402
import oc_usage as usage             # noqa: E402
import oc_paths as paths             # noqa: E402
import projector                     # noqa: E402  (render 后端;消费者可 api.projector)
import plugins                       # noqa: E402  (cc-plugin 物化命令出处)

import yaml as _yaml                 # noqa: E402


# 真相源路径(门屏蔽内部约定):真 roster/resources 在 core/。
# ⚠️ resolver.load_roster() 无参默认加载 roster.example.yaml(3 角色 fixture,仅 selftest 用);
# 生产真相是 core/roster.yaml(33 角色)。本门默认加载**真** roster,消费者不必自拼路径。
CORE_ROSTER = os.path.join(_TEAM, "core", "roster.yaml")


# ── 读侧:模型 / 角色 / 资源 / 引擎(纯函数,无副作用)────────────────────────────
def roster(path=None):
    """解析后的**真** roster(core/roster.yaml,含 defaults + 全量 roles)。
    传 path 可覆盖(如 selftest fixture)。"""
    return resolver.load_roster(path or CORE_ROSTER)


def resources(path=None, normalize=True):
    """解析后的资源注册表。"""
    return resolver.load_resources(path, normalize)


def role_view(role, roster_data):
    """单角色派生视图(name/hand/project/skills/mcp/description),selector 已压平。"""
    return resolver.role_view(role, roster_data)


def role_by_name(roster_data, name):
    return resolver.role_by_name(roster_data, name)


def tools_view(registry=None):
    """资源→端点视图({name: {transport, endpoint, targets, kind, ...}}),派生自 resources.yaml。"""
    return resolver.tools_view(registry)


def model():
    """完整团队模型:roster + resources(均解析后)。"""
    return {"roster": resolver.load_roster(), "resources": resolver.load_resources()}


def hands():
    """引擎注册表(hands.yaml)。ADR 0055 后 hands.yaml 迁 core/;本门优先读 core/,回落 render/,
    位置变化对消费者透明。"""
    for cand in (os.path.join(_TEAM, "core", "hands.yaml"),
                 os.path.join(_HERE, "compile", "hands.yaml")):
        if os.path.isfile(cand):
            with open(cand, encoding="utf-8") as f:
                return _yaml.safe_load(f) or {}
    raise FileNotFoundError("hands.yaml 未找到(core/ 或 render/)")


def agents():
    """Stable AgentRef directory derived from Team roles and peer hand engines."""
    task_capabilities = {"task:create-self", "task:delegate", "task:orchestrate"}
    roster_data = roster()
    out = {}
    for role in roster_data.get("roles", []) or []:
        name = role.get("name")
        if not name:
            continue
        view = role_view(role, roster_data)
        capabilities = {"task:create-self"}
        if view.get("is_orchestrator"):
            capabilities.update({"task:delegate", "task:orchestrate"})
        view["task_capabilities"] = sorted(capabilities)
        view["delegate_agent_refs"] = ["*"] if "task:delegate" in capabilities else []
        out["agent://%s" % name] = view
    for name, descriptor in (hands().get("hands") or {}).items():
        ref = "agent://%s" % name
        task = descriptor.get("task") or {}
        capabilities = set(task.get("capabilities") or [])
        unknown = capabilities - task_capabilities
        if unknown:
            raise ValueError("%s has unknown Task capabilities %s" % (ref, sorted(unknown)))
        if "task:orchestrate" in capabilities and "task:delegate" not in capabilities:
            raise ValueError("%s task:orchestrate requires task:delegate" % ref)
        delegate_to = list(task.get("delegate_to") or [])
        if delegate_to and "task:delegate" not in capabilities:
            raise ValueError("%s delegate_to requires task:delegate" % ref)
        out.setdefault(ref, {
            "name": name,
            "hand": name,
            "project": "*",
            "description": ((descriptor.get("card") or {}).get("display")
                            or descriptor.get("routing") or name),
            "is_orchestrator": name == "hermes",
            "task_capabilities": sorted(capabilities),
            "delegate_agent_refs": delegate_to,
        })
    all_refs = frozenset(out)
    for ref, descriptor in out.items():
        delegates = descriptor.get("delegate_agent_refs") or []
        if delegates == ["*"]:
            descriptor["delegate_agent_refs"] = sorted(all_refs - {ref})
            continue
        unknown = set(delegates) - all_refs
        if unknown:
            raise ValueError("%s delegates to unknown Agents %s" % (ref, sorted(unknown)))
    return out


# ── 写侧:校验 / 编译(有副作用,子进程隔离,返回结果供消费者判断)──────────────────
def validate(regen=False):
    """一致性闸(validate_roster)。返回 (rc, combined_output)。regen=True 顺带重生成 .gen。"""
    import subprocess
    cmd = [sys.executable, os.path.join(_HERE, "model", "validate_roster.py")]
    if regen:
        cmd.append("--regen")
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def render_profiles():
    """gen-profiles(声明 → .gen/profiles + roles.tsv);返回 (rc, combined_output)。"""
    import subprocess
    r = subprocess.run([sys.executable, os.path.join(_HERE, "compile", "hermes", "gen-profiles.py")],
                       capture_output=True, text=True)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def render_portal(timeout=60):
    """gen-portal-view(→ .gen/portal.json,webui 门户数据);best-effort,返回 rc(异常→None)。"""
    import subprocess
    try:
        r = subprocess.run([sys.executable, os.path.join(_HERE, "compile", "views", "gen-portal-view.py")],
                           capture_output=True, timeout=timeout)
        return r.returncode
    except Exception:
        return None


def compile(hands=None):  # noqa: A001 —— 门上的动词名,故意与 builtin 同名(api.compile)
    """声明 → .gen 制品(gen-profiles + 视图)。hands 预留(当前全量)。
    返回 [(script, rc, output), ...]。"""
    import subprocess
    scripts = [
        os.path.join(_HERE, "compile", "hermes", "gen-profiles.py"),
        os.path.join(_HERE, "compile", "views", "gen-roster-view.py"),
        os.path.join(_HERE, "compile", "views", "gen-portal-view.py"),
        os.path.join(_HERE, "serve", "build_bundle.py"),   # ADR 0055:bundle 与制品原子刷新
    ]
    outs = []
    for s in scripts:
        r = subprocess.run([sys.executable, s], capture_output=True, text=True)
        outs.append((s, r.returncode, (r.stdout or "") + (r.stderr or "")))
    return outs


def deploy(all=True, board=None):  # noqa: A002 —— 门动词
    """让声明**生效落到手**(= install-team:materialize profiles 进 live hermes-home)。
    这正是 team-ops"最后一步落手"的正名(ADR 0055 §4.2:耦合在契约不在路径)。
    过渡期 = 薄封装 install-team.sh(§7 步4 溶解留 shim);须在 hermes-agent 容器内跑(需 hermes CLI)。
    ⚠️ 写 live hermes-home + 可能 restart hermes-agent —— 需部署机权限,由创始人在部署机执行。返回 (rc, output)。"""
    import subprocess
    cmd = ["bash", os.path.join(_HERE, "install", "install-team.sh")]
    if all:
        cmd.append("--all")
    if board:
        cmd += ["--board", board]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


# 常用路径常量(供消费者定位,不必自拼)
TEAM_DIR = _TEAM
REPO_DIR = _REPO
MATERIALIZE_DIR = _HERE
