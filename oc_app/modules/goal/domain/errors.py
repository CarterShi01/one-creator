"""Goal business and optimistic-concurrency failures."""


class GoalDomainError(ValueError):
    """A Goal operation violates a business contract."""


class NotFoundError(GoalDomainError):
    """A requested Goal declaration does not exist."""


class ConflictError(GoalDomainError):
    """A compare-and-set expectation does not match current truth."""


__all__ = ["ConflictError", "GoalDomainError", "NotFoundError"]
