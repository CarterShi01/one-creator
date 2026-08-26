"""Contexture Goal capability declaration."""

from contexture import Role

from .context_role import GoalContextRole
from .skills.review_attention import ReviewAttention
from .tools.commands import UpdateFocus, UpsertArea, UpsertGoal
from .tools.queries import DescribeGoalObjects, GetArea, GetGoal, ListAreas, ListGoals, ReadCurrentFocus


class GoalRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="goal",
            description="Declare attention through enduring areas, finite goals, and one current focus.",
            instructions="""Treat stored declarations as structured authority. Read before changing and pass the revision read
when updating an Area or Goal. An Area never ends and owns budget/standard; a Goal is finite and
belongs to one active Area. Budget and status are human-owned judgement fields and no Tool accepts them.
Enter the `context` child Role for long-lived summaries, decisions, evidence, or cross-project coordination.""",
            children=[GoalContextRole()],
            skills=[ReviewAttention()],
            tools=[ListAreas(), ListGoals(), GetArea(), GetGoal(), UpsertArea(), UpsertGoal(),
                   UpdateFocus(), ReadCurrentFocus(), DescribeGoalObjects()],
        )
