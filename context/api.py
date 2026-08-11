"""Public read boundary for Context declarations (ADR 0080 · 0085 · 0086).

本模块是**声明侧**读门:回答「有哪些上下文、认哪些 scheme、各自活多久」。
**运行侧**(按 ref 取正文、按可见范围裁)是 `brain-mcp/native/context/context_reader.py`,
两者不可互相取代。

★ADR 0100 + M6:Context 的条目声明已退到各 domain 的 `carriers[]`;`context/`
只保留 schema、ref 语法、读模板和生命周期规则。

★2026-08-08 简化:模型收成**两个概念** —— 一条 carrier 是「真实存在、有地址的东西」,
`exposure` 说它**怎么到 LLM 手里**(injected / documented / flowed / none)。
同批退役:旧 `entries()` 兼容视图与 `kind`/`form` 派生 · 索引树(root/root_ref 及四条树闸)·
10 个没有读者也没有闸的字段。`subject` 降为属性,不再是分层的轴。

★ADR 0085 ⑤/⑦:ref 的**语法**也归声明侧 —— 以 MCP Resource Template(RFC 6570)声明,
并给出 builder/parser 对,`context_reader` 从「自己认语法」改成「调声明侧解析」。

同 `infra/api.py`:只读、零副作用、不碰运行态。
"""

import glob
import os
import re
import sys

import yaml


HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(HERE, "core")
REPO_ROOT = os.path.dirname(HERE)

_DOMAIN_YAML = os.path.join(REPO_ROOT, "context", "domain.yaml")

# 目录结构不得与三档模型漂移(validation_errors 规则 7)
_TIER_TEMPLATE_PREFIX = {1: "templates/single/", 2: "templates/durable/"}


class ContextDeclarationError(ValueError):
    pass


def _load_yaml(path):
    with open(path, encoding="utf-8") as stream:
        return yaml.safe_load(stream) or {}


def _context_domain():
    return _load_yaml(_DOMAIN_YAML)


def _derive_module():
    ops = os.path.join(HERE, "ops")
    if ops not in sys.path:
        sys.path.insert(0, ops)
    import derive_tier as _module      # noqa: PLC0415
    return _module


# ── 文种 ──────────────────────────────────────────────────────────────────────

def doc_ids(tier=None, core_dir=None):
    """「文种」的 id 集合;给定 tier 则只出那一档。

    ★ **有 `schema` ⟺ 它是一个文种** —— 判别式就是这一条,不另设 `form` 字段。
      `plane == "work"`      ≡ `doc_ids(tier=1)` = {spec, plan, report}
      `plane == "knowledge"` ≡ `doc_ids(tier=2)` = 6 个知识文种
    两面一协议可从 tier + 有无 schema **无损复原** —— ADR 0061 规则零改动的机器证明。

    ⚠️ 2026-08-08:旧的 `entries()` 兼容视图连同 `kind`/`form` 两个派生值一起删了
    (17 处引用里只有 1 个真外部消费者,其余全在给这个视图自己做对账)。本函数改为直读
    `carriers()`,少一层间接。
    """
    return {item["id"] for item in carriers()
            if item.get("schema") and item.get("id")
            and (tier is None or item.get("tier") == tier)}


# ── 访问层 ────────────────────────────────────────────────────────────────────
#
# annotations 用 MCP 原生语义(ADR 0085 ⑦:自造的接收者/优先级轴由它取代):
#   audience ∈ {"user","assistant"} —— 这份内容给人看还是给 agent 看(可同时)
#   priority ∈ [0,1]                —— **提示,不是排序**;排序权在接收方(合 ADR 0062)
# `lastModified` 是每个实例的属性(读时填),不在模板上声明。

def templates(core_dir=None):
    """访问层:MCP Resource Template 声明(原样拷贝)。"""
    return [dict(item) for item in ((_context_domain().get("resources") or {}).get("read") or [])]


def _harvest_specials():
    """`todo` / `none` —— 是去向 token 但不是 carrier(前者是台账一行,后者是「没有去向」的名字)。

    私有:唯一消费者是 `harvest_destinations()`。此前是公开面但零外部调用者。

    ★ 2026-08-10(ADR 0105 · B-3):声明源自 `domain.yaml` 搬到 `core/vocabulary.yaml`
    —— 它原本住在 ADR 0103 ⑧ 要降为派生物的那个文件里。
    """
    return [dict(item) for item in (_vocabulary().get("harvest_specials") or [])]


