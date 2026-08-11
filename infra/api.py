"""Public read boundary for Infra Machine, Hand, Component, and provider declarations."""

import copy
import json
import os

import yaml


HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
CORE = os.path.join(HERE, "core")
TEAM_HANDS = os.path.join(REPO, "team", "core", "hands.yaml")
TEAM_CATALOG = os.path.join(REPO, "team", "core", "catalog.yaml")
_STEMS = ("machines", "hands", "components")

# ── 边投影用的两张小表(见 `edges()` 的 docstring)────────────────────────────
#
# a-browser / a-win / a-cu 的 endpoint 主机名是 `${OC_WIN_TS_IP}` 占位符,落不到
# 具体对象;但**端口是稳定的**,而三条 socat 桥各自转一个端口(docker-compose.yml
# 的 `bridge-socat-*`)。所以这三条只能按端口解析。
_BRIDGE_BY_PORT = {
    "8931": "bridge-socat-browser",
    "8951": "bridge-socat-win",
    "8971": "bridge-socat-cu",
}
# 公网 SaaS 端点:**正确地没有 infra 对象**(不归我们管期望态),不该报成缺口。
_EXTERNAL_HOST_SUFFIXES = (".com", ".io", ".dev", ".ai", ".net", ".org")


class InfraDeclarationError(ValueError):
    pass


class SchemaValidatorMissing(RuntimeError):
    """`jsonschema` 缺席 —— **环境故障**,不是声明非法。理由同 `workitem/api.py` 的同名类:
    把缺包当成一条校验错误返回,会让调用方静默降级(缺包 → "声明非法" → 当成没有)。
    """


def _load_yaml(path):
    with open(path, encoding="utf-8") as stream:
        return yaml.safe_load(stream) or {}


def _load_json(path):
    with open(path, encoding="utf-8") as stream:
        return json.load(stream)


def _raw_model(core_dir=None):
    root = core_dir or CORE
    out = {}
    for stem in _STEMS:
        document = _load_yaml(os.path.join(root, "%s.yaml" % stem))
        out[stem] = [dict(item) for item in (document.get(stem) or [])]
    return out


def validation_errors(core_dir=None, team_hands_path=None):
    root = core_dir or CORE
    errors = []
    documents = {}
    try:
        import jsonschema
    except ImportError as exc:  # 环境故障 → 硬红,不伪装成一条校验错误
        raise SchemaValidatorMissing(
            "jsonschema is required for Infra declaration validation "
            "(hard dependency; `pip install jsonschema`)") from exc

    for stem in _STEMS:
        yaml_path = os.path.join(root, "%s.yaml" % stem)
        schema_path = os.path.join(root, "%s.schema.json" % stem)
        try:
            document = _load_yaml(yaml_path)
            schema = _load_json(schema_path)
            documents[stem] = document
            validator = jsonschema.Draft202012Validator(schema)
            for error in sorted(validator.iter_errors(document), key=lambda item: list(item.path)):
                location = ".".join(str(part) for part in error.path) or "<root>"
                errors.append("%s schema %s: %s" % (stem, location, error.message))
        except (OSError, ValueError, yaml.YAMLError) as exc:
            errors.append("%s declaration unreadable: %s" % (stem, exc))

    if errors:
        return errors

    machines = documents["machines"].get("machines") or []
    hands = documents["hands"].get("hands") or []
    components = documents["components"].get("components") or []

    all_names = []
    for rows in (machines, hands, components):
        all_names.extend(item.get("name") for item in rows if isinstance(item, dict))
    duplicates = sorted({name for name in all_names if all_names.count(name) > 1})
    if duplicates:
        errors.append("duplicate Infra object names: %s" % duplicates)

    machine_refs = {"machine://%s" % item["name"] for item in machines}
    engine_doc = _load_yaml(team_hands_path or TEAM_HANDS)
    engines = set((engine_doc.get("hands") or {}).keys())
    for hand in hands:
        if hand.get("machine_ref") not in machine_refs:
            errors.append("%s references unknown Machine %s" % (hand.get("name"), hand.get("machine_ref")))
        if hand.get("engine") not in engines:
            errors.append("%s references unknown Team engine %s" % (hand.get("name"), hand.get("engine")))

    component_names = {item.get("name") for item in components}
    surface_owners = {}
    for component in components:
        name = component.get("name", "<unknown>")
        for surface_ref in component.get("surfaces") or []:
            if surface_ref in surface_owners:
                errors.append("surface %s is declared by both %s and %s" % (
                    surface_ref, surface_owners[surface_ref], name))
            surface_owners[surface_ref] = name
        for dependency_ref in component.get("depends_on_refs") or []:
            dependency_name = dependency_ref[len("infra://"):] if dependency_ref.startswith("infra://") else ""
            if dependency_name not in component_names:
                errors.append("%s depends on unknown Component %s" % (name, dependency_ref))
    return errors


