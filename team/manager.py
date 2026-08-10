"""Team 域的**操作接口**(ADR 0103)—— 同时是 `team-builder` profile 的定义。

取代 `team/domain.yaml` 的 `resources[]`/`mutations[]`/`manager`/`commands`/`disclosure`,
以及 brain-mcp 里 `domains/team/team_resources.py` + `app/team_resources_api.py` +
`app/declare_api.py` 的 team 部分。

## 写面为什么是两个而不是一个(交接槽 008 §2 → lane-a 009 §1.2 裁决 A)

旧 `team_upsert(scope, name, body)` 用一个 `scope` 参数在**两个公民**之间分派:
`role` 写 `roster.yaml`(authority = domain-truth),`resource` 写 `catalog.yaml`
(authority = capability-catalog)。基座五种 kind **全是单 target 条目形**,
类创建期硬闸要求 `parameters == {key} ∪ patch_fields` —— `scope` 无处安放。

所以拆成两个 typed 写。**依据不是"基座逼的",是 `team/domain.yaml` 自己说的** ——
那条 mutation 的 note 白纸黑字:

> `scope=resource` is a **compatibility facade** for `team/core/catalog.yaml`
> **until Capability has its own domain contract**.

两个底层写都带 `exposure="internal"`:**反射不注册工具**,`team_upsert` 仍是手面上
唯一的那个动词。理由(lane-a 009 §1.2):两个都注册 = 给手的 LLM 同一件事两个动词,
而 OC 要压的就是这道边界熵。façade 是给**公网/bus 那条老路**用的,不是给手的第二个入口。

## 读面为什么全走端口

声明层只许 `stdlib + yaml + domain`(ADR 0103 ⑥)。而 team 的读面逻辑
(project 收窄 · selector 收窄 · 路由面渲染 · 候选资源撮合)今天住在
`brain-mcp/domains/team/team_tools.py` 与 `routing.py` —— 那是 brain-mcp 的东西。

G2+G3 阶段**先经端口转调旧实现**,证明接口层可行且零行为风险;
搬实现是 G6 的事(照 goal 打样的 G3→G6 次序)。
"""
from domain import (BodyFile, CitizenError, HumanConfirmation, Manager, ValidatorSpec,
                    read, run_script, write)
from team.model import Resource, Role

# ── 写后校验(基类按名字查,不硬编码路径)──────────────────────────────────
# 与旧 `_apply_team` 同一把闸:validate_roster 查 schema / selector 键 / 资源存在 /
# 硬轴显式 / card↔string 同源 / 路由无环等 8 类不变式,**比任何手写字段白名单都严**。
ROSTER_VALIDATOR = ValidatorSpec("roster", ("team/materialize/model/validate_roster.py",))
_WRITE_VALIDATORS = (ROSTER_VALIDATOR,)

# 规则 10:写成功后**只刷 roster.v1.json**。
#
# ⚠️ 刻意不刷 `portal.json` —— 它除声明外还聚合**运行态**(hermes-home 各 profile 的
# 待晋升 skill、`.oc-suggestions.json` 建议台账)。在拿不到那些数据的机器上重生会把
# `candidates` / `pending_*` **清零**(旧实现实测:18 条 candidates 直接消失)。
# `portal.json` 由 `install-team.sh` 在宿主上刷,不归本路径管。
_ROSTER_VIEW = "team/materialize/compile/views/gen-roster-view.py"


def _refresh_view():
    run_script(_ROSTER_VIEW)


# ── 端口 ─────────────────────────────────────────────────────────────────────
# G2+G3 过渡期:读面转调 brain-mcp 侧既有实现,**零行为风险**。G6 搬实现后删。
# 出境裁剪(`egress`)那一路是长期端口 —— 它是 brain-mcp 的横切安全边界,
# 不属任何单一公民(同 `goal/manager.py`)。
_PORTS = {
    "roster_query": None,               # (role=None) -> dict
    "project_roster": None,             # (slug) -> list[role]
    "scoped_roster": None,              # (slug, scope) -> list[role]
    "routing_surface": None,            # (roster) -> dict
    "resource_candidates": None,        # (project, hand) -> dict
}


def configure_ports(**kw):
    """brain-mcp 在注册期注入。G6 搬完实现后本函数与 `_PORTS` 一并删除。"""
    _PORTS.update({k: v for k, v in kw.items() if k in _PORTS})