def _vocabulary():
    """`context/core/vocabulary.yaml` —— ref scheme 闭集与 harvest 特例的声明源。"""
    return _load_yaml(os.path.join(REPO_ROOT, "context", "core", "vocabulary.yaml"))


def read_schemes(core_dir=None):
    """`context_read` 合法 scheme 的**裸名**集合(供 urlparse().scheme 直接比对)。

    从 `templates[].uriTemplate` 前缀派生 —— 此前是 `carriers[].read_scheme` 一个独立
    字段,两者会漂;现在少一个字段 = 少一个漂移面。
    """
    out = set()
    for template in templates(core_dir):
        uri = template.get("uriTemplate") or ""
        if "://" in uri:
            out.add(uri.split("://", 1)[0])
    return out


def resource_templates(core_dir=None):
    """MCP `resources/templates/list` 的声明源。

    模板本身就是数据,不再被注册表门控(此前「替代品是被替代物的依赖」)。
    也不再带 `scheme`/`carrier`/`carrier_status` —— 第一个是**非 MCP 字段**、此前被
    `context_resources.templates()` 透传到了线上,后两个下游本来就 strip 掉。
    """
    return templates(core_dir)


# ── carriers[](ADR 0100 ⑨)────────────────────────────────────────────────────
#
# 声明住**各 domain 的 `domain.yaml`**,不住这里 —— `context/` 只拥有 schema + 编译器 +
# ref 语法 + 生命周期规则(协议 §9 不变量 10)。本模块只是**读门**:把散在各域的
# `carriers[]` 汇成一张表,供 validator 与运行侧共用。
#
# ★ 运行侧要判「这个 ref 属于哪个主体」**必须走这里**,不得自持第二套 scheme→subject 映射。
#   同一个轴两个真相 = 协议 §2.1 的违反,与 memory 双轨(M6 #1)是同一形状。

_SUBJECT_ORDER = ("hand-session", "workitem", "project", "principal")


def _manifest_paths(repo_root=None):
    return sorted(glob.glob(os.path.join(repo_root or REPO_ROOT, "*", "domain.yaml")))


def _carrier_sources(repo_root=None):
    """carrier 声明的**两个**合法落点,按域配对返回 `(domain, document)`。

    ★ 2026-08-10(ADR 0105 · B-3):原来只扫 `*/domain.yaml`。但 ADR 0103 ⑧ 要把
    `<citizen>/domain.yaml` 降为**反射派生物**,而生成器不认识 `carriers` ——
    留在 manifest 里的 carrier 会在降派生那天被**静默抹掉**
    (`gen-citizen-manifest.py` 已加 `_refuse_silent_drop` 拦着,但那只是拦,不是解)。

    所以真正的解是**把声明数据搬去 `core/`**。context 的 15 条已经搬完;
    其余域(如 workitem 的 4 条)**可以留在 manifest 里** —— 两处都扫,
    谁先迁谁搬,不必一次到齐。**同一个域两处都有会抛**,不许有第二份真相。
    """
    root = repo_root or REPO_ROOT
    by_domain = {}
    for path in _manifest_paths(root):
        document = _load_yaml(path)
        domain = document.get("domain") or os.path.basename(os.path.dirname(path))
        by_domain[domain] = [("domain.yaml", document.get("carriers") or [])]
    for path in sorted(glob.glob(os.path.join(root, "*", "core", "carriers.yaml"))):
        domain = os.path.basename(os.path.dirname(os.path.dirname(path)))
        items = _load_yaml(path).get("carriers") or []
        slot = by_domain.setdefault(domain, [])
        if any(existing for _src, existing in slot):
            raise ContextDeclarationError(
                "%s 的 carrier 在两处都声明了(domain.yaml 与 core/carriers.yaml)"
                " —— 不许有第二份真相,搬完要把 manifest 里那段删掉" % domain)
        slot.append(("core/carriers.yaml", items))
    return [(domain, items) for domain, slots in sorted(by_domain.items())
            for _src, items in slots]