def model(core_dir=None, team_hands_path=None):
    errors = validation_errors(core_dir, team_hands_path)
    if errors:
        raise InfraDeclarationError("invalid Infra declaration: %s" % "; ".join(errors))
    return _raw_model(core_dir)


def machines(core_dir=None):
    return copy.deepcopy(model(core_dir)["machines"])


def hands(core_dir=None, team_hands_path=None):
    return copy.deepcopy(model(core_dir, team_hands_path)["hands"])


def components(core_dir=None):
    return copy.deepcopy(model(core_dir)["components"])


def machine_refs(core_dir=None):
    return {"machine://%s" % item["name"] for item in machines(core_dir)}


def hand_refs(core_dir=None, team_hands_path=None):
    return {"hand://%s" % item["name"] for item in hands(core_dir, team_hands_path)}


def resolve(ref, core_dir=None, team_hands_path=None):
    tables = {
        "machine": machines(core_dir),
        "hand": hands(core_dir, team_hands_path),
        "infra": components(core_dir),
    }
    if not isinstance(ref, str) or "://" not in ref:
        raise KeyError(ref)
    scheme, name = ref.split("://", 1)
    for item in tables.get(scheme, []):
        if item.get("name") == name:
            out = copy.deepcopy(item)
            out["ref"] = ref
            return out
    raise KeyError(ref)


def resources(core_dir=None, team_hands_path=None):
    data = model(core_dir, team_hands_path)
    machine_by_ref = {"machine://%s" % item["name"]: item for item in data["machines"]}
    out = []
    for machine in data["machines"]:
        item = copy.deepcopy(machine)
        item.update({"ref": "machine://%s" % machine["name"], "category": "machine"})
        out.append(item)
    for hand in data["hands"]:
        item = copy.deepcopy(hand)
        machine = machine_by_ref[hand["machine_ref"]]
        item.update({
            "ref": "hand://%s" % hand["name"],
            "category": "hand",
            "layer": machine["layer"],
            "platform": machine["platform"],
        })
        out.append(item)
    for component in data["components"]:
        item = copy.deepcopy(component)
        item["ref"] = "infra://%s" % component["name"]
        out.append(item)
    return out


# ══════════════════════════════════════════════════════════════════════════════
# 关系投影(`docs/design/infra-ontology.md` §三)
# ══════════════════════════════════════════════════════════════════════════════

def _edge(src, rel, dst, via):
    return {"src": src, "rel": rel, "dst": dst, "via": via}


def _declared_paths(value):
    """`declared_in` → 路径列表。

    ⚠️ 这个字段**偶尔装着不止一个路径**(`hermes-cron-run-records` 写的是
    `…/housekeeping_tick.py + hermes-home/cron/jobs.json`)。那是字段语义被撑破的
    征兆 —— 一个 `declared_by` 关系被塞进一个字符串。这里按 ` + ` 拆开,
    并由 `graph_findings()` 把"一个字段装了 N 条边"报出来。
    """
    if not value:
        return []
    return [part.strip() for part in str(value).split(" + ") if part.strip()]


def _is_gitignored(path):
    """仓外/运行期路径 —— `declared_in` 合法地指向它们,不该报成断链。

    `hermes-home/kanban.db` · `external/router/cli-proxy-api/config.yaml` 这类
    本来就 gitignore(含密钥或纯运行态)。没有 git 时保守返回 True(不误报)。
    """
    import subprocess                                              # noqa: PLC0415
    try:
        return subprocess.run(["git", "check-ignore", "-q", path], cwd=REPO,
                              capture_output=True, timeout=5).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return True


