"""Actions: what a person asks an Agent to do to one kind of resource.

OC has no model and takes no initiative. A person presses a button, copies one
short sentence, and says it to their own Agent; the Agent opens the named
action over MCP and carries it out with the owning module's Tools.

An action is an ordinary Contexture Skill under the Role of the module that
owns the resource. Its declaration lives beside that module's Tools:

    capabilities/<module>/actions.py        the list of ``Action`` declarations
    capabilities/<module>/actions/<name>.md the procedure the Agent follows

One declaration feeds both sides: the Skill an Agent opens, and the button and
sentence a client shows (``action_catalog``). Longer procedures compose
smaller Skills and Tools through ``uses`` and are opened step by step, so the
sentence a person sees stays one line.

A module stays independent: ``uses`` may bind only nodes of the action's own
module, so each module still compiles and is tested alone. A step that belongs
to another module is named in the procedure text and the Agent opens that
module itself.

The same list also holds the page's own operations (``kind="direct"``): new
page, upload, archive and so on. They exist so the ribbon is generated from
one table; a direct action names a ``command`` the client carries out itself
and never becomes a Skill or an MCP node. ``target`` says what the button sits
on: empty for the module's collection (all Projects, all Tasks, ...), otherwise
the kind of the one selected object.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from contexture import Skill

_FRONTMATTER = re.compile(r"\A---\n.*?\n---\n+", re.DOTALL)

#: Opens every procedure. It is the contract a person relies on when they hand
#: an action to an Agent: nothing is written before they have seen and agreed.
ENTRY = (
    "> 这是 OC 的动作 `{ref}`。OC 自己不做任何事，下面每一步都由你通过 OC 的工具完成。\n"
    "> 开始前用一句话告诉用户你要做什么。写入任何内容之前，先把将要新增、修改的内容完整列给用户，"
    "得到明确同意后才写；用户没有同意的部分不写。OC 的工具不能删除内容：需要删除时只列出建议，由用户自己处理。\n"
    "> 做完后用几句普通人能看懂的话说明：改了什么、放在哪里、还有什么没做。\n\n"
)


#: What a button sits on: the collection ("") or one kind of selected object.
TARGETS = ("", "project", "task", "agent", "member")
#: ``agent`` copies a sentence for the person's Agent; ``direct`` is done by the page.
KINDS = ("agent", "direct")
#: Ribbon groups, in display order. They only decide where a button sits.
GROUPS = ("new", "use", "organize", "review")
_COMMAND = re.compile(r"\A[a-z]+\.[a-z][a-z-]*\Z")


@dataclass(frozen=True, slots=True)
class Action:
    """One thing a person can do, or ask their Agent to do, to a module's resources."""

    module: str
    name: str
    #: Button label shown to the person.
    title: str
    #: Routing card an Agent reads before opening the procedure (agent actions only).
    description: str = ""
    #: The one sentence a person copies. ``{target}`` is the selected resource.
    sentence: str = ""
    #: What the button sits on; empty means the module's collection as a whole.
    target: str = ""
    uses: tuple[str, ...] = ()
    kind: str = "agent"
    group: str = "use"
    #: One or two Chinese sentences shown on hover; ``description`` stays the Agent's card.
    hint: str = ""
    #: Stable id the client carries out, ``<module>.<name>``; direct actions only.
    command: str = ""
    #: Position inside its group, ascending.
    order: int = 0
    #: False keeps a declared button out of the catalog until what it needs exists.
    available: bool = True

    @property
    def ref(self) -> str:
        return f"{self.module}/{self.name}"

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"{self.ref}: kind must be one of {KINDS}")
        if self.group not in GROUPS:
            raise ValueError(f"{self.ref}: group must be one of {GROUPS}")
        if self.target not in TARGETS:
            raise ValueError(f"{self.ref}: target must be one of {TARGETS}")
        if self.kind == "direct":
            self._check_direct()
            return
        if self.command:
            raise ValueError(f"{self.ref}: only a direct action has a command")
        if not self.description:
            raise ValueError(f"{self.ref}: an Agent action needs the description its Skill shows")
        if self.ref not in self.sentence:
            raise ValueError(f"{self.ref}: the sentence must name the action it opens")
        foreign = [ref for ref in self.uses if not ref.startswith(self.module + "/")]
        if foreign:
            raise ValueError(f"{self.ref}: uses must stay inside its own module, not {foreign}")
        if bool(self.target) != ("{target}" in self.sentence):
            raise ValueError(f"{self.ref}: a targeted action names {{target}} exactly when it has a target")

    def _check_direct(self) -> None:
        if self.command != f"{self.module}.{self.name}" or not _COMMAND.match(self.command):
            raise ValueError(f"{self.ref}: a direct action needs the command {self.module}.{self.name}")
        if self.uses:
            raise ValueError(f"{self.ref}: a direct action opens nothing over MCP, so it has no uses")
        # A direct action is never said to an Agent: its text must not send one to an OC action.
        if "OC 的" in self.sentence or "/" in self.sentence or "{target}" in self.sentence:
            raise ValueError(f"{self.ref}: a direct action has no sentence for an Agent")

    def public(self) -> dict[str, object]:
        """What a client needs to render the button; never the procedure.

        The first six keys are the original contract and keep their meaning,
        so a client that knows only those still renders its buttons.
        """
        return {"ref": self.ref, "module": self.module, "name": self.name,
                "title": self.title, "sentence": self.sentence, "target": self.target,
                "kind": self.kind, "group": self.group, "hint": self.hint,
                "command": self.command, "order": self.order}


def _body(directory: Path, name: str) -> str:
    path = directory / "actions" / f"{name}.md"
    if not path.is_file():
        raise FileNotFoundError(f"missing action procedure: {path}")
    return _FRONTMATTER.sub("", path.read_text(encoding="utf-8")).strip()


def skills(actions: tuple[Action, ...], declared_in: str) -> list[Skill]:
    """The Skills of one module's Agent actions; direct actions produce none."""
    directory = Path(declared_in).resolve().parent
    return [Skill(name=action.name, description=action.description,
                  instructions=ENTRY.format(ref=action.ref) + _body(directory, action.name),
                  uses=action.uses)
            for action in actions if action.kind == "agent"]


__all__ = ["Action", "ENTRY", "GROUPS", "KINDS", "TARGETS", "skills"]