def carriers(repo_root=None):
    """全部 domain 声明的 carrier 条目;每条附 `domain`(出处)与 `tier`(派生值)。

    `tier` 是**算出来的**,不是读出来的 —— `(subject, medium)` 表外组合会抛,
    不 fallback(见 `ops/derive_tier.py`)。

    两个落点见 `_carrier_sources()`。
    """
    out = []
    for domain, items in _carrier_sources(repo_root):
        for item in items:
            if isinstance(item, dict):
                entry = dict(item)
                entry["domain"] = domain
                entry["tier"] = _derive_tier(entry.get("subject"), entry.get("medium"))
                out.append(entry)
    return out


def _derive_tier(subject, medium):
    """转发到 `ops/derive_tier.py` —— **唯一实现**,本模块不持副本。

    目录名带连字符不能当包,故用 path 插入。取不到就抛,**不静默降级**:
    静默降级会让 tier 变成猜的,而整条迁移路径的承重前提就是它算得准。
    """
    return _derive_module().derive_tier(subject, medium)


def carrier_index(repo_root=None):
    """`id -> carrier`。id 跨域唯一(`carrier_errors` 规则 1 保证)。"""
    return {item["id"]: item for item in carriers(repo_root) if item.get("id")}


def _resident_text(repo_root=None):
    """常驻入口的全文 —— `exposure: documented` 闸拿它当「agent 知道什么」的近似。

    今天只有 `CLAUDE.md` 一处。取不到返回 `None` = **跳过这条闸**,不报假红:
    在没有 CLAUDE.md 的项目里(装机前、或纯 library 仓)这条闸没有意义。
    """
    path = os.path.join(repo_root or REPO_ROOT, "CLAUDE.md")
    try:
        with open(path, encoding="utf-8") as stream:
            return stream.read()
    except OSError:
        return None


def orphan_errors(subject, repo_root=None):
    """主体终结时的**孤儿闸**(ADR 0100 ⑤ · brief §6.3)。

        subject 终结 ⟹ 该 subject 下每一条 carrier 必须命中 `promote_to` 或 `evict`
        未命中 ⟹ 判孤儿 ⟹ 阻断

    ★ 它拦的是**声明缺陷**,不是人的判断。ADR 0062 的立场是关单是汇总不是门、判断权在人;
      孤儿闸只问「这条 carrier 有没有去向」,不问「该不该留」——后者永远是人的。
      所以它不可能因为「人还没决定」而红,只会因为「没人说过它去哪」而红。

    这把「关单即汇总」从纪律变成机器闸,是 `memory-plane.md` §0 那句
    「关单收割**一次都没跑通过**」的直接修法。
    """
    errors = []
    for item in carriers(repo_root):
        if item.get("subject") != subject:
            continue
        if item.get("truth_owner") == "federated":
            continue          # OC 不拥有 ⟹ 去向不归 OC 定(C0 三条)
        if item.get("promote_to") or item.get("evict"):
            continue
        errors.append(
            "carrier '%s'(%s 域)在 %s 终结时既没有 promote_to 也没有 evict —— "
            "判孤儿:没有任何地方说过它去哪,于是它会**静默消失**"
            % (item.get("id"), item.get("domain"), subject))
    return errors


def template_subjects(repo_root=None):
    """`template name -> subject` —— 从 `carriers[].reads_via` **派生**,不是第二张表。

    ★ 这是运行侧判「这个 ref 属于哪个主体」的**唯一**依据。此前
      `brain-mcp/app/context_ref_resolver.py::_subject()` 自持一份 scheme→subject 硬编码,
      那是同一个轴的第二个真相(协议 §2.1 违反,与 memory 双轨 M6 #1 同形)。

    一条模板映射到多个 subject 就抛 —— 那说明模板与主体的粒度对不上,是建模问题:
    `memory://` 正是靠 `global-memory` / `project-memory` **两条模板**把两个主体分开的,
    合成一条就再也判不出来了。
    """
    out = {}
    for item in carriers(repo_root):
        subject = item.get("subject")
        for name in (item.get("reads_via") or []):
            if out.setdefault(name, subject) != subject:
                raise ContextDeclarationError(
                    "读模板 '%s' 同时被 %s 与 %s 两个主体的 carrier 引用 —— "
                    "模板与主体的粒度对不上,运行侧将判不出 ref 归谁"
                    % (name, out[name], subject))
    return out


