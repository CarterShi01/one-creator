"""Executable receipts for persistence-independent Account invariants."""

from oc_app.modules.account.domain.policies import (
    AccountPolicyError,
    status_change_error,
    validate_password,
    validate_role,
    validate_status,
    validate_user_id,
)


def _raises(callable_) -> None:
    try:
        callable_()
    except AccountPolicyError:
        return
    raise AssertionError("expected AccountPolicyError")


def main() -> int:
    assert validate_user_id("li-hua") == "li-hua"
    _raises(lambda: validate_user_id("Root"))
    _raises(lambda: validate_user_id("root"))
    assert validate_password("12345678") == "12345678"
    _raises(lambda: validate_password("short"))
    assert validate_role("owner") == "owner"
    assert validate_status("suspended") == "suspended"
    _raises(lambda: validate_role("admin"))
    _raises(lambda: validate_status("deleted"))

    only_owner = [{"id": "one", "role": "owner", "status": "active"}]
    assert status_change_error(only_owner, only_owner[0], "suspended") == "last_owner"
    two_owners = only_owner + [{"id": "two", "role": "owner", "status": "active"}]
    assert status_change_error(two_owners, only_owner[0], "suspended") is None
    assert status_change_error(only_owner, only_owner[0], "active") is None

    print("oc_app Account domain: identity and last-owner policies pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
