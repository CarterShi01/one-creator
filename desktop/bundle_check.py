"""State-free checks for the actual frozen dependency/resource closure."""

from __future__ import annotations

from pathlib import Path
import sys
import zipfile


def check() -> dict:
    import yaml
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from jsonschema import Draft202012Validator, ValidationError
    from hands.adapters import adapters

    schema = {"type": "object", "required": ["role"], "properties": {"role": {"type": "string"}}}
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    validator.validate({"role": "join"})
    try:
        validator.validate({"role": 1})
    except ValidationError:
        pass
    else:
        raise RuntimeError("Bundled JSON Schema validator did not reject invalid data.")
    if yaml.safe_load(yaml.safe_dump({"mode": "join"})) != {"mode": "join"}:
        raise RuntimeError("Bundled YAML round trip failed.")
    key = Ed25519PrivateKey.generate()
    message = b"oc.native.bundle/1"
    key.public_key().verify(key.sign(message), message)
    catalog = adapters()
    if not catalog:
        raise RuntimeError("Bundled Agent adapter catalog is empty.")
    frozen = bool(getattr(sys, "frozen", False))
    if frozen:
        resources = Path(sys._MEIPASS)
        bridge = resources / "distribution" / "cli" / "oc-product.pyz"
        with zipfile.ZipFile(bridge) as archive:
            required = {"desktop/runtime.py", "desktop/bundle_check.py", "distribution/client/product_rpc.py"}
            if not required.issubset(archive.namelist()) or archive.testzip() is not None:
                raise RuntimeError("Bundled machine bridge is incomplete or corrupt.")
    return {
        "frozen": frozen,
        "checks": ["json-schema-validation", "yaml-roundtrip", "ed25519-roundtrip", "agent-catalog"],
        "agentCount": len(catalog),
        "bridgeResourcesChecked": frozen,
    }
