"""The personal-assistant procedure: answer the person's own day-to-day questions."""

from pathlib import Path

from contexture import Skill

_TEXT = Path(__file__).with_name("personal_assistant.md")


class PersonalAssistant(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="personal-assistant",
            description=(
                "Answer the person's own day-to-day questions from the personal tools you are "
                "connected to; not Tasks."
            ),
            instructions=_TEXT.read_text(encoding="utf-8").strip(),
        )


__all__ = ["PersonalAssistant"]
