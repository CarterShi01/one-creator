#!/usr/bin/env python3
"""Offline tests for production selection and policy gates."""

from __future__ import annotations

from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ops.deploy import oc  # noqa: E402
from ops import generate_runtime  # noqa: E402


def main() -> int:
    base = oc.build_plan("core", [])
    assert [project.id for project in base.projects] == ["one-creator", "agentgateway"]
    assert base.projects[0].profiles == ("work-v1",)
    assert all("test" not in project.profiles for project in base.projects)

    content = oc.build_plan("core", ["content-ingress"])
    assert content.projects[0].profiles == ("work-v1", "langbot", "rsshub")
    assert len(content.projects[0].compose_files) == 3

    complete = oc.build_plan("core", ["all"])
    assert {project.id for project in complete.projects} == {
        "one-creator", "agentgateway", "derper", "happy", "windows-bridges"
    }
    assert "n8n" in complete.projects[0].profiles
    gateway = next(project for project in complete.projects if project.id == "agentgateway")
    assert gateway.profiles == ("l3",)
    assert set(complete.required_env) == {
        "OC_DERP_HOSTNAME", "OC_HAPPY_PUBLIC_URL", "OC_HAPPY_TAILSCALE_IP", "L3_HOST_IP"
    }
    assert "${OC_DERP_CERT_ROOT:-/etc/letsencrypt}" in complete.required_paths
    assert set(complete.source_ids) == {"hermes-agent", "hermes-webui", "omnigent", "contexture", "happy"}
    assert {probe["feature"] for probe in complete.functional_probes if probe.get("feature")} == {
        "n8n", "content-ingress", "happy-relay", "derper", "l3-bridges", "windows-bridges"
    }
    assert not oc._floating_images(complete)

    try:
        oc.build_plan("core", ["does-not-exist"])
    except oc.DeployError as error:
        assert "unknown features" in str(error)
    else:
        raise AssertionError("unknown feature was accepted")

    oc.preflight(base, ROOT / ".env", offline=True, require_sources=False)
    outputs = generate_runtime.compile_environment("core")
    assert all("/core/" in path or path.endswith("ops/compose/stack.yml") for path in outputs)
    secret_refs = next(content for path, content in outputs.items() if path.endswith("secret-refs.json"))
    assert '"OC_ACCOUNT_SESSION_SECRET"' in secret_refs
    print("Deployment plan selftest: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