def subject_for_ref(uri, repo_root=None, core_dir=None):
    """ref → subject;认不出返回 `None`(与 `parse_ref` 同为 fail-closed)。"""
    parsed = parse_ref(uri, core_dir)
    if not parsed:
        return None
    by_uri = {t.get("uriTemplate"): t.get("name") for t in templates(core_dir)}
    name = by_uri.get(parsed["template"])
    if name is None and parsed["template"] == _MEMORY_SHORTHAND:
        name = by_uri.get("memory://project/{project}")   # 简写与它同义(parse_ref 里兜的那条)
    return template_subjects(repo_root).get(name)


def carrier_errors(repo_root=None):
    """`carriers[]` 的结构闸 —— 读盘 + 套规则。返回错误串列表(空 = 绿)。"""
    root = repo_root or REPO_ROOT
    try:
        items = carriers(root)
    except Exception as exc:      # noqa: BLE001 —— 表外 (subject, medium) 必须响亮
        return ["carriers 读取失败:%s" % exc]

    owners = {}
    for path in _manifest_paths(root):
        document = _load_yaml(path)
        if document.get("domain"):
            owners[document["domain"]] = (document.get("truth") or {}).get("owner")

    return carrier_rule_errors(items, owners, {t.get("name") for t in templates()}, root)


def carrier_rule_errors(items, owners, template_names, repo_root=None):
    """结构闸的**纯函数**部分。

    与读盘分开是为了让红绿例能定点破坏 —— 没有红例的门是假门。

    ⚠️ 2026-08-08:**索引树整套退役**(root / root_ref / 根唯一 / 孤儿枝 / 跨树挂靠 / 环检测)。
    它守的是「够不到的正文 = 白写的正文」,但守的方式是**声明自洽**(链接得上就绿),
    而不是**机制通畅**。实证:`design → design-index → claude-md` 链一直是绿的,
    可 `CLAUDE.md` 里从来没有一句话提过 `docs/design/` 存在 —— 一只手从入口出发
    **根本走不到那个目录**,树却报绿。换成下面规则 2 那条:直接检真实机制。
    """
    errors = []

    # 1. id 跨域唯一
    seen = {}
    for item in items:
        entry_id = item.get("id")
        if entry_id in seen:
            errors.append("carrier '%s' 在 %s 与 %s 重复声明(id 必须跨域唯一)"
                          % (entry_id, seen[entry_id], item.get("domain")))
        seen[entry_id] = item.get("domain")

    # 2. ★ exposure: documented ⟹ 它的 dir 必须真的在 CLAUDE.md 里被提到。
    #
    #    这是索引树的替代品,也是本模块唯一一条检**真实机制**而不是检声明自洽的闸:
    #    documented 这一档的全部机制就是「一句说明让 agent 知道它存在与在哪」——
    #    说明不在入口里,这一档就是空的。
    resident_text = _resident_text(repo_root)
    if resident_text is not None:
        for item in items:
            if item.get("exposure") != "documented":
                continue
            dirs = item.get("dir") or []
            if not dirs:
                errors.append("carrier '%s' 是 exposure: documented 却没有 dir —— "
                              "说明要告诉 agent「在哪」,没有 dir 就没有可说的" % item.get("id"))
                continue
            missing = [d for d in dirs if d not in resident_text]
            if missing:
                errors.append(
                    "carrier '%s' 是 documented,但 CLAUDE.md 里没提过 %s —— "
                    "手从入口出发不知道这个目录存在,等于写了没人读(exposure 闸)"
                    % (item.get("id"), " / ".join(missing)))

    for item in items:
        entry_id = item.get("id")

        # 3. truth 对齐:== 所在 domain 的 truth.owner,或字面 federated
        owner = item.get("truth_owner")
        expected = owners.get(item.get("domain"))
        if owner == "principal" and item.get("subject") != "principal":
            errors.append("carrier '%s' 声明 principal 拥有,但 subject 不是 principal"
                          % entry_id)
        elif owner and owner not in ("federated", "principal") and owner != expected:
            errors.append("carrier '%s' 的 truth_owner 是 '%s',但它住在 %s 域"
                          "(truth.owner = '%s')—— 一份真相只能有一个 owner(协议 §2.1)"
                          % (entry_id, owner, item.get("domain"), expected))

        # 4. 上浮方向:只许指向寿命更长的主体
        subject = item.get("subject")
        for target in (item.get("promote_to") or []):
            if subject in _SUBJECT_ORDER and target in _SUBJECT_ORDER:
                if _SUBJECT_ORDER.index(target) <= _SUBJECT_ORDER.index(subject):
                    errors.append(
                        "carrier '%s' 从 %s 上浮到 %s —— promote_to 只许指向**寿命更长**的主体"
                        "(%s)" % (entry_id, subject, target, " < ".join(_SUBJECT_ORDER)))

        # 5. reads_via 必须逐条追溯到已登记的读模板(协议 §9 不变量 5:不新写第二份模板表)
        for ref in (item.get("reads_via") or []):
            if ref not in template_names:
                errors.append("carrier '%s' 的 reads_via 指向未登记的模板:'%s'"
                              % (entry_id, ref))

    return errors


