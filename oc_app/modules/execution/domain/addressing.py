"""Execution-facing validation of a WorkPlan board address."""


def parse_board(board: object) -> tuple[str, str]:
    project, separator, unit = str(board or "").partition("/")
    if not separator or not project or not unit:
        raise ValueError("board must be '<project>/<workitem-unit>'")
    return project, unit


__all__ = ["parse_board"]
