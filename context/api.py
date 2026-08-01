"""Public read boundary for Context carrier declarations (ADR 0080 · ADR 0085).

承载(carrier)= 一种上下文的物理住法。本模块是**声明侧**读门:回答「有哪些承载、
认哪些 scheme、各自什么生命周期」。**运行侧**(按 ref 取正文、按可见范围裁)是
`brain-mcp/native/context/context_reader.py`,两者不可互相取代。

★ADR 0085 ⑤/⑦:ref 的**语法**也归声明侧。此前 `repo:// memory:// runlog:// artifact://`
四个 scheme 的形状只活在 `context_reader.py` 的私有正则里 —— 于是「新增承载只是加数据」
这句话不成立(还要在 handler 里私藏一套语法),而且 `_WORKITEM_ID` 与 `workitem/api.py`
是同一正则的两份拷贝、会漂。本模块以 **MCP Resource Template**(RFC 6570)声明这些形状,
并给出 builder/parser 对,`context_reader` 从「自己认语法」改成「调声明侧解析」。

同 `goal/api.py` · `infra/api.py`:只读、零副作用、不碰运行态。
"""

import json
import os
import re

import yaml


HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(HERE, "core")
REPO_ROOT = os.path.dirname(HERE)

_CARRIERS_YAML = "carriers.yaml"
_CARRIERS_SCHEMA = "carriers.schema.json"


class ContextDeclarationError(ValueError):
    pass


def _load_yaml(path):
    with open(path, encoding="utf-8") as stream:
        return yaml.safe_load(stream) or {}


def _document(core_dir=None):
    return _load_yaml(os.path.join(core_dir or CORE, _CARRIERS_YAML))


def carriers(core_dir=None):
    """全部承载声明(原样 dict 拷贝,调用方改不到源)。"""
    return [dict(item) for item in (_document(core_dir).get("carriers") or [])]


def carrier_ids(core_dir=None):
    return {item["carrier"] for item in carriers(core_dir) if item.get("carrier")}


def get_carrier(carrier_id, core_dir=None):
    for item in carriers(core_dir):
        if item.get("carrier") == carrier_id:
            return item
    raise KeyError(carrier_id)


def read_schemes(core_dir=None):
    """`context_read` 合法 scheme 的**裸名**集合(供 urlparse().scheme 直接比对)。

    注册表里写的是 `"repo://"` 这种人读形态;这里返回 `{"repo", ...}`。
    `read_scheme: null` 的承载(尚不可读)不出现在结果里。
    """
    out = set()
    for item in carriers(core_dir):
        scheme = item.get("read_scheme")
        if isinstance(scheme, str) and scheme:
            out.add(scheme.split("://", 1)[0])
    return out


def carrier_for_scheme(scheme, core_dir=None):
    """裸 scheme → 承载声明;未注册返回 None(调用方据此 fail-closed)。"""
    bare = str(scheme or "").split("://", 1)[0]
    if not bare:
        return None
    for item in carriers(core_dir):
        declared = item.get("read_scheme")
        if isinstance(declared, str) and declared.split("://", 1)[0] == bare:
            return item
    return None


def planned_carriers(core_dir=None):
    """已声明未实现的承载 —— 让缺口可被 doctor/报告看见,而不是躺在 TODO 里。"""
    return [item for item in carriers(core_dir) if item.get("status") == "planned"]


# ── ref 语法:MCP Resource Template(ADR 0085 ⑤/⑦)────────────────────────────
#
# 每条 = 一个 RFC 6570 uriTemplate + 它的形检。`{param}` 段与 `_PATTERNS` 同名键对应。
# 这里是**唯一**的 ref 语法真相源;`context_reader.py` 不得再自持正则。
#
# annotations 用 MCP 原生语义(ADR 0085 ⑦:自造的接收者/优先级轴由它取代):
#   audience ∈ {"user","assistant"} —— 这份内容给人看还是给 agent 看(可同时)
#   priority ∈ [0,1]                —— **提示,不是排序**;排序权在接收方(合 ADR 0062)
# `lastModified` 是每个实例的属性(读时填),不在模板上声明。

