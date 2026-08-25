"""The Goal capability's judgement workflow for attention review."""

from contexture import Skill


class ReviewAttention(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="review-attention",
            description="Review horizons, unsupported goals, idle quota, and placeholder criteria without changing declarations.",
            instructions="""Assemble evidence first, then make the judgement yourself.

1. Call `list-areas`; active budgets must total 100.
2. Call `list-goals` and group goals by area.
3. Identify expired horizons, unsupported goals, idle quota, and TODO criteria.
4. Report the evidence and the smallest decision the founder must make.

Do not change budget or status. Those are human judgements and no Tool accepts them.""",
            uses=("goal/list-areas", "goal/list-goals"),
        )