def _split_endpoint(endpoint):
    """`http://host:port/path` → `(host, port)`。port 可能是 None。"""
    rest = endpoint.split("://", 1)[-1].split("/", 1)[0]
    if ":" in rest:
        host, _, port = rest.rpartition(":")
        return (host or rest), (port or None)
    return rest, None


def _is_external_host(host):
    """公网 SaaS 端点 —— 它**不该**有 infra 对象,所以不是缺口。"""
    return any(host.endswith(suffix) for suffix in _EXTERNAL_HOST_SUFFIXES)


def _catalog_http_leaves(catalog_path=None):
    """catalog 里 `transport: http` 的条目 —— **有期望态的能力的闭集**。

    判据是 `transport` 本身,不是猜:
      · `stdio`  用时起、用完走 ⇒ **无期望态,本就不该有 infra 对象**
      · `http`   常驻端点       ⇒ **必然对应一个 infra 对象**(公网 SaaS 除外)
    """
    path = catalog_path or TEAM_CATALOG
    if not os.path.isfile(path):
        return []
    document = _load_yaml(path)
    out = []
    for row in (document.get("resources") or []):
        spec = row.get("mcp") or {}
        if spec.get("transport") == "http" and spec.get("endpoint"):
            out.append((row.get("name"), spec["endpoint"]))
    return out


def _resolve_backing(endpoint, component_names):
    """一个 http 端点落到哪个 infra 对象。→ `(ref | None, 说明)`。"""
    host, port = _split_endpoint(endpoint)
    if host in component_names:                       # 内网 DNS 名 == 组件名
        return "infra://%s" % host, "endpoint.host"
    if ("${" in host or host.startswith("100.")) and port in _BRIDGE_BY_PORT:
        return "infra://%s" % _BRIDGE_BY_PORT[port], "endpoint.port(tailnet 占位符)"
    if _is_external_host(host):
        return None, "external"                       # 公网 SaaS:正确地没有对象
    return None, "unresolved"


def edges(core_dir=None, catalog_path=None):
    """全部基建关系的统一投影 —— **派生物**,真相仍在各自字段里。

    六种边,**零声明**:

        runs_on      hands.machine_ref · components.layer(非 remote-node → 唯一 host 机)
        depends_on   components.depends_on_refs
        exposes      components.surfaces
        declared_by  declared_in → file://<path>
        checked_via  doctor `backup-age:<X>:<h>` 里的 <X> ← 今天完全不可见的包含关系
        backed_by    catalog 的 transport:http 端点 → infra 对象 ← 今天完全不可见

    每条边带 `via`(派生出处),因为**并非每条边都同样硬**:`machine_ref` 是显式声明,
    而"components.layer 非 remote-node ⇒ 跑在唯一那台 host 机上"是**推断**。
    把两者混成一样会让下游以为推断出来的边和声明的边一样可信。

    ⚠️ 本函数走 `_raw_model()` 而**不是** `model()`:投影不该被 schema 校验器的
    缺席挡住(`jsonschema` 是 `validation_errors()` 的硬依赖,而它在部分机器上没装)。
    引用完整性由 `graph_findings()` 负责,不由本函数;schema 校验仍是 `validate.py` 的活。
    """
    data = _raw_model(core_dir)
    component_names = {c.get("name") for c in data["components"]}
    hosts = [m for m in data["machines"] if m.get("layer") == "host"]
    host_ref = "machine://%s" % hosts[0]["name"] if len(hosts) == 1 else None

    out = []
    for machine in data["machines"]:
        ref = "machine://%s" % machine["name"]
        if machine.get("declared_in"):
            out.append(_edge(ref, "declared_by", "file://%s" % machine["declared_in"],
                             "machines.declared_in"))
    for hand in data["hands"]:
        ref = "hand://%s" % hand["name"]
        if hand.get("machine_ref"):
            out.append(_edge(ref, "runs_on", hand["machine_ref"], "hands.machine_ref"))
        if hand.get("declared_in"):
            out.append(_edge(ref, "declared_by", "file://%s" % hand["declared_in"],
                             "hands.declared_in"))
    for component in data["components"]:
        ref = "infra://%s" % component["name"]
        if host_ref and component.get("layer") != "remote-node":
            out.append(_edge(ref, "runs_on", host_ref, "components.layer(推断)"))
        for dependency in component.get("depends_on_refs") or []:
            out.append(_edge(ref, "depends_on", dependency, "components.depends_on_refs"))
        for surface in component.get("surfaces") or []:
            out.append(_edge(ref, "exposes", surface, "components.surfaces"))
        for path in _declared_paths(component.get("declared_in")):
            out.append(_edge(ref, "declared_by", "file://%s" % path,
                             "components.declared_in"))
        check = (component.get("doctor") or {}).get("check") or ""
        if check.startswith("backup-age:"):
            target = check.split(":")[1]
            # 自环不是关系:`hermes-home` 的探针查的就是它自己,那不是"借用"。
            if target in component_names and target != component["name"]:
                # ★ `memory-space` 的探针是 `backup-age:hermes-home:1` —— 它**借了别的
                #   对象的检查**,因为它住在那里面。这条包含关系今天只存在于探针字符串里。
                out.append(_edge(ref, "checked_via", "infra://%s" % target,
                                 "components.doctor.check(backup-age)"))
    for name, endpoint in _catalog_http_leaves(catalog_path):
        target, why = _resolve_backing(endpoint, component_names)
        if target:
            out.append(_edge("capability://%s" % name, "backed_by", target,
                             "catalog.mcp.endpoint(%s)" % why))
    return out


