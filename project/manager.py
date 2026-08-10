"""Project 域的**操作接口**(ADR 0103)—— 同时是 `project-manager` profile 的定义。

取代 `project/domain.yaml` 的 `resources[]`/`mutations[]`/`manager`/`commands`/`disclosure`,
以及 brain-mcp 里 `domains/project/project_resources.py` + `app/project_resources_api.py` +
`app/declare_api.py` 的 project 部分。

## 唯一的端口:egress

`project_record` 出境裁剪。它是 brain-mcp 的**横切安全边界**(ADR 0091 一族),
不属任何单一公民 —— 同 goal 那次。

## 读面为什么不再读 `projects.v1.json`

旧 `project_resources._load_view()` 从**派生视图**取数,公民读自己的真相才对。
排序规则复刻既有实现(`_load_projects` 的文件名序 = `YamlDir.read()` 的排序),
故读面输出逐字节不变。
"""
import os as _os

from domain import (
    HumanConfirmation, Manager, ValidatorSpec, compile, read, run_script, write,
)
from project.model import Project

# 写后校验(规则 8):project 自己的跨表对账。
_WRITE_VALIDATORS = (
    ValidatorSpec("project", ("project/materialize/model/validate_projects.py",)),
)

# 规则 10:写成功后刷派生视图(下游唯一读点;CI 有 in-sync 门,不刷会红)。
_VIEW = "project/materialize/compile/views/gen-projects-view.py"


def _refresh_view():
    run_script(_VIEW)


_PORTS = {"project_record": None}


def configure_ports(**kw):
    """brain-mcp 在注册期注入出境裁剪器。"""
    _PORTS.update({k: v for k, v in kw.items() if k in _PORTS})


def _shape(row, visibility):
    port = _PORTS.get("project_record")
    if port is None:
        raise RuntimeError(
            "project_record 端口未注入 —— 出境裁剪属 brain-mcp 的横切边界,"
            "声明层不自带第二份实现(ADR 0103)")
    return port(row, visibility=visibility)


def _rows():
    """归一后的行,按 slug 序 —— 旧读路的真相形状。

    ★ **复用 `project_resolver.project_view()`,不手抄第二遍。** 它有 8 条归一
    (`board` 缺省 = slug · `description` 去首尾空白 · `exposure` 缺省 private ·
    `goals`/`members` 缺省 `[]` · `division` 给了才出 …),抄一遍就是第二份实现。
    它住在 project 自己的 `materialize/model/` 里,不跨层。

    ⚠️ **这是读路径的投影,不是字段默认值。** 两者刻意不同:视图给 `members: []`,
    而 YAML 里那个字段是缺席的 —— 若把 `[]` 做成字段默认值,`to_dict()` 会把它
    写回声明文件,落盘字节就变了(对等性证明 #2 会红)。
    **读面补默认、写面保原样**,这条区分要守住。
    """
    import sys as _sys
    from domain.store import REPO as _REPO
    model_dir = _os.path.join(_REPO, "project", "materialize", "model")
    if model_dir not in _sys.path:
        _sys.path.insert(0, model_dir)
    import project_resolver
    return project_resolver.load_projects()


def _visible(visibility):
    """非 founder 只看得见 `exposure: public` 的项目。

    这是**行级可见性**,与 goal 那次的 `visibility="founder"`(整个 resource 给不给看)
    不是一回事 —— 那是"列不列",这是"哪些行"。两者都由 brain-mcp 传进来的
    `visibility` 决定,但作用在不同粒度上。
    """
    rows = _rows()
    if visibility == "founder":
        return rows
    return [row for row in rows if row.get("exposure") == "public"]


def _header(slug, intent_id=None, submitted_at=None):
    """provenance 头 —— **逐字复刻** `appliers._apply_project` 那三行。

    ⚠️ 迁移期一个字都不能改:它进落盘字节,对等性证明 #2 直接盯它。
    这三行本身是欠账(provenance 该落 `mutation_contract` 审计而不是文件头,
    而且 MCP 路径下它恒为 `id=mcp-project 提交于 ?`,基本是噪音)——
    修它属于「补齐」,不属于迁移。
    """
    return ("# project/core/%s.yaml — 声明层。本条由**公网意图**落地\n"
            "# (ADR 0071 功能面对等;意图 id=%s 提交于 %s)。\n"
            "# 它在 git 里 —— 有 diff、过 CI、可 revert;exposure 仍只能在私域改。\n"
            % (slug, intent_id, submitted_at or "?"))


