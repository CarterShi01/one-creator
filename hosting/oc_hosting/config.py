"""Local configuration, credentials and state of hosting on this computer.

Everything that decides what hosting may do here lives in this file and
nowhere else: which Projects it works on, in which folders, with which Agents,
how many at once and which Agent actions it confirms with the person. OC
cannot change it.
"""

from __future__ import annotations

import json
import os
import re
import socket
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import catalog

SCHEMA = "oc.hosting-config/1"
#: Which Agent actions hosting confirms with the person (ask-human, kind permission):
#: ``ask`` every one; ``project-files`` reads, searches and edits inside the
#: project folder go ahead, everything else asks; ``never`` asks nothing.
CONFIRM_LEVELS = ("ask", "project-files", "never")
_PROJECT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
_SLUG = re.compile(r"[^a-z0-9._-]+")

#: Settings a person may change with ``oc-hosting set``; (minimum, maximum).
LIMITS = {
    "concurrency": (1, 8),
    "max_rounds": (1, 50),
    "stall_minutes": (2, 240),
    "max_restarts": (0, 10),
    "max_task_minutes": (10, 1440),
    "max_tasks_per_day": (1, 100),
    "min_free_disk_gb": (1, 500),
    "poll_seconds": (2, 60),
    "claim_seconds": (5, 300),
}
WORKTREE_MODES = ("auto", "always", "off")



def _home() -> Path:
    return Path(os.environ.get("HOME") or Path.home())


@dataclass(frozen=True)
class Paths:
    """Where hosting keeps its files; ``OC_HOSTING_HOME`` puts them all in one folder."""

    config_dir: Path
    state_dir: Path

    @classmethod
    def default(cls) -> "Paths":
        root = os.environ.get("OC_HOSTING_HOME")
        if root:
            base = Path(root).expanduser()
            return cls(base / "config", base / "state")
        config = Path(os.environ.get("XDG_CONFIG_HOME") or _home() / ".config") / "oc-hosting"
        state = Path(os.environ.get("XDG_STATE_HOME") or _home() / ".local" / "state") / "oc-hosting"
        return cls(config, state)

    @property
    def config_file(self) -> Path:
        return self.config_dir / "config.json"

    @property
    def credentials_dir(self) -> Path:
        return self.config_dir / "credentials"

    @property
    def pending_link(self) -> Path:
        return self.config_dir / "pending-link.json"

    @property
    def state_file(self) -> Path:
        return self.state_dir / "state.json"

    @property
    def log_file(self) -> Path:
        return self.state_dir / "oc-hosting.log"


def machine_slug(label: str) -> str:
    slug = _SLUG.sub("-", label.strip().lower()).strip("-.")[:60]
    return slug or "machine"


def default_machine_label() -> str:
    return (socket.gethostname() or "machine").split(".")[0][:80]


@dataclass
class Config:
    oc_url: str = ""
    machine_label: str = field(default_factory=default_machine_label)
    machine_ref: str = ""
    principal_ref: str = ""
    #: Agents this machine may drive; empty means every Agent of the directory
    #: that is ready here (installed and signed in).
    agents: list[str] = field(default_factory=list)
    projects: dict[str, str] = field(default_factory=dict)
    concurrency: int = 1
    max_rounds: int = 8
    stall_minutes: int = 20
    max_restarts: int = 2
    #: Hard local budgets. OC cannot raise them remotely.
    max_task_minutes: int = 180
    max_tasks_per_day: int = 8
    min_free_disk_gb: int = 5
    poll_seconds: int = 5
    claim_seconds: int = 10
    worktrees: str = "auto"
    #: One of CONFIRM_LEVELS. ``never`` is meant for a dedicated virtual machine.
    confirm: str = "project-files"
    #: Start the OC application, and hosting with it, when the person signs in.
    autostart: bool = False

    def __post_init__(self) -> None:
        if not self.machine_ref:
            self.machine_ref = "machine://" + machine_slug(self.machine_label)

    # ---------------------------------------------------------------- io
    @classmethod
    def load(cls, paths: Paths) -> "Config":
        if not paths.config_file.is_file():
            return cls()
        raw = json.loads(paths.config_file.read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
            raise ValueError(f"{paths.config_file} 不是托管的配置文件")
        values = {key: raw[key] for key in cls.__dataclass_fields__ if key in raw}
        config = cls(**values)
        config.validate()
        return config

    def save(self, paths: Paths) -> None:
        self.validate()
        write_private(paths.config_file, json.dumps(
            {"schema": SCHEMA, **asdict(self)}, ensure_ascii=False, indent=2) + "\n")

    def validate(self) -> None:
        for key, (low, high) in LIMITS.items():
            value = getattr(self, key)
            if not isinstance(value, int) or not low <= value <= high:
                raise ValueError(f"{key} 要在 {low} 到 {high} 之间")
        if self.worktrees not in WORKTREE_MODES:
            raise ValueError("worktrees 只能是 " + "、".join(WORKTREE_MODES))
        if self.confirm not in CONFIRM_LEVELS:
            raise ValueError("confirm 只能是 " + "、".join(CONFIRM_LEVELS))
        if not isinstance(self.autostart, bool):
            raise ValueError("autostart 只能是 true 或 false")
        unknown = [agent for agent in self.agents if agent not in catalog.agent_ids()]
        if unknown:
            raise ValueError("不支持的 Agent：" + "、".join(unknown))
        for project, folder in self.projects.items():
            if not _PROJECT.fullmatch(project):
                raise ValueError(f"项目名不合法：{project}")
            if not Path(folder).is_absolute():
                raise ValueError(f"文件夹必须是绝对路径：{folder}")

    # ---------------------------------------------------------- projects
    def add_project(self, project: str, folder: str) -> Path:
        if not _PROJECT.fullmatch(project):
            raise ValueError("项目名只能用字母、数字、点、下划线和连字符")
        path = Path(folder).expanduser().resolve()
        if not path.is_dir():
            raise ValueError(f"文件夹不存在：{path}")
        if path == Path(path.anchor) or path == _home().resolve():
            raise ValueError("不能把整个磁盘或主目录交给托管，请选一个项目文件夹")
        self.projects[project] = str(path)
        return path

    @property
    def connected(self) -> bool:
        return bool(self.oc_url)


def write_private(path: Path, text: str) -> None:
    """Write a file only its owner can read, replacing it atomically."""

    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    temporary = path.with_name(path.name + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.replace(temporary, path)


class Credentials:
    """The client credential of this machine and one MCP credential per Agent kind."""

    def __init__(self, paths: Paths) -> None:
        self.root = paths.credentials_dir

    def _file(self, name: str) -> Path:
        if not re.fullmatch(r"[a-z0-9-]{1,40}", name):
            raise ValueError("invalid credential name")
        return self.root / name

    def put(self, name: str, token: str) -> None:
        write_private(self._file(name), token.strip() + "\n")

    def get(self, name: str) -> str:
        path = self._file(name)
        if not path.is_file():
            return ""
        return path.read_text(encoding="utf-8").strip()

    @property
    def machine(self) -> str:
        """This machine's one MCP credential, shared by all its Agents and sessions."""

        return self.get("machine")

    def clear(self) -> None:
        if self.root.is_dir():
            for path in self.root.iterdir():
                path.unlink(missing_ok=True)


__all__ = ["CONFIRM_LEVELS", "Config", "Credentials", "LIMITS", "Paths", "WORKTREE_MODES",
           "default_machine_label", "machine_slug", "write_private"]
