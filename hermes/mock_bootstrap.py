"""Private instance bootstrap, seeding only public config into fresh Homes."""
import os
from pathlib import Path
import runpy
import sys
import yaml
import subprocess


CONTEXTURE_SELECTIONS = {
    "cron": "team,work,project/resource/read",
    "information": "information,team,goal,project,work,notebook,memory",
    "notebook": "notebook",
    "team": "team",
}
CONTEXTURE_GATEWAY_TOOLS = [
    "contexture_discover",
    "contexture_inspect",
    "contexture_open",
    "contexture_invoke_read_only",
    "contexture_invoke",
]


def validate_home_environment(home, *, expected=None):
    """Read only: reject stale launch identities without ever rewriting credentials."""
    from dotenv import dotenv_values
    expected = os.environ if expected is None else expected
    for name in (".env", ".op.env"):
        path = Path(home) / name
        if path.exists():
            if not path.is_file() or path.is_symlink():
                raise RuntimeError("mock Home environment must be a regular file")
            values = dotenv_values(path, interpolate=False)
            for key, value in values.items():
                if key in expected and value != expected[key]:
                    raise RuntimeError("mock Home environment conflicts with private launch configuration")
    return ()


def guarded_home_environment(home):
    if os.environ.get("HERMES_MOCK_ISOLATED_ENV") == "1":
        return validate_home_environment(home)
    return None


def prepare(role, home):
    validate_home_environment(home)
    if os.environ.get("HERMES_MOCK_ISOLATED_ENV") == "1" and not (home / "config.yaml").is_file():
        raise RuntimeError("migrated mock Home config missing; refusing fresh configuration")
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    if role in CONTEXTURE_SELECTIONS:
        from hermes.reported import migrate_legacy_instance
        migrate_legacy_instance(
            home.parent / "receipts/provider-evidence.sqlite3",
            "hermes-mock", "resource", role,
        )
    path = home / "config.yaml"
    if not path.exists():
        template = Path(__file__).parent / "instances" / role / "config.example.yaml"
        path.write_bytes(template.read_bytes() if template.is_file() else
                         b'model: {}\nmcp_servers:\n  oc-app: {}\n')
        path.chmod(0o600)
    value = yaml.safe_load(path.read_text())
    # Explicit mock launch chooses the same model; never overwrite memory/jobs/sessions.
    value.setdefault("model", {}).update({"default": os.environ["OC_" + role.upper() + "_MODEL"],
                           "provider": "custom",
                           "base_url": os.environ["OC_" + role.upper() + "_MODEL_BASE_URL"],
                           "api_key": "${HERMES_MODEL_API_KEY}"})
    server = value.setdefault("mcp_servers", {}).setdefault("oc-app", {})
    server.update({"url": "${OC_MCP_URL}", "protocol": "stateless"})
    headers = server.setdefault("headers", {})
    headers.update({"Authorization": "Bearer ${OC_TOKEN}"})
    # Resource roles have a product-owned, least-privilege OC surface.  The
    # conversation Home is user-owned and intentionally retains its selected
    # public surface while only its endpoint and ordinary identity change.
    if role in CONTEXTURE_SELECTIONS:
        headers["Contexture-Select"] = CONTEXTURE_SELECTIONS[role]
        server.setdefault("tools", {}).update({
            "include": CONTEXTURE_GATEWAY_TOOLS,
            "resources": False,
            "prompts": False,
        })
    temporary = path.with_suffix(".mock.tmp")
    temporary.write_text(yaml.safe_dump(value, sort_keys=False))
    temporary.chmod(0o600)
    temporary.replace(path)


if __name__ == "__main__":
    role = sys.argv[1]
    if role not in {"conversation", "cron", "information", "notebook", "team"}:
        raise SystemExit("unsupported mock instance")
    prepare(role, Path(os.environ["HERMES_HOME"]))
    if role == "conversation":
        raise SystemExit(subprocess.call([sys.executable, "-c",
            "from hermes_cli.main import main; main()", "gateway", "run"]))
    else:
        runpy.run_module("hermes.instances." + role + ".service", run_name="__main__")
