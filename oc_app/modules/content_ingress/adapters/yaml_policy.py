"""YAML declaration adapter for inbound trust and routing policy."""

from pathlib import Path
import os
import yaml


class YamlPolicyRepository:
    def __init__(self, path: str | Path | None = None) -> None:
        configured = path or os.environ.get("OC_INBOUND_POLICY")
        self._path = Path(configured) if configured else Path(__file__).parent / "declaration_data/policy.example.yaml"

    def current(self) -> dict[str, object]:
        value = yaml.safe_load(self._path.read_text(encoding="utf-8")) or {}
        if not isinstance(value, dict):
            raise ValueError("content-ingress policy must be a mapping")
        return value


__all__ = ["YamlPolicyRepository"]