_PATTERNS = {
    # project slug:与 projects registry 同形
    "project": re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"),
    # WorkItem id:**不自持** —— 与 workitem/api.py 同源(见 workitem_id_pattern())
    "workitem": re.compile(r"^wi_[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$"),
    "artifact": re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$"),
    # runlog 条目 / repo 内相对路径:**刻意宽** —— 必须是运行侧既有行为的超集,
    # 否则收语法这一步会静默拒掉带空格或非 ASCII 文件名的真实文档。
    # 只挡控制字符与 `?#`(它们会让 urlparse 切出 query/fragment);
    # 路径穿越由 `..` 段单独挡 + 运行侧 `_safe_file` 再守一次(两道,不减)。
    "entry": re.compile(r"^[^\x00-\x1f?#]{1,255}$"),
    "path": re.compile(r"^[^\x00-\x1f?#]{1,255}$"),
    # 全局记忆的三个具名文件(闭集)
    "name": re.compile(r"^(MEMORY|USER|global-notes)\.md$"),
}

RESOURCE_TEMPLATES = (
    {"scheme": "repo", "carrier": "records",
     "uriTemplate": "repo://{project}/{path}",
     "name": "project-document",
     "title": "项目文档(知识面 + 工作面)",
     "mimeType": "text/markdown",
     "annotations": {"audience": ["user", "assistant"], "priority": 0.8},
     "description": "项目 repo 内的记录:docs/{product,design,adr,research,work}/ 与顶层 docs/*.md。"
                    "⚠️ 手在本地已 checkout 的项目应直接读文件——本模板是给座舱/Bot/跨项目的手用的(ADR 0085 ⑥)。"},
    {"scheme": "memory", "carrier": "memory",
     "uriTemplate": "memory://global/{name}",
     "name": "global-memory",
     "title": "全局记忆(有界精选)",
     "mimeType": "text/markdown",
     "annotations": {"audience": ["assistant"], "priority": 0.9},
     "description": "MEMORY.md / USER.md / global-notes.md。跨项目长期有效的高层事实与用户画像;仅 founder 座舱可读。"},
    {"scheme": "memory", "carrier": "memory",
     "uriTemplate": "memory://project/{project}",
     "name": "project-memory",
     "title": "项目记忆",
     "mimeType": "text/markdown",
     "annotations": {"audience": ["assistant"], "priority": 0.7},
     "description": "该项目自己的记忆。`memory://{project}` 是等价简写。"},
    {"scheme": "runlog", "carrier": "runlog",
     "uriTemplate": "runlog://{project}/{entry}",
     "name": "runlog-entry",
     "title": "运行日志条目",
     "mimeType": "text/markdown",
     "annotations": {"audience": ["assistant"], "priority": 0.3},
     "description": "对话/运行细节。★写侧(runlog-export)未实现,读侧可用但目前无内容(carriers.yaml: status planned)。"},
    {"scheme": "artifact", "carrier": "artifact",
     "uriTemplate": "artifact://{workitem}/{artifact}",
     "name": "workitem-artifact",
     "title": "WorkItem 正式交付物",
     "mimeType": "application/vnd.one-creator.artifact+json",
     "annotations": {"audience": ["user", "assistant"], "priority": 0.8},
     "description": "= A2A Artifact。经 WorkItem Artifact Index 定位;WorkItem accepted 后不可变。"},
)

# `memory://<project>` 简写:不单列模板(会与 memory://global 的 host 位冲突),在 parser 里兜。
_MEMORY_SHORTHAND = "memory://{project}"


def resource_templates(core_dir=None):
    """MCP `resources/templates/list` 的声明源。

    只出 `status: implemented` 且 `read_scheme` 非 null 的承载的模板 —— planned 承载
    (如 runlog 的写侧未建)仍出模板但带标记,因为读侧确实可用、只是没内容;
    这与 `carriers.yaml` 的 `status` 语义一致,不在这里二次判断。
    """
    declared = {c.get("read_scheme", "").split("://", 1)[0]: c
                for c in carriers(core_dir) if isinstance(c.get("read_scheme"), str)}
    out = []
    for template in RESOURCE_TEMPLATES:
        carrier = declared.get(template["scheme"])
        if carrier is None:      # 注册表没声明这个 scheme → 模板不出(fail-closed)
            continue
        item = {k: v for k, v in template.items() if k != "carrier"}
        item["carrier"] = carrier.get("carrier")
        item["carrier_status"] = carrier.get("status")
        out.append(item)
    return out


def _check(kind, value):
    pattern = _PATTERNS.get(kind)
    return bool(pattern and isinstance(value, str) and pattern.fullmatch(value))


