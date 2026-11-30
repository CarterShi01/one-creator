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

from .change_operation_guidance import CHANGE_OPERATION_GUIDANCE

_FRONTMATTER = re.compile(r"\A---\n.*?\n---\n+", re.DOTALL)

#: Opens every procedure: what a person relies on whichever action they hand to
#: an Agent. Rules written here are not repeated in the procedures
#: (docs/design/30-interfaces/action-writing.md).
ENTRY = (
    "> You are carrying out the OC action `{ref}`. The person said one sentence and does not need to know how "
    "OC works inside: talk to them in their own language about what they can see (projects, pages, tasks, team "
    "members), and keep tool names, refs and ids to your tool calls. Write content into OC in the language the "
    "person and the existing material use; never translate their material.\n"
    "> The person's request authorizes its stated objective within their existing access. Read the current "
    "baseline, explain a concise plan when useful, and carry out in-scope, recoverable changes. Do not request "
    "per-file or per-version approval or paste every intermediate edit. Stop for missing authorization, "
    "scope expansion, irreversible effects, or an explicit owner/action-specific consent requirement; "
    "explain the proposed effect and obtain that consent before proceeding.\n"
    "> State only what the Tools returned, and say so when you could not read something. Secrets and transcripts "
    "never go into OC. Project Resources can be moved or recoverably recycled only through their owner, "
    "inside notes/ or resources/, using the current source etag. Recycling preserves file contents in history "
    "for authorized restore; it is not arbitrary-path or permanent deletion. Follow any stricter "
    "suggest-only limit in this action, and never bypass Team governance or sharing's human final Send.\n"
    "> When OC refuses, tell the person why in plain words. If the content changed underneath you, read it again "
    "and show the person again; if a format was rejected, correct it as OC says and resubmit; otherwise stop. "
    "Never reach the same effect another way.\n"
    "> End with a few plain sentences: what you did, where each thing landed in OC, and what is left for the "
    "person.\n\n"
)


#: What a button sits on: the collection ("") or one kind of selected object.
TARGETS = ("", "project", "task", "agent", "member", "machine", "session")
#: ``agent`` copies a sentence for the person's Agent; ``direct`` is done by the page.
KINDS = ("agent", "direct")
#: Ribbon groups, in display order. They only decide where a button sits.
GROUPS = ("new", "use", "organize", "review")
_COMMAND = re.compile(r"\A[a-z]+\.[a-z][a-z-]*\Z")
_NAME = re.compile(r"\A[a-z][a-z0-9-]*\Z")
#: A condition is ``<object>.<fact>``; the vocabulary and what each one means to
#: a person live in ``frontend/contract/actions.ts`` (``ACTION_CONDITIONS``).
_CONDITION = re.compile(r"\A[a-z]+\.[a-z][a-z-]*\Z")


