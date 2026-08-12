"""brain-mcp · native/cron/cron_errors — typed errors for the cron domain.

Same shape as `domains/work/workitem_errors.py`: every error carries a stable `.code`, which
`intent/cockpit/cron_api.py` maps into `{"ok": false, "error": {"code", "message"}}`.

Why a code instead of just a message: the message is for humans to read and can change at any time;
the code is what the frontend branches on. Hanging a frontend `if` off the wording of a message would
turn a single word change into a silent regression.
"""


class CronError(Exception):
    """Base class for cron-domain errors. `code` is part of the contract; changing it means changing the contract."""

    code = "cron-error"


class CronNotFound(CronError):
    code = "cron-not-found"


class CronInvalid(CronError):
    """Invalid input (a bad shape for job_id / filename / schedule)."""

    code = "cron-invalid"


class CronAlreadyRunning(CronError):
    """This process is already running this job.

    This only reflects this process: a run started by the Hermes scheduler or the webui is invisible
    to this module.
    """

    code = "cron-already-running"