# ── 关单汇总的去向闭集 ────────────────────────────────────────────────────────

def harvest_destinations(core_dir=None):
    """去向闭集 —— 此前硬编码在三处(schema / validator / workitem_service)的单一真相源。

    = 全部 entry 的 harvest token(**派生**)+ harvest_specials 的 token(**声明**)。
    为什么不能纯从 tier/kind 推:`memory` 的 token 是 `learn`(写的是动作不是落点);
    `todo`/`none` 根本不是条目;`semantic` 是 tier2 curated 但结构上收割不了(编译产物);
    `product`/`runbook`/`reference` 在 tier2 却刻意不在闭集(扩它是行为改变,ADR 0086 明确不做)。
    """
    from_carriers = {c["harvest"] for c in carriers() if c.get("harvest")}
    specials = {s["token"] for s in _harvest_specials() if s.get("token")}
    return tuple(sorted(from_carriers | specials))


def long_term_destinations(core_dir=None):
    """出了这个 WorkItem 还活着的去向 —— 即全部来自 carrier 的 token(规则 9 保证 tier>=2)。"""
    return tuple(sorted({c["harvest"] for c in carriers() if c.get("harvest")}))


# ── ref 语法(ADR 0085 ⑤/⑦)──────────────────────────────────────────────────
#
# 每条模板 = 一个 RFC 6570 uriTemplate + 它的形检。`{param}` 段与 `_PATTERNS` 同名键对应。
# 这里是**唯一**的 ref 语法真相源;`context_reader.py` 不得再自持正则。

_PATTERNS = {
    # project slug:与 projects registry 同形
    "project": re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"),
    # WorkItem id:**不自持** —— 与 workitem/api.py 同源(见 workitem_id_pattern())
    "workitem": re.compile(r"^wi_[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$"),
    "artifact": re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$"),
    "principal": re.compile(r"^[a-z][a-z0-9-]{0,30}[a-z0-9]$"),
    # runlog 条目 / repo 内相对路径:**刻意宽** —— 必须是运行侧既有行为的超集,
    # 否则收语法这一步会静默拒掉带空格或非 ASCII 文件名的真实文档。
    # 只挡控制字符与 `?#`(它们会让 urlparse 切出 query/fragment);
    # 路径穿越由 `..` 段单独挡 + 运行侧 `_safe_file` 再守一次(两道,不减)。
    "entry": re.compile(r"^[^\x00-\x1f?#]{1,255}$"),
    "path": re.compile(r"^[^\x00-\x1f?#]{1,255}$"),
    # 全局记忆的三个具名文件(闭集)
    "name": re.compile(r"^(MEMORY|USER|global-notes)\.md$"),
}

# `memory://<project>` 简写:不单列模板(会与 memory://global 的 host 位冲突),在 parser 里兜。
_MEMORY_SHORTHAND = "memory://{project}"


def _check(kind, value):
    pattern = _PATTERNS.get(kind)
    return bool(pattern and isinstance(value, str) and pattern.fullmatch(value))


