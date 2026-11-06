"""Validate actual generated core artifacts; write only on explicit --write."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from ops.generate_runtime import compile_environment
from hermes.mock_runtime import render


if __name__ == "__main__":
    for folder in ("hermes", "ops"):
        for file in (ROOT/folder).rglob("*.py"):
            ast.parse(file.read_text(), filename=str(file))
    artifacts=compile_environment("core")
    stack=next(yaml.safe_load(content) for name,content in artifacts.items() if name.endswith("stack.yml"))
    assert not any("hermes" in service or service == "n8n" for service in stack["services"])
    if "--write" in sys.argv:
        for name,content in artifacts.items():
            path=Path(name);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(content)
    for name,content in artifacts.items():
        assert Path(name).read_text() == content, name
    subprocess.run(["git","--no-pager","diff","--check","--","hermes","ops"],cwd=ROOT,check=True)
    mock=render()
    assert len(mock["services"])==13
    print(json.dumps({"core_artifacts_verified":len(artifacts),"mock_services":list(mock["services"]),
        "core_stack_sha256":hashlib.sha256(next(v for k,v in artifacts.items() if k.endswith("stack.yml")).encode()).hexdigest()}))