@dataclass(frozen=True, slots=True)
class Variant:
    """One way of doing an Agent action: its own name, menu line and sentence.

    The first variant of an action is its default and copies exactly the
    action's own sentence, so pressing the button and picking the first line
    say the same thing. A variant exists only when the action's procedure
    really distinguishes it.
    """

    name: str
    #: The menu line, e.g. 「只查重叠」.
    title: str
    #: One short Chinese sentence under the title.
    hint: str
    #: What the person copies for this way; names the action like ``sentence``.
    sentence: str

    def public(self) -> dict[str, str]:
        return {"name": self.name, "title": self.title, "hint": self.hint, "sentence": self.sentence}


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
    #: Icon name from the client's icon set (``ui/enterprise/ActionIcon``).
    icon: str = ""
    #: Drawn large (icon above, name below) in its ribbon group.
    prominent: bool = False
    #: Other ways of doing an Agent action; the first is the default.
    variants: tuple[Variant, ...] = ()
    #: Facts about the selected object that must hold (``ACTION_CONDITIONS``).
    requires: tuple[str, ...] = ()
    #: Cannot be undone or interrupts running work: last in its group, confirmed first.
    danger: bool = False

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
        if self.icon and not _NAME.match(self.icon):
            raise ValueError(f"{self.ref}: icon must be a plain icon name")
        if len(set(self.requires)) != len(self.requires) or not all(_CONDITION.match(item) for item in self.requires):
            raise ValueError(f"{self.ref}: requires names distinct <object>.<fact> conditions")
        if self.requires and not self.target:
            raise ValueError(f"{self.ref}: only an action on a selected object has conditions")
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
        if self.danger:
            raise ValueError(f"{self.ref}: only a direct action uses danger; an Agent respects objective and owner consent")
        self._check_variants()

    def _check_variants(self) -> None:
        if not self.variants:
            return
        if not 2 <= len(self.variants) <= 7:
            raise ValueError(f"{self.ref}: an action has two to seven variants, or none")
        names = [variant.name for variant in self.variants]
        if len(set(names)) != len(names) or not all(_NAME.match(name) for name in names):
            raise ValueError(f"{self.ref}: variant names are distinct plain names")
        if self.variants[0].sentence != self.sentence:
            raise ValueError(f"{self.ref}: the first variant is the default and copies the action's sentence")
        for variant in self.variants:
            if not variant.title or not variant.hint:
                raise ValueError(f"{self.ref}: variant {variant.name} needs a title and a hint")
            if self.ref not in variant.sentence:
                raise ValueError(f"{self.ref}: variant {variant.name} must name the action it opens")
            if bool(self.target) != ("{target}" in variant.sentence):
                raise ValueError(f"{self.ref}: variant {variant.name} names {{target}} exactly when the action has one")

    def _check_direct(self) -> None:
        if self.command != f"{self.module}.{self.name}" or not _COMMAND.match(self.command):
            raise ValueError(f"{self.ref}: a direct action needs the command {self.module}.{self.name}")
        if self.uses:
            raise ValueError(f"{self.ref}: a direct action opens nothing over MCP, so it has no uses")
        # A direct action is never said to an Agent: its text must not send one to an OC action.
        if "OC 的" in self.sentence or "/" in self.sentence or "{target}" in self.sentence:
            raise ValueError(f"{self.ref}: a direct action has no sentence for an Agent")
        if self.variants:
            raise ValueError(f"{self.ref}: a direct action has no variants")

    def public(self) -> dict[str, object]:
        """What a client needs to render the button; never the procedure.

        The first six keys are the original contract and keep their meaning,
        so a client that knows only those still renders its buttons; the
        ribbon keys after ``order`` only decide how a button looks and when
        it applies.
        """
        return {"ref": self.ref, "module": self.module, "name": self.name,
                "title": self.title, "sentence": self.sentence, "target": self.target,
                "kind": self.kind, "group": self.group, "hint": self.hint,
                "command": self.command, "order": self.order,
                "icon": self.icon, "prominent": self.prominent,
                "variants": [variant.public() for variant in self.variants],
                "requires": list(self.requires), "danger": self.danger}


def _body(directory: Path, name: str) -> str:
    path = directory / "actions" / f"{name}.md"
    if not path.is_file():
        raise FileNotFoundError(f"missing action procedure: {path}")
    return _FRONTMATTER.sub("", path.read_text(encoding="utf-8")).strip()


#: The Tools that write Project Resources one call at a time. Only a procedure
#: that reaches one can make several such writes for one objective, so only it
#: carries the Operation protocol; every other action stays its own procedure.
_RESOURCE_WRITES = ("project/resource/write", "project/resource/append")


def writes_resources(action: Action, body: str) -> bool:
    """Whether the procedure itself writes Project Resources, by ``uses`` or by name."""
    return any(tool in action.uses or f"`{tool}`" in body for tool in _RESOURCE_WRITES)


def skills(actions: tuple[Action, ...], declared_in: str) -> list[Skill]:
    """The Skills of one module's Agent actions; direct actions produce none."""
    directory = Path(declared_in).resolve().parent
    result = []
    for action in actions:
        if action.kind != "agent":
            continue
        body = _body(directory, action.name)
        protocol = CHANGE_OPERATION_GUIDANCE + "\n\n" if writes_resources(action, body) else ""
        result.append(Skill(name=action.name, description=action.description,
                            instructions=ENTRY.format(ref=action.ref) + protocol + body,
                            uses=action.uses))
    return result


__all__ = ["Action", "ENTRY", "GROUPS", "KINDS", "TARGETS", "Variant", "skills", "writes_resources"]
