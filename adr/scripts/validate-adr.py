#!/usr/bin/env python3
"""Validate ADR frontmatter against the one-creator ADR schema.

Usage:  validate-adr.py [ADR_DIR]   (default: docs/adr)
CI/pre-commit friendly: exits non-zero on any violation, prints每条错误.
Deps: PyYAML(必需). jsonschema(可选,有则做完整 schema 校验;无则退回内置必填/枚举检查)。
The canonical schema is adr/schema/adr.schema.json (resolved relative to this script,
or via $ADR_SCHEMA). Drop a copy beside the project's ADRs when installed.
"""
import os, re, sys, glob

def _load_yaml():
    try:
        import yaml  # type: ignore
        return yaml
    except ImportError:
        sys.exit("ERROR: 需要 PyYAML(pip install pyyaml)")

FM_RE = re.compile(r"^---\n(.*?)\n---\n", re.DOTALL)
STATUSES = {"proposed", "accepted", "rejected", "superseded", "deprecated"}
REQUIRED = ["id", "title", "status", "date", "deciders"]

def find_schema():
    for p in [os.environ.get("ADR_SCHEMA"),
              os.path.join(os.path.dirname(__file__), "..", "schema", "adr.schema.json"),
              os.path.join(os.path.dirname(__file__), "adr.schema.json"),
              "adr.schema.json"]:
        if p and os.path.isfile(p):
            return p
    return None

def parse_frontmatter(text, yaml):
    m = FM_RE.match(text)
    if not m:
        return None, "缺少 YAML frontmatter(--- 块)"
    try:
        return yaml.safe_load(m.group(1)) or {}, None
    except Exception as e:
        return None, f"frontmatter YAML 解析失败: {e}"

def main():
    yaml = _load_yaml()
    adr_dir = sys.argv[1] if len(sys.argv) > 1 else "docs/adr"
    def _skip(f):
        b = os.path.basename(f).lower()
        return b.startswith("readme") or "template" in b   # 索引/模板不是 ADR
    files = sorted(f for f in glob.glob(os.path.join(adr_dir, "*.md")) if not _skip(f))
    if not files:
        print(f"(no ADRs in {adr_dir}/)"); return 0

    schema = None
    schema_path = find_schema()
    validator = None
    if schema_path:
        import json
        schema = json.load(open(schema_path))
        try:
            import jsonschema  # type: ignore
            validator = jsonschema.Draft202012Validator(schema)
        except ImportError:
            print("note: jsonschema 未装,退回内置必填/枚举检查(pip install jsonschema 可启用完整校验)")

    errors, ids = [], {}
    for f in files:
        fm, err = parse_frontmatter(open(f, encoding="utf-8").read(), yaml)
        if err:
            errors.append(f"{f}: {err}"); continue
        # 完整 schema 校验(有 jsonschema 时)
        if validator:
            for e in sorted(validator.iter_errors(fm), key=str):
                errors.append(f"{f}: schema: {e.message}")
        else:  # 内置回退
            for k in REQUIRED:
                if k not in fm or fm[k] in (None, "", []):
                    errors.append(f"{f}: 缺必填字段 '{k}'")
            if fm.get("status") not in STATUSES:
                errors.append(f"{f}: status '{fm.get('status')}' 非法(应 {sorted(STATUSES)})")
            if fm.get("status") == "superseded" and not fm.get("superseded_by"):
                errors.append(f"{f}: superseded 必须配 superseded_by")
        # id 与文件名前缀一致
        base = os.path.basename(f)
        m = re.match(r"^(\d{4})[-_.]", base)
        fid = str(fm.get("id", "")).zfill(4) if str(fm.get("id", "")).isdigit() else fm.get("id", "")
        if m and fid and m.group(1) != fid:
            errors.append(f"{f}: 文件名编号 {m.group(1)} 与 frontmatter id '{fm.get('id')}' 不符")
        if fid:
            ids.setdefault(fid, []).append(base)
    # 编号唯一
    for fid, fs in ids.items():
        if len(fs) > 1:
            errors.append(f"重复编号 {fid}: {fs}")
    # supersede 链解析
    for f in files:
        fm, err = parse_frontmatter(open(f, encoding="utf-8").read(), yaml)
        if err: continue
        for field in ("superseded_by", "supersedes"):
            ref = fm.get(field)
            if ref and str(ref).zfill(4) not in ids:
                errors.append(f"{f}: {field} 指向不存在的 ADR {ref}")

    if errors:
        print(f"\n✗ {len(errors)} 处 ADR 校验问题:")
        for e in errors: print("  -", e)
        return 1
    print(f"✓ {len(files)} 份 ADR 全部通过校验")
    return 0

if __name__ == "__main__":
    sys.exit(main())
