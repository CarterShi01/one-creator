"""adapter 基类 —— 定义 collect 契约 + 探测 vendored 采集件是否就位。"""
from __future__ import annotations
import importlib
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from _lib import NotConfigured  # noqa: E402

# vendored 采集件落这里(被 install-sources.sh clone+pin;vendor/ 全 gitignored)
VENDOR = Path(__file__).resolve().parents[3] / "vendor" / "founder-ambient"


class Adapter:
    """子类填 provider/收集逻辑。collect 返回 raw snapshot dict。"""
    provider: str = "base"

    def collect(self, source: dict) -> dict:
        raise NotImplementedError

    # --- 复用的探测 helper ---
    @staticmethod
    def require_module(mod: str):
        try:
            return importlib.import_module(mod)
        except ImportError as e:
            raise NotConfigured(f"采集件 python 模块 '{mod}' 未安装(见 install-sources.sh)") from e

    @staticmethod
    def require_cli(name: str) -> str:
        path = shutil.which(name)
        if not path:
            raise NotConfigured(f"采集件 CLI '{name}' 不在 PATH(见 install-sources.sh)")
        return path

    @staticmethod
    def require_path(p: str | Path, what: str) -> Path:
        path = Path(p).expanduser()
        if not path.exists():
            raise NotConfigured(f"{what} 不存在:{path}(填 sources/*.yaml 的真实路径/账号)")
        return path
