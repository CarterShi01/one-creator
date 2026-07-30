"""Public read boundary for Context carrier declarations (ADR 0080).

承载(carrier)= 一种上下文的物理住法。本模块是**声明侧**读门:回答「有哪些承载、
认哪些 scheme、各自什么生命周期」。**运行侧**(按 ref 取正文、按 audience 裁)是
`brain-mcp/native/context/context_reader.py`,两者不可互相取代。

同 `goal/api.py` · `infra/api.py`:只读、零副作用、不碰运行态。
"""

import json
import os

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

    return errors