class ProjectManager(Manager, owns=[Project], profile="project-manager", domain="project",
                     manifest={
                         "title": "Project",
                         "summary": "项目身份、归属 Area/Goal、成员可见性与物化落点的声明域。",
                         "truth_kind": "declaration-yaml",
                         "truth_paths": ["project/core/*.yaml"],
                         "public_read_boundary": "project/model.py",
                         "providers": ["brain-mcp/domains/project/project_resources.py"],
                         "api_bindings": ["brain-mcp/app/project_resources_api.py"],
                         "mutation_api_binding": "brain-mcp/app/declare_api.py",
                         "hand": "hermes",
                         "skills": ["project-governance"],
                         "tasks": ["review", "propose", "mutate", "validate", "materialize"],
                         "manager_note": "project-learner 是只读组合诊断,不是 Project 写 manager。",
                         "ops": {"validate": ["python3 project/materialize/model/validate_projects.py"],
                                 "checkup": ["python3 project/project-ops/checkup.py"],
                                 "materialize": ["python3 project/materialize/compile/apply.py"]},
                         "commands": [{"name": "project", "purpose": "explicit-domain-entry",
                                       "phases": ["inspect", "propose", "mutate",
                                                  "validate", "materialize"],
                                       "status": "implemented"}],
                         "disclosure_l2": ["project://index", "project://{project}"],
                     }):
    """OC 的项目声明域:身份、归属的 Area/Goal、成员可见性与物化落点。

    【交付物】Project 声明变更草案,或 `project_upsert` 后的校验报告
    【不做】改 exposure(单向门,私域手改)/ 组合层诊断(那是 project-learner 的只读活)/
            改项目的执行态
    """

    # ── @read ────────────────────────────────────────────────────────────
    # ⚠️ 定义顺序承重:静态地址在前、模板实例在后(复刻 project_resources.list_())。
    @read(address="project://index", name="project-index",
          title="Project declaration index", list_title="项目声明索引")
    def index(self, visibility="founder"):
        """项目名册:归属、类型与可见性。"""
        records = [_shape(row, visibility) for row in _visible(visibility)]
        return {"count": len(records), "projects": records}

    @read(address="project://{project}", name="project-declaration",
          title="Project declaration",
          listing=lambda visibility="founder": [
              (row["slug"], "项目声明 · %s" % (row.get("title") or row["slug"]))
              for row in _visible(visibility) if row.get("slug")])
    def project(self, project: str, visibility="founder"):
        """单个项目声明。"""
        for row in _visible(visibility):
            if row.get("slug") == project:
                return _shape(row, visibility)
        raise KeyError("project://%s" % project)

    # ── @write ───────────────────────────────────────────────────────────
    @write(target=Project,
           fields=("title", "category", "area", "division", "goals", "members", "description"),
           approval=HumanConfirmation, revalidate=_WRITE_VALIDATORS,
           writes=("project/core",))
    def project_upsert(self, slug: str, description: str = None, title: str = None,
                       category: str = None, division: str = None, area: str = None,
                       goals: list = None, members: list = None):
        """建/改一个项目声明 → `project/core/<slug>.yaml`(ADR 0069 声明层,在 git 里)。

        幂等 upsert。**exposure 不可由本工具设** —— 它是数据 scope 的单向门,
        只能创始人在私域改(ADR 0071 §4);已存在项目的 exposure 原样保留。

        `area` = 归属领域(**单值,新建必填**,ADR 0076)—— 无主项目 = 注意力黑洞。
        `goals` = 服务哪些目标(**多对多、可选、可跨领域**)。
        `members` = **谁能看这个项目**(可见性,不是所有权)。
        **不给 = 保留原值;显式给空数组 = 分区给零个人**(与「没声明」不是一回事)。
        """
        existing = next((r for r in _rows() if r.get("slug") == slug), None)
        result = Project.upsert(slug, {
            "title": (title or (existing or {}).get("title") or slug)[:80],
            "category": category or (existing or {}).get("category") or "lab",
            "area": area,
            "division": division,
            "goals": list(goals) if goals else None,
            "members": list(members) if members is not None else None,
            "description": description,
        }, after_write=_refresh_view)
        entry = result["entry"]
        return {"ok": True, "file": result["file"], "slug": slug,
                "created": result["created"], "exposure": entry["exposure"]}

    # ── @compile ─────────────────────────────────────────────────────────
    @compile(gate=lambda mgr: bool(_rows()))
    def review(self):
        """审查 Project→Area→Goal 链所需素材:无主项目 / 断链 / 归档域下的活项目。"""
        raise NotImplementedError(
            "review 的方法体不在 A2 范围(同 goal 的 review)。本步只落 kind 与反射。")