def parse_ref(uri, core_dir=None):
    """ref → {scheme, template, params};不合语法或 scheme 未注册返回 None。

    **fail-closed 的第一道**:未注册 scheme 与语法不合返回同一个 None,调用方据此
    一律走 not_found —— 不泄漏「这个 scheme 存在但你写错了」(ADR 0078)。

    ★ADR 0086 起不再返回 `carrier` 键:合并后 `repo://` 对应 9 条 entry,scheme→条目
    不再是 1:1,该键已无法唯一确定(且全仓零消费者)。识别用 `template`。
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
            return {"scheme": scheme, "template": template, "params": params}
        return None

    if scheme == "repo" and len(segments) >= 2 and segments[0]:
        return _ok("repo://{project}/{path}",
                   {"project": segments[0], "path": "/".join(segments[1:])})
    # `work://<project>/<unit>[/<file>]` —— 中心 Memory 空间的单期 Context(storage-convergence M1a)。
    # 形状与 repo:// 逐字同构(同一个 {project}/{path}),故复用同一组 _PATTERNS,不新造语法。
    # 单元本身(`work://p/wi_x-slug`,path 只有一段)与单元内文件都合法 —— 前者是 `context.root_ref`。
    if scheme == "work" and len(segments) >= 2 and segments[0]:
        return _ok("work://{project}/{path}",
                   {"project": segments[0], "path": "/".join(segments[1:])})
    if scheme == "desk" and len(segments) >= 2 and segments[0]:
        # desk_ref 按 segment percent-encode;encoded slash/backslash 不能在解码后变成新层级。
        from urllib.parse import unquote
        decoded = []
        for raw in segments[1:]:
            part = unquote(raw)
            if "/" in part or "\\" in part:
                return None
            decoded.append(part)
        return _ok("desk://{principal}/{path}",
                   {"principal": segments[0], "path": "/".join(decoded)})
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
    if scheme == "work":
        return "work://%s/%s" % (params["project"], params["path"])
    if scheme == "desk":
        from urllib.parse import quote
        encoded = "/".join(quote(part, safe="-._~") for part in params["path"].split("/"))
        return "desk://%s/%s" % (params["principal"], encoded)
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

    此前 `context_reader.py` 与 `workitem/api.py` 各持一份同样的正则,两处会漂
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
    """Context 声明的形检。返回错误串列表(空 = 绿)。"""
    repo = repo_root or REPO_ROOT
    errors = []

    try:
        items = [i for i in carriers(repo) if isinstance(i, dict)]
        tmpls = [t for t in templates() if isinstance(t, dict)]
    except Exception as exc:      # noqa: BLE001
        return ["context 声明读取失败:%s" % exc]

    errors.extend(carrier_errors(repo))

    # 2. templates[].name / uriTemplate 全表唯一(MCP 本来就要求 name 唯一)
    seen_names, seen_uris = set(), set()
    for template in tmpls:
        name, uri = template.get("name"), template.get("uriTemplate")
        if name in seen_names:
            errors.append("template name '%s' 重复(MCP 要求唯一)" % name)
        seen_names.add(name)
        if uri in seen_uris:
            errors.append("uriTemplate %r 重复" % uri)
        seen_uris.add(uri)

    seen_ids, seen_harvest = set(), {}
    for item in items:
        entry_id = item.get("id")

        # 1. id 全表唯一(跨域唯一由 carrier_rule_errors 规则 1 再守一道)
        if entry_id in seen_ids:
            errors.append("carrier '%s' 重复注册(id 必须全表唯一)" % entry_id)
        seen_ids.add(entry_id)

        # 3. reads_via 死指针即红
        for ref in (item.get("reads_via") or []):
            if ref not in seen_names:
                errors.append("carrier '%s' 的 reads_via 指向不存在的模板:'%s'(死指针)"
                              % (entry_id, ref))

        # 4. planned 必带 note(schema 也管;这里覆盖无 jsonschema 的降级路径)
        if item.get("status") == "planned" and not str(item.get("note") or "").strip():
            errors.append(
                "carrier '%s' 是 planned 但没有 note —— 必须写明缺的是什么,"
                "否则『名字先在』会退化成『名字挂着没人管』" % entry_id)

        # 5. 文种(= 有 schema)的 schema 文件必须存在。
        #    ★ 基准是**它的 component**:context/<component>/core/ —— 总-分-分之后每个分自持
        #      它那类上下文的 schema 与模板,不再挤在一个 context/core/ 里。
        component = item.get("component")
        declared = item.get("schema")
        if declared and component:
            if not os.path.isfile(os.path.join(HERE, component, "core", declared)):
                errors.append("carrier '%s' 的 schema 指向不存在的文件:%s/core/%s"
                              % (entry_id, component, declared))

        # 7. template 存在 + 前缀与 tier 对齐(目录结构不得与三档模型漂移)
        template_rel = item.get("template")
        if template_rel and component:
            if not os.path.isfile(os.path.join(HERE, component, "materialize", template_rel)):
                errors.append("carrier '%s' 的 template 指向不存在的文件:%s/materialize/%s"
                              % (entry_id, component, template_rel))
            expected = _TIER_TEMPLATE_PREFIX.get(item.get("tier"))
            if expected and not template_rel.startswith(expected):
                errors.append(
                    "carrier '%s' 是 tier %s,template 应住 %s,实际 %r —— "
                    "目录结构不得与三档模型漂移"
                    % (entry_id, item.get("tier"), expected, template_rel))

        # 9. harvest:只许 tier>=2,且 token 全表唯一
        token = item.get("harvest")
        if token:
            if (item.get("tier") or 0) < 2:
                errors.append("carrier '%s' 是 tier %s 却声明了 harvest '%s' —— "
                              "单期产物不能是关单去向(去向必须比这一单活得久)"
                              % (entry_id, item.get("tier"), token))
            if token in seen_harvest:
                errors.append("harvest token '%s' 被 '%s' 与 '%s' 同时声明(必须唯一)"
                              % (token, seen_harvest[token], entry_id))
            else:
                seen_harvest[token] = entry_id

    # 8. schema / template 引到的文件必须在 install-context.sh 的分发清单里
    #    教训:0057 曾只加 CI 引用没加 cp,新装项目 CI 必红(ADR 0061 ⑧ 顺修)。
    install_sh = os.path.join(HERE, "materialize", "install", "install-context.sh")
    try:
        with open(install_sh, encoding="utf-8") as stream:
            install_text = stream.read()
    except OSError:
        install_text = None
    if install_text:
        for item in items:
            for key in ("schema", "template"):
                rel = item.get(key)
                if not rel:
                    continue
                base = os.path.basename(rel)
                folder = os.path.dirname(rel)
                covered = base in install_text or (folder and (folder + "/") in install_text)
                if not covered:
                    errors.append(
                        "carrier '%s' 的 %s(%s)不在 install-context.sh 的分发清单里 —— "
                        "新装项目会缺件、CI 必红(ADR 0061 ⑧ 的复发防线)"
                        % (item.get("id"), key, rel))

    # 10. 每个 {param} 必须有形检,否则等于没校验就放行
    for template in tmpls:
        uri = template.get("uriTemplate") or ""
        for param in re.findall(r"\{([a-z]+)\}", uri):
            if param not in _PATTERNS:
                errors.append("Resource Template %r 的 {%s} 段没有形检规则" % (uri, param))

    # 12. uriTemplate 必须与 Resources API 的 @mcp.resource 装饰器逐字一致。
    serve = os.path.join(repo, "brain-mcp", "app", "context_resources_api.py")
    try:
        with open(serve, encoding="utf-8") as stream:
            serve_text = stream.read()
    except OSError:
        serve_text = None
    if serve_text is not None:
        for template in tmpls:
            uri = template.get("uriTemplate") or ""
            if uri and uri not in serve_text:
                errors.append(
                    "uriTemplate %r 未出现在 context_resources_api.py —— context/domain.yaml 与 "
                    "@mcp.resource 装饰器漂移(形状错则 :8932/:8933 起不来)" % uri)

    # 13. WorkItem id 正则不得与 workitem/api.py 漂移(此前正是两份拷贝)
    upstream = workitem_id_pattern()
    if upstream.pattern != _PATTERNS["workitem"].pattern:
        errors.append(
            "WorkItem id 正则与 workitem/api.py 漂移:上游 %r vs 本模块副本 %r —— "
            "单一真相源在 workitem/api.py,请同步本模块的 _PATTERNS['workitem']"
            % (upstream.pattern, _PATTERNS["workitem"].pattern))

    return errors
