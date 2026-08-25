import json
from pathlib import Path


_DEFAULT = Path(__file__).resolve().parent / "declaration_data" / "views" / "system-model.v1.json"


class JsonSystemModelSource:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or _DEFAULT

    def graph(self) -> dict:
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except OSError as error:
            raise RuntimeError(f"Architecture system model is unavailable: {self.path}") from error
        if not isinstance(value, dict):
            raise ValueError("Architecture system model has invalid shape")
        return value


__all__ = ["JsonSystemModelSource"]
