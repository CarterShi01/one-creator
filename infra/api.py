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
_SCHEME_OF = {"machines": "machine", "hands": "hand", "components": "infra"}

# 两个 probe kind 的 args 是**两段**(其余都是一段);`cmd` 的那一段里允许带冒号。
_TWO_ARG_KINDS = ("backup-age", "port")

# ── 边投影用的两张小表(见 `edges()` 的 docstring)────────────────────────────
#
# a-browser / a-win / a-cu 的 endpoint 主机名是 `${OC_WIN_TS_IP}` 占位符,落不到
# 具体对象;但**端口是稳定的**,而三条 socat 桥各自转一个端口(docker-compose.yml
# 的 `bridge-socat-*`)。所以这三条只能按端口解析。
_BRIDGE_BY_PORT = {
    "2280": "l3-bridge",
    "8100": "l3-bridge-top3",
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

    # 断言表也要过 schema —— 但它**不进 `_STEMS`**:那三个是节点表,
    # `_raw_model()` / `resources()` 的形状跟着它走,往里加会改那两个函数的返回形状。
    for stem in (*_STEMS, "expectations", "procedures"):
        yaml_path = os.path.join(root, "%s.yaml" % stem)
        schema_path = os.path.join(root, "%s.schema.json" % stem)
        if stem in ("expectations", "procedures") and not os.path.isfile(yaml_path):
            continue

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

    # 断言的 `asserts` 必须指到一个已知对象 —— 探针打空是本轮删掉的那条假红的同型。
    known_refs = {"machine://%s" % item["name"] for item in machines}
    known_refs |= {"hand://%s" % item["name"] for item in hands}
    known_refs |= {"infra://%s" % item["name"] for item in components}
    for row in ((documents.get("expectations") or {}).get("expectations") or []):
        if row.get("asserts") not in known_refs:
            errors.append("expectation %s asserts unknown object %s"
                          % (row.get("name"), row.get("asserts")))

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
    provider_contracts = [
        (component.get("name"), component.get("agent_provider_contract"))
        for component in components if component.get("agent_provider_contract")
    ]
    providers = [contract.get("provider") for _, contract in provider_contracts]
    duplicates = sorted({provider for provider in providers if providers.count(provider) > 1})
    if duplicates:
        errors.append("duplicate Agent Provider contracts: %s" % duplicates)
    hermes = next((contract for _, contract in provider_contracts
                   if contract.get("provider") == "hermes"), None)
    if hermes is None:
        errors.append("Hermes Agent Provider contract is missing")
    else:
        expected_identities = {"hand", "resident-agent-provider"}
        if set(hermes.get("identities") or []) != expected_identities:
            errors.append("Hermes identities must be exactly %s" % sorted(expected_identities))
        expected_responsibilities = {
            "external-interaction", "scheduled-trigger", "resident-agent-runs",
        }
        if set(hermes.get("responsibilities") or []) != expected_responsibilities:
            errors.append("Hermes responsibilities must be exactly %s"
                          % sorted(expected_responsibilities))
        if hermes.get("state_store") != "provider.hermes.home":
            errors.append("Hermes state_store must be provider.hermes.home")
        if hermes.get("business_write_via") != "brain-mcp":
            errors.append("Hermes business_write_via must be brain-mcp")
        required_forbidden = {
            "brain", "business-orchestrator", "workitem", "backlog-card-dag",
            "oc-memory", "storage",
        }
        if set(hermes.get("forbidden_authorities") or []) != required_forbidden:
            errors.append("Hermes forbidden authorities must be exactly %s"
                          % sorted(required_forbidden))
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
# 断言(`docs/design/infra-ontology.md` §四)
# ══════════════════════════════════════════════════════════════════════════════

def parse_probe(check, timeout_s=None):
    """遗留的 `kind:arg[:arg]` 字符串 → typed probe。`declared`/空 → None。

    **`declared` 返回 None 是这套设计的要点**:它是一个 null-object,意思是
    "没有检查";而"没有检查"在新模型里的表达是**没有断言**,不是有一条假的。
    """
    if not check or check == "declared":
        return None
    kind, _, rest = str(check).partition(":")
    if kind in _TWO_ARG_KINDS and ":" in rest:
        head, _, tail = rest.rpartition(":")
        args = [head, tail]
    else:
        args = [rest]                    # `cmd` 的命令里允许带冒号,故不拆
    probe = {"kind": kind, "args": args}
    if timeout_s:
        probe["timeout_s"] = timeout_s
    return probe


def render_probe(probe):
    """typed probe → 遗留 check 字符串。让 `doctor.py` 的七个探针函数零改动复用。"""
    return ":".join([probe["kind"], *probe.get("args", [])])


def expectations(core_dir=None):
    """全部断言 = **声明的** + 从节点 `doctor:` 字段**派生的**。

    过渡期的设计(`infra/core/expectations.yaml` 头部有完整说明):派生是逐字节
    忠实的,所以 `doctor` 的行为不变;`check: declared` 派生出**零条**。
    ⇒ 三张现有表一个字节都不用改,而"一个节点多条断言"这个新能力立刻可用。

    每条带 `source`(declared|derived)—— 同 `edges()` 的 `via`:
    **派生出来的东西不许冒充声明的东西。**
    """
    root = core_dir or CORE
    out = []
    path = os.path.join(root, "expectations.yaml")
    if os.path.isfile(path):
        for row in (_load_yaml(path).get("expectations") or []):
            item = dict(row)
            item["source"] = "declared"
            out.append(item)
    data = _raw_model(core_dir)
    for stem in _STEMS:
        scheme = _SCHEME_OF[stem]
        for row in data[stem]:
            spec = row.get("doctor") or {}
            probe = parse_probe(spec.get("check"), spec.get("timeout_s"))
            if probe is None:
                continue                 # `declared` / 无 check ⇒ 这个节点没人看着
            out.append({
                "name": "%s-check" % row["name"],
                "asserts": "%s://%s" % (scheme, row["name"]),
                "probe": probe,
                # 派生条的 severity 必须逐字节对应旧的 `critical`,否则告警面会漂。
                "severity": "critical" if row.get("critical") else "warn",
                "source": "derived",
            })
    return out


def expectations_by_target(core_dir=None):
    """`{对象 ref: [断言, …]}` —— `doctor.py` 按节点分组跑的入口。"""
    out = {}
    for item in expectations(core_dir):
        out.setdefault(item["asserts"], []).append(item)
    return out


# ══════════════════════════════════════════════════════════════════════════════
# 规程(`docs/design/infra-ontology.md` §五)
# ══════════════════════════════════════════════════════════════════════════════

def procedures(core_dir=None):
    """全部规程声明。"""
    path = os.path.join(core_dir or CORE, "procedures.yaml")
    if not os.path.isfile(path):
        return []
    return list(_load_yaml(path).get("procedures") or [])


def _fill(template, subject):
    return template.replace("{subject}", subject) if isinstance(template, str) else template


def _matches(row, where):
    return all(row.get(key) == value for key, value in (where or {}).items())


def procedure_diff(name, subject, core_dir=None, catalog_path=None):
    """`produces − 现状` —— **"我要做这件事,现在还差什么"**。

    → `{"procedure","subject","satisfied":[…],"missing":[…],"exemplars":[…],"gates":[…]}`

    这是漂移体检机的**第三根轴**:

        records-substrate-drift    【声明 ↔ 现实】
        project-declaration-drift  【物化 ↔ 声明】
        本函数                      【规程 ↔ 声明】

    ⚠️ **每个 exemplar 的差集必须恒为空**(由 `selftest_procedures.py` 强制)。
    一旦某条 `produces` 不可验证,已完成的实例也会报差,那份差集就再没人信 ——
    所以不可验证的步骤只能进 `gates`/`refs`,不许进 `produces`。
    """
    spec = next((p for p in procedures(core_dir) if p.get("name") == name), None)
    if spec is None:
        raise KeyError(name)

    data = _raw_model(core_dir)
    components_by_name = {c["name"]: c for c in data["components"]}
    caps = {}
    for row in (_load_yaml(catalog_path or TEAM_CATALOG).get("resources") or []):
        mcp = row.get("mcp") or {}
        caps[row.get("name")] = {"transport": mcp.get("transport")}
    watched = expectations_by_target(core_dir)
    graph = {(e["src"], e["rel"], e["dst"]) for e in edges(core_dir, catalog_path)}

    satisfied, missing = [], []
    for want in spec.get("produces") or []:
        kind = want.get("kind")
        label, ok = None, False
        if kind == "component":
            label = "component %s" % _fill(want.get("name"), subject)
            row = components_by_name.get(_fill(want.get("name"), subject))
            ok = bool(row) and _matches(row, want.get("where"))
        elif kind == "capability":
            label = "capability %s" % _fill(want.get("name"), subject)
            row = caps.get(_fill(want.get("name"), subject))
            ok = bool(row) and _matches(row, want.get("where"))
        elif kind == "expectation":
            target = _fill(want.get("asserts"), subject)
            label = "expectation on %s" % target
            ok = bool(watched.get(target))
        elif kind == "edge":
            triple = (_fill(want.get("src"), subject), want.get("rel"),
                      _fill(want.get("dst"), subject))
            label = "edge %s --%s--> %s" % triple
            ok = triple in graph
        else:
            label, ok = "未知 kind %r" % kind, False
        (satisfied if ok else missing).append(
            {"want": label, "why": want.get("why")} if not ok else label)

    return {
        "procedure": name,
        "title": spec.get("title"),
        "subject": subject,
        "satisfied": satisfied,
        "missing": missing,
        # ★ 已完成实例 —— agent 不读散文,直接展开它们的当前子图当模板。
        "exemplars": [e for e in (spec.get("exemplars") or []) if e != subject],
        "gates": spec.get("gates") or [],
        "refs": spec.get("refs") or [],
    }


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
        # Directory-only rules such as `/notebook/` do not match the spelling
        # `notebook` when that independently restored directory is absent.
        candidates = [path]
        if path and not path.endswith("/"):
            candidates.append(path + "/")
        return any(
            subprocess.run(["git", "check-ignore", "-q", candidate], cwd=REPO,
                           capture_output=True, timeout=5).returncode == 0
            for candidate in candidates
        )
    except (OSError, subprocess.SubprocessError):
        return True


def _declared_target(path):
    """A repo path becomes `file://`; a typed authority URI stays typed."""
    return path if "://" in path else "file://%s" % path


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
    if ("${" in host or host.startswith(("100.", "172.18."))) and port in _BRIDGE_BY_PORT:
        return "infra://%s" % _BRIDGE_BY_PORT[port], "endpoint.port(bridge)"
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
            out.append(_edge(ref, "declared_by", _declared_target(path),
                             "components.declared_in"))
    # `checked_via` 走 typed probe(而不是再解析一次字符串)—— 于是**声明的断言
    # 也贡献这条边**,不只是从节点字段派生的那些。
    for expectation in expectations(core_dir):
        probe = expectation.get("probe") or {}
        if probe.get("kind") != "backup-age":
            continue
        target = (probe.get("args") or [""])[0]
        src = expectation["asserts"]
        dst = "infra://%s" % target
        # 自环不是关系:`hermes-home` 的探针查的就是它自己,那不是"借用"。
        if target in component_names and dst != src:
            # ★ `memory-space` 的探针是 `backup-age:hermes-home:1` —— 它**借了别的
            #   对象的检查**,因为它住在那里面。这条包含关系此前只存在于探针字符串里。
            out.append(_edge(src, "checked_via", dst,
                             "expectation.probe(backup-age·%s)" % expectation["source"]))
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

    # 断言指向不存在的对象 —— 探针打空,是本轮删掉的那条假红的同型。
    watched = expectations_by_target(core_dir)
    for target, items in watched.items():
        if target not in known:
            out.append("断言 %s 的 asserts 指向不存在的对象:%s"
                       % ([i["name"] for i in items], target))

    # 没有任何断言看着的关键对象 —— `gateway-default` 停 9 天就是这一条的代价。
    for stem in _STEMS:
        scheme = _SCHEME_OF[stem]
        for row in data[stem]:
            ref = "%s://%s" % (scheme, row["name"])
            if row.get("critical") and not watched.get(ref):
                out.append("%s 是 critical 但没有任何断言看着它" % ref)
    return out
