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

#: Opens every procedure: what a person relies on whichever action they hand to
#: an Agent. Rules written here are not repeated in the procedures
#: (docs/design/30-interfaces/action-writing.md).
ENTRY = (
    "> You are carrying out the OC action `{ref}`. The person said one sentence and does not need to know how "
    "OC works inside: talk to them in their own language about what they can see (projects, pages, tasks, team "
    "members), and keep tool names, refs and ids to your tool calls. Write content into OC in the language the "
    "person and the existing material use; never translate their material.\n"
    "> Before any write, show the person every item you will write: where it lands, whether it is new or a "
    "change, and its full text. Write only what they explicitly agreed to.\n"
    "> State only what the Tools returned, and say so when you could not read something. Secrets and transcripts "
    "never go into OC. OC's Tools cannot delete: list what should go as a suggestion for the person.\n"
    "> When OC refuses, tell the person why in plain words. If the content changed underneath you, read it again "
    "and show the person again; if a format was rejected, correct it as OC says and resubmit; otherwise stop. "
    "Never reach the same effect another way.\n"
    "> End with a few plain sentences: what you did, where each thing landed in OC, and what is left for the "
    "person.\n\n"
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