def parse_ref(uri, core_dir=None):
    """ref → {scheme, carrier, template, params} ;不合语法或 scheme 未注册返回 None。

    **fail-closed 的第一道**:未注册 scheme 与语法不合返回同一个 None,调用方据此
    一律走 not_found —— 不泄漏「这个 scheme 存在但你写错了」(ADR 0078)。
    """
    text = str(uri or "").strip()      # 外层空白容忍(与 context_reader 既有行为一致)
    if "://" not in text:
        return None
    scheme, rest = text.split("://", 1)
    if "?" in rest or "#" in rest:      # 查询串/片段一律不认(与运行侧一致)
        return None
    if scheme not in read_schemes(core_dir):
        return None
    segments = rest.split("/")
    if any(seg == ".." for seg in segments):
        return None

    def _ok(template, params):
        if all(_check(kind, value) for kind, value in params.items()):
            return {"scheme": scheme, "template": template, "params": params,
                    "carrier": (carrier_for_scheme(scheme, core_dir) or {}).get("carrier")}
        return None

    if scheme == "repo" and len(segments) >= 2 and segments[0]:
        return _ok("repo://{project}/{path}",
                   {"project": segments[0], "path": "/".join(segments[1:])})
    if scheme == "memory":
        if segments[0] == "global":
            name = segments[1] if len(segments) > 1 and segments[1] else "MEMORY.md"
            return _ok("memory://global/{name}", {"name": name}) if len(segments) <= 2 else None
        if segments[0] == "project" and len(segments) == 2:
            return _ok("memory://project/{project}", {"project": segments[1]})
        if len(segments) == 1:                       # memory://<project> 简写
            return _ok(_MEMORY_SHORTHAND, {"project": segments[0]})
        return None
    if scheme == "runlog" and len(segments) >= 2 and segments[0]:
        return _ok("runlog://{project}/{entry}",
                   {"project": segments[0], "entry": "/".join(segments[1:])})
    if scheme == "artifact" and len(segments) == 2:
        return _ok("artifact://{workitem}/{artifact}",
                   {"workitem": segments[0], "artifact": segments[1]})
    return None


def build_ref(scheme, **params):
    """params → ref。形检不过就抛 —— 构造侧要响亮,解析侧才 fail-closed。"""
    for kind, value in params.items():
        if not _check(kind, value):
            raise ContextDeclarationError("%s 段 %r 不合 %s 的语法" % (kind, value, scheme))
    if scheme == "repo":
        return "repo://%s/%s" % (params["project"], params["path"])
    if scheme == "memory":
        if "name" in params:
            return "memory://global/%s" % params["name"]
        return "memory://project/%s" % params["project"]
    if scheme == "runlog":
        return "runlog://%s/%s" % (params["project"], params["entry"])
    if scheme == "artifact":
        return "artifact://%s/%s" % (params["workitem"], params["artifact"])
    raise ContextDeclarationError("未知 scheme:%r" % scheme)


def workitem_id_pattern():
    """WorkItem id 的正则 —— **单一真相源在 `workitem/api.py`**,这里只转发。

    此前 `context_reader.py:31` 与 `workitem/api.py:21` 各持一份同样的正则,两处会漂
    (ADR 0085 ⑤ 点名的三套 ref 语法权威之一)。取不到上游时退回本模块的等价副本,
    并不静默 —— 副本与上游不一致会被 `validation_errors()` 报出来。
    """
    try:
        import sys
        if REPO_ROOT not in sys.path:
            sys.path.insert(0, REPO_ROOT)
        from workitem import api as workitem_api
        return workitem_api._WORKITEM_ID
    except Exception:      # noqa: BLE001 —— 声明侧不因上游缺席而炸
        return _PATTERNS["workitem"]


