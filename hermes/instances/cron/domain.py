"""Mock-private schedule errors; the API shape is not OC application code."""

class CronError(RuntimeError):
    code = "cron-error"


class CronInvalid(CronError):
    code = "cron-invalid"


class CronNotFound(CronError):
    code = "cron-not-found"


class CronAlreadyRunning(CronError):
    code = "cron-already-running"