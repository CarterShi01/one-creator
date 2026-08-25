from pathlib import Path

import yaml

from ..domain import policy


class YamlActivityPolicy:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path(__file__).with_name("scan.yaml")

    def document(self) -> dict:
        try:
            value = yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}
        except OSError as error:
            raise RuntimeError(f"Activity policy unavailable: {self.path}") from error
        return policy(value)


__all__ = ["YamlActivityPolicy"]