def graph_findings(core_dir=None, catalog_path=None):
    """图上的问题 —— 引用完整性 + 覆盖缺口。返回人可读的字符串列表。

    与 `validation_errors()` 分开的理由:那个是**声明合不合法**(schema + 跨表外键),
    这个是**图合不合理**(边指得到吗 · 有期望态的东西有没有人看着)。
    前者需要 `jsonschema`,后者不需要 —— 分开才能在没装校验器的机器上跑。
    """
    data = _raw_model(core_dir)
    known = {"machine://%s" % m["name"] for m in data["machines"]}
    known |= {"hand://%s" % h["name"] for h in data["hands"]}
    known |= {"infra://%s" % c["name"] for c in data["components"]}
    component_names = {c["name"] for c in data["components"]}

    out = []
    for edge in edges(core_dir, catalog_path):
        dst = edge["dst"]
        if dst.startswith("file://"):
            path = dst[len("file://"):]
            if not os.path.exists(os.path.join(REPO, path)) and not _is_gitignored(path):
                out.append("declared_by 指向仓内不存在、且未被 gitignore 的路径:%s → %s"
                           % (edge["src"], path))
        elif dst.startswith(("machine://", "hand://", "infra://")) and dst not in known:
            out.append("%s --%s--> %s:目标不存在" % (edge["src"], edge["rel"], dst))

    # `transport: http` 的能力必须落到一个 infra 对象(公网 SaaS 除外)。
    for name, endpoint in _catalog_http_leaves(catalog_path):
        target, why = _resolve_backing(endpoint, component_names)
        if target is None and why != "external":
            out.append("能力 %s 是 transport:http 但落不到任何 infra 对象(endpoint=%s)"
                       % (name, endpoint))

    # 一个 `declared_in` 装了不止一条边 —— 字段语义被撑破的征兆。
    for stem, scheme in (("machines", "machine"), ("hands", "hand"), ("components", "infra")):
        for row in data[stem]:
            paths = _declared_paths(row.get("declared_in"))
            if len(paths) > 1:
                out.append("%s://%s 的 declared_in 装了 %d 条路径,应是 %d 条 declared_by 边:%s"
                           % (scheme, row["name"], len(paths), len(paths), paths))

    # 没有任何检查看着的关键对象 —— `gateway-default` 停 9 天就是这一条的代价。
    for stem, scheme in (("machines", "machine"), ("hands", "hand"), ("components", "infra")):
        for row in data[stem]:
            check = (row.get("doctor") or {}).get("check")
            if row.get("critical") and (not check or check == "declared"):
                out.append("%s://%s 是 critical 但没有真检查(doctor=%r)"
                           % (scheme, row["name"], check))
    return out