def validation_errors(core_dir=None, repo_root=None):
    """形检:schema + 跨条目不变量。返回错误串列表(空 = 绿)。

    跨条目四条(schema 管不到的部分):
      1. carrier id 全表唯一
      2. read_scheme 非 null 时全表唯一(两个承载不得抢同一 scheme)
      3. genres_ref 指针必须存在(死指针即红)
      4. status: planned 必须带 note(防止「名字先在」退化成「名字挂着没人管」)
    """
    root = core_dir or CORE
    repo = repo_root or REPO_ROOT
    errors = []

    yaml_path = os.path.join(root, _CARRIERS_YAML)
    schema_path = os.path.join(root, _CARRIERS_SCHEMA)
    try:
        document = _load_yaml(yaml_path)
    except (OSError, yaml.YAMLError) as exc:
        return ["%s: 读取失败(%s)" % (yaml_path, exc)]

    try:
        import jsonschema
    except ImportError:
        errors.append("jsonschema 未安装:跳过 schema 校验,只跑跨条目检查(非阻塞降级)")
    else:
        try:
            with open(schema_path, encoding="utf-8") as stream:
                schema = json.load(stream)
        except (OSError, ValueError) as exc:
            return ["%s: schema 读取失败(%s)" % (schema_path, exc)]
        validator = jsonschema.Draft202012Validator(schema)
        for error in sorted(validator.iter_errors(document), key=str):
            errors.append("%s: carriers schema: %s" % (_CARRIERS_YAML, error.message))

    items = [item for item in (document.get("carriers") or []) if isinstance(item, dict)]

    seen_ids = set()
    seen_schemes = {}
    for item in items:
        carrier_id = item.get("carrier")
        if carrier_id in seen_ids:
            errors.append("carrier '%s' 重复注册(id 必须全表唯一)" % carrier_id)
        seen_ids.add(carrier_id)

        scheme = item.get("read_scheme")
        if isinstance(scheme, str) and scheme:
            bare = scheme.split("://", 1)[0]
            if bare in seen_schemes:
                errors.append(
                    "read_scheme '%s' 被 '%s' 与 '%s' 同时声明(scheme 必须唯一,"
                    "否则 context_read 无法确定归属)" % (scheme, seen_schemes[bare], carrier_id))
            else:
                seen_schemes[bare] = carrier_id

        genres_ref = item.get("genres_ref")
        if genres_ref and not os.path.isfile(os.path.join(repo, genres_ref)):
            errors.append(
                "carrier '%s' 的 genres_ref 指向不存在的文种注册表:%s(死指针)"
                % (carrier_id, genres_ref))

        if item.get("status") == "planned" and not str(item.get("note") or "").strip():
            errors.append(
                "carrier '%s' 是 planned 但没有 note —— 必须写明缺的是什么,"
                "否则『名字先在』会退化成『名字挂着没人管』" % carrier_id)

    # ── ref 语法的三条(ADR 0085 ⑤/⑦)────────────────────────────────────
    # ⚠️ 只对**真注册表**跑。`RESOURCE_TEMPLATES` 是本模块描述真实系统的常量;
    #    拿它去比对一个临时 fixture 没有意义(会把每个最小合法注册表都判红)。
    #    这三条查的是「本模块自身是否自洽」,不是「这份文档是否合法」。
    if core_dir is None or os.path.abspath(root) == os.path.abspath(CORE):
        declared_schemes = {str(i.get("read_scheme") or "").split("://", 1)[0]
                            for i in items if isinstance(i.get("read_scheme"), str)}
        for template in RESOURCE_TEMPLATES:
            # 5. 模板的 scheme 必须在注册表里(否则出一个没人认的 uriTemplate)
            if template["scheme"] not in declared_schemes:
                errors.append("Resource Template %r 的 scheme '%s' 未在注册表声明"
                              % (template["uriTemplate"], template["scheme"]))
            # 6. 模板里每个 {param} 必须有形检,否则等于没校验就放行
            for param in re.findall(r"\{([a-z]+)\}", template["uriTemplate"]):
                if param not in _PATTERNS:
                    errors.append("Resource Template %r 的 {%s} 段没有形检规则"
                                  % (template["uriTemplate"], param))
            # 7. audience 只能是 MCP 的闭集(自造值 = 又开始造轮子)
            audience = (template.get("annotations") or {}).get("audience") or []
            bad = [a for a in audience if a not in ("user", "assistant")]
            if bad:
                errors.append("Resource Template %r 的 audience %s 不在 MCP 闭集 {user,assistant} 内"
                              % (template["uriTemplate"], bad))

        # 8. WorkItem id 正则不得与 workitem/api.py 漂移(此前正是两份拷贝)
        upstream = workitem_id_pattern()
        if upstream.pattern != _PATTERNS["workitem"].pattern:
            errors.append(
                "WorkItem id 正则与 workitem/api.py 漂移:上游 %r vs 本模块副本 %r —— "
                "单一真相源在 workitem/api.py,请同步本模块的 _PATTERNS['workitem']"
                % (upstream.pattern, _PATTERNS["workitem"].pattern))

    return errors
