"""Contract checks for the narrow official Prefect control client."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

from automation.prefect_control import PrefectAttemptControl


FLOW = "00000000-0000-0000-0000-000000000001"
ATTEMPT = "pat_" + "a" * 32


class Client:
    def __init__(self, status: str = "ACCEPT") -> None:
        self.status = status
        self.calls: list[tuple] = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def set_flow_run_state(self, ref, state, force=False):
        self.calls.append(("state", str(ref), state, force))
        return SimpleNamespace(status=self.status)

    def resume_flow_run(self, ref):
        self.calls.append(("resume", str(ref)))
        return SimpleNamespace(status=self.status)


def check() -> None:
    client = Client()
    with patch("automation.prefect_control.get_client", return_value=client):
        control = PrefectAttemptControl()
        control.suspend(FLOW, ATTEMPT)
        control.resume(FLOW)
        control.cancel(FLOW, ATTEMPT)
    assert [call[0] for call in client.calls] == ["state", "resume", "state"]
    assert client.calls[0][2].type.value == "PAUSED" and client.calls[0][3] is True
    assert client.calls[2][2].type.value == "CANCELLED" and client.calls[2][3] is True

    rejected = Client("REJECT")
    with patch("automation.prefect_control.get_client", return_value=rejected):
        for operation in (
            lambda: PrefectAttemptControl().suspend(FLOW, ATTEMPT),
            lambda: PrefectAttemptControl().resume(FLOW),
            lambda: PrefectAttemptControl().cancel(FLOW, ATTEMPT),
        ):
            try:
                operation()
            except RuntimeError as error:
                assert "Prefect did not accept" in str(error)
            else:
                raise AssertionError("rejected Prefect transition was accepted")


def main() -> int:
    check()
    print("Prefect control: pause, resume, cancel acceptance contracts pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