def _port(name):
    port = _PORTS.get(name)
    if port is None:
        raise RuntimeError(
            "%s 端口未注入 —— G2+G3 过渡期读面转调 brain-mcp 既有实现,"
            "声明层不自带第二份(ADR 0103)" % name)
    return port


def _role_titles():
    """`team://roster/{role}` 的列表实例 —— 复刻旧 `list_()` 的次序与标题。

    旧实现按 `roster_query()["roles"]` 的**声明序**列,不排序;
    标题是 `"Team role · <name>"`。两者都逐字复刻(对等性证明 #3)。
    """
    rows = (_port("roster_query")() or {}).get("roles") or []
    return [(r["name"], "Team role · %s" % r["name"]) for r in rows if r.get("name")]


class TeamManager(Manager, owns=[Role, Resource], profile="team-builder", domain="team",
                  manifest={
                      # ↓ 类自己说不出来的那几项。能推出来的一律不写这里。
                      "title": "Team",
                      "summary": "Agent 身份、角色路由、能力绑定与 team-owned 内容件的声明域。",
                      "truth_kind": "declaration-yaml",
                      # 正文侧车不是 store,推不出来 —— 显式登记(它们确实是 truth 的一部分)。
                      "truth_extra_paths": ["team/core/hands.yaml",   # 引擎注册表:没有对应公民
                                            "team/core/roles/*.md",
                                            "team/core/skills/*.md",
                                            "team/core/commands/*.md"],
                      "public_read_boundary": "team/materialize/api.py",
                      "providers": ["brain-mcp/domains/team/team_resources.py"],
                      "api_bindings": ["brain-mcp/app/team_resources_api.py"],
                      "mutation_api_binding": "brain-mcp/app/declare_api.py",
                      "hand": "hermes",
                      "skills": ["team-ops-lifecycle"],
                      "tasks": ["review", "propose", "mutate", "validate", "materialize"],
                      "ops": {"checkup": ["python3 team/team-ops/checkup.py"],
                              "materialize": ["bash team/materialize/compile/dispatch.sh"],
                              "validate": ["python3 team/materialize/model/check_api_boundary.py",
                                           "python3 team/team-ops/selftest_schema_coverage.py"]},
                      # ★ 手写注册的门面工具 —— 反射看不见它(它带判别参数 `scope`,
                      #   类创建期硬闸表达不了),但它是手面上**唯一**的那个动词。
                      #   不登记 = manifest 不再说「谁能改 team 的 truth」,
                      #   那是本仓撞过三次的「manifest 撒谎」,不制造第四次。
                      "extra_mutations": [{
                          "name": "team_upsert",
                          "kind": "scoped-upsert",
                          "writes": ["team/core/roster.yaml", "team/core/catalog.yaml"],
                          "write_authorities": {
                              "team/core/catalog.yaml": "capability-catalog"},
                          "forbidden_fields": [],
                          "approval": "explicit-human-confirmation",
                          "tool": "team_upsert",
                          "api_binding": "brain-mcp/app/declare_api.py",
                          "implemented_by": "brain-mcp/app/declare_api.py",   # def team_upsert 在这儿
                          "command_exposure": "l3",
                          "validate_after": [
                              "python3 team/materialize/model/validate_roster.py"],
                          "status": "implemented",
                          "note": ("门面:按 scope 分派到 role_upsert / resource_upsert "
                                   "两个 internal typed 写。scope=resource 仍是兼容面, "
                                   "待 Capability 有自己的 domain contract 后拆(ADR 0103 B4)。"),
                      }],
                      "commands": [{"name": "team", "purpose": "explicit-domain-entry",
                                    "phases": ["inspect", "consult", "mutate", "discuss"],
                                    "status": "implemented"}],
                      "disclosure_l2": ["team://surface/{project}", "team://roster/{role}",
                                        "team://resources/{project}/{hand}"],
                  }):
    """OC 的团队声明域:角色路由身份、能力注册表与它们的正文侧车。

    【交付物】roster/catalog 声明变更草案,或写入后的 `validate_roster` 校验报告
    【不做】改运行态派单 / 直接编辑 profile 物化产物 / 越过 catalog 绑定未登记资源
    """

    # ── @read ────────────────────────────────────────────────────────────
    # ⚠️ 定义顺序承重:`resources/list` 按「静态地址定义序 → 模板实例定义序」排,
    #    复刻 `team_resources.list_()` 的既有次序(对等性证明 #3)。别重排这五个方法。
    @read(address="team://roster", name="team-roster",
          title="Team roster", list_title="Team roster", priority=0.7)
    def roster(self):
        """全体角色名册(浅层:name/division/hand/description)。"""
        return _port("roster_query")()

    @read(address="team://surface/{project}", name="team-surface",
          title="Team routing surface", priority=0.7)
    def surface(self, project: str):
        """某项目的路由面 —— 谁能接活、按什么描述路由。"""
        return _port("routing_surface")(_port("project_roster")(project))

    @read(address="team://surface/{project}/{scope}", name="team-surface-scoped",
          title="Team routing surface (scoped)", priority=0.7)
    def surface_scoped(self, project: str, scope: str):
        """按 selector 收窄后的路由面(如 `division ~ engineering`)。

        ⚠️ `scope` 是 **selector 表达式**不是普通词;非法 selector 抛 `ValueError`
        —— 那也是面的一部分(G0 基线里留了 12 条负例守它)。
        """
        return _port("routing_surface")(_port("scoped_roster")(project, scope))

    @read(address="team://roster/{role}", name="team-roster-role",
          title="Team role", listing=_role_titles, priority=0.7)
    def role(self, role: str):
        """单个角色的完整声明(含 model/skills/mcp/plugins/toolsets)。"""
        payload = _port("roster_query")(role=role)
        if payload.get("error"):
            raise KeyError("team://roster/%s" % role)
        return payload

    @read(address="team://resources/{project}/{hand}", name="team-resources",
          title="Team resource candidates", priority=0.7)
    def resources(self, project: str, hand: str):
        """该项目 × 该手的候选资源(撮合 tier 先验与 selector)。"""
        return _port("resource_candidates")(project, hand)

    # ── @write ───────────────────────────────────────────────────────────
    #
    # 通用五步(锁 · 读旧值 · 文本手术落盘 · revalidate · 红则整文件回滚)在
    # `Citizen.upsert` 里,**方法体只写域规则**。旧 `_apply_team` 把那五步抄了一遍。
    #
    # 两个都 `exposure="internal"`:不上工具面,只由 `team_upsert` 门面转调。
    @write(target=Role, fields=("labels", "model", "description", "bind", "metadata"),
           approval=HumanConfirmation, revalidate=_WRITE_VALIDATORS,
           writes=("team/core/roster.yaml",), exposure="internal")
    def role_upsert(self, name: str, labels: dict | None = None,
                    model: str | None = None, description: str | None = None,
                    bind: list | None = None, metadata: dict | None = None):
        """建/改一个**角色**声明(team/core/roster.yaml)。

        `description` 是唯一路由面(A2A AgentCard 与 Hermes 路由串同源于它),
        **不允许空** —— 旧 `_apply_team` 的同名规则,逐条保住。
        """
        if not description and not _row(Role, name):
            raise CitizenError("team 条目缺 description(唯一路由面,派发靠它,不允许空)")
        result = Role.upsert(name, {
            "labels": labels, "model": model, "description": description,
            "bind": bind, "metadata": metadata,
        }, after_write=_refresh_view)
        return {"ok": True, "file": result["file"], "name": name,
                "created": result["created"]}

    @write(target=Resource,
           fields=("labels", "description", "license", "mcp", "command", "hook", "metadata"),
           approval=HumanConfirmation, revalidate=_WRITE_VALIDATORS,
           writes=("team/core/catalog.yaml",), exposure="internal")
    def resource_upsert(self, name: str, labels: dict | None = None,
                        description: str | None = None, license: str | None = None,
                        mcp: dict | None = None, command: dict | None = None,
                        hook: dict | None = None, metadata: dict | None = None):
        """建/改一条**能力注册**(team/core/catalog.yaml)。

        ⚠️ 它写的是 **capability-catalog** 那种 authority,与 roster 的 domain-truth
        不是一回事 —— 旧 `team_upsert` 用一个 `scope` 参数把这个区别抹平了。
        """
        if not description and not _row(Resource, name):
            raise CitizenError("team 条目缺 description(唯一路由面,派发靠它,不允许空)")
        result = Resource.upsert(name, {
            "labels": labels, "description": description, "license": license,
            "mcp": mcp, "command": command, "hook": hook, "metadata": metadata,
        }, after_write=_refresh_view)
        return {"ok": True, "file": result["file"], "name": name,
                "created": result["created"]}


def _row(cls, key):
    """取一条原始行(不解引用)。写路径要拿旧值判"是不是新建",不需要对象。"""
    return next((r for r in cls.rows() if r.get(cls.__key__) == key), None)
