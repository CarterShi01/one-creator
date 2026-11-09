"""Validate private runtime configuration without printing secrets or changing Homes."""
import os
from pathlib import Path
import re
from urllib.parse import urlsplit

ROLES = ("conversation", "cron", "information", "team")


def validate(env):
    state = Path(env.get("HERMES_MOCK_STATE_ROOT", ""))
    if not state.is_absolute() or state.is_symlink() or ".." in state.parts:
        raise ValueError("independent absolute mock state root required")
    for parent in state.parents:
        if parent.is_symlink():
            raise ValueError("symlink state ancestor prohibited")
    legacy = env.get("OC_STORAGE_ROOT")
    if legacy:
        old = Path(legacy).resolve()
        if state.resolve().is_relative_to(old) or old.is_relative_to(state.resolve()):
            raise ValueError("mock state must be independent of OC storage")
    urls = ["HERMES_OC_BASE_URL", "HERMES_OC_MCP_URL", "HERMES_MODEL_BASE_URL", "HERMES_MOCK_ORIGIN"]
    for key in urls:
        parts=urlsplit(env.get(key, ""))
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.query or parts.fragment:
            raise ValueError("missing or invalid credential-free URL: " + key)
    if not env.get("HERMES_MODEL") or not env.get("HERMES_MODEL_API_KEY"):
        raise ValueError("explicit model name and key required")
    identities = []
    tokens = []
    for role in ROLES:
        prefix = "HERMES_"+role.upper()
        ident = env.get(prefix+"_PROVIDER_ID", "")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", ident):
            raise ValueError("registered per-role provider ID required: "+role)
        identities.append(ident)
        token=env.get(prefix+"_OC_TOKEN", "")
        if not token or not env.get(prefix+"_API_KEY"):
            raise ValueError("ordinary role identity and private API key required: "+role)
        tokens.append(token)
    if len(set(identities)) != len(ROLES) or len(set(tokens)) != len(ROLES):
        raise ValueError("independent provider registrations and OC identities required for every role")
    if len(env.get("HERMES_MOCK_PASSWORD", "")) < 24:
        raise ValueError("independent mock password must contain at least 24 characters")
    if len(env.get("HERMES_WEBUI_PASSWORD", "")) < 24:
        raise ValueError("independent upstream WebUI password required")
    ui=Path(env.get("HERMES_MOCK_UI_DIST", ""))
    if not ui.is_absolute() or not (ui/"index.html").is_file():
        raise ValueError("actual dist-mock-hermes artifact required")
    for role in ROLES:
        from hermes.mock.migrate import layout
        layout(state / role, role, "home" if role == "conversation" else "state")
        # Inspect preserved credentials before any container/config write.
        from hermes.mock_bootstrap import validate_home_environment
        home = state / role if role == "conversation" else state / role / "home"
        launch = {"OC_TOKEN": env["HERMES_" + role.upper() + "_OC_TOKEN"],
                  "HERMES_MODEL_API_KEY": env["HERMES_MODEL_API_KEY"],
                  "OC_MCP_URL": env["HERMES_OC_MCP_URL"],
                  "OC_APP_BASE_URL": env["HERMES_OC_BASE_URL"],
                  "OC_" + role.upper() + "_MODEL": env["HERMES_MODEL"],
                  "OC_" + role.upper() + "_MODEL_BASE_URL": env["HERMES_MODEL_BASE_URL"],
                  "API_SERVER_KEY" if role == "conversation" else "OC_" + role.upper() + "_HERMES_KEY":
                      env["HERMES_" + role.upper() + "_API_KEY"]}
        validate_home_environment(home, expected=launch)
    if not (state/"conversation-reporting").is_dir():
        raise ValueError("owner-prepared conversation-reporting directory required")
    for name in ("langbot", "rsshub-poller"):
        path = state / name
        if not path.is_dir() or path.is_symlink():
            raise ValueError("owner-migrated direct-dependency state required: " + name)
    if not env.get("LARK_APP_ID") or not env.get("LARK_APP_SECRET") or not env.get("LARK_NOTIFY_CHAT_ID"):
        raise ValueError("independent LangBot transport credentials required")
    return {"ok": True, "roles": list(ROLES), "secrets_printed": False,
            "direct_dependencies": ["langbot", "rsshub"],
            "native_home_changed": False, "provider_permissions": "requires public live verification"}
