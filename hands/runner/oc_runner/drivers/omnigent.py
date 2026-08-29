"""Omnigent Session driver; Prefect remains the durable flow authority."""

from __future__ import annotations

import hashlib
import json
import re
import time

from ..driver import DriverUnavailable, worker_context_text
from ..models import DriverDescriptor, DriverHealth
from ..runlog import RunLog
from ..hands_client import (
    OmnigentSessionClient, RuntimeClientError, RuntimeGone, runtime_config,
)


_AGENT_SPEC_REVISION = re.compile(r"^omnigent-agent-spec/1:[0-9a-f]{64}$")
_BUNDLE_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_POLICY_REVISION = re.compile(r"^oc-tool-policy/1:[0-9a-f]{64}$")


def _attested_policy(value: object) -> bool:
    return (isinstance(value, dict) and value.get("version") == 1
            and value.get("filesystem") in {"read-only", "workspace-write"}
            and value.get("shell") is True
            and isinstance(value.get("network"), bool))


def _agent_version(runtime: dict) -> int:
    try:
        value = int(runtime.get("provider_agent_version"))
    except (TypeError, ValueError):
        return 0
    return value if value > 0 else 0


def _policy_revision(policy: object) -> str:
    if not isinstance(policy, dict):
        return ""
    try:
        raw = json.dumps(
            policy, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode()
    except (TypeError, ValueError):
        return ""
    return "oc-tool-policy/1:" + hashlib.sha256(raw).hexdigest()


def _prompt(card: dict, context: dict) -> str:
    policy = card.get("_tool_policy") if isinstance(card.get("_tool_policy"), dict) else {}
    base = """你是 OC Prefect Runner 通过 Omnigent 执行的一次 Card。

规则：
- 只做本 Card scope 内的事；workspace 与 Harness policy 由 Omnigent Host 强制执行。
- 不直接修改 Card 控制状态；完成/失败由 Prefect Runner 回写 OC。
- 需要批准或澄清时使用 Harness/Omnigent 原生 elicitation。
- 最终输出 result 与可交接 summary。

Card:
- id: {id}
- board: {board}
- run_id: {run_id}
- assignee: {assignee}
- title: {title}
- tool_policy: {policy}

Context:
{context}
""".format(
        id=card.get("id"), board=card.get("board"), run_id=card.get("run_id"),
        assignee=card.get("assignee"), title=card.get("title"),
        policy=policy.get("effective_digest") or "legacy-uncompiled",
        context=worker_context_text(context),
    )
    return base + str(card.get("_execution_orchestration_prompt") or "")


def _role_ref(value: object) -> str:
    text = str(value or "unknown").strip()
    return text if text.startswith("agent://") else "agent://" + text


def _workitem_ref(context: object) -> str:
    if not isinstance(context, dict):
        return ""
    pack = context.get("context") if isinstance(context.get("context"), dict) else {}
    subject = context.get("subject") if isinstance(context.get("subject"), dict) else {}
    value = str(pack.get("subject_ref") or subject.get("workitem_ref") or "").strip()
    return value if value.startswith("workitem://") else ""


def _pending(snapshot: dict) -> dict | None:
    rows = snapshot.get("pending_elicitations")
    if not isinstance(rows, list):
        return None
    return next((row for row in rows if isinstance(row, dict)), None)


def _elicitation(row: dict, session_ref: str, card: dict) -> dict:
    ref = str(row.get("elicitation_id") or row.get("id") or "")
    if not ref or len(ref) > 256:
        raise DriverUnavailable("runtime.elicitation.invalid_id")
    params = row.get("params") if isinstance(row.get("params"), dict) else {}
    mode = str(row.get("mode") or params.get("mode") or "binary")
    raw_options = params.get("options")
    options = list(raw_options[:50]) if isinstance(raw_options, list) else []
    return {
        "request_id": "omnigent:%s:%s" % (session_ref, ref),
        "kind": "input" if mode == "form" else "permission",
        "question": str(params.get("message") or row.get("message") or "Agent needs input")[:2000],
        "options": options, "tool_call": {},
        "source": "omnigent", "resume": {"provider_session_ref": session_ref,
                                             "elicitation_id": ref},
        "card": card.get("id"),
    }


def _assistant_text(items: list[dict]) -> str:
    for item in items:
        role = str(item.get("role") or (item.get("data") or {}).get("role") or "")
        if role != "assistant":
            continue
        content = item.get("content") or (item.get("data") or {}).get("content") or []
        if isinstance(content, str):
            return content.strip()
        if isinstance(content, list):
            values = [str(part.get("text") or part.get("output_text") or "")
                      for part in content if isinstance(part, dict)]
            text = "".join(values).strip()
            if text:
                return text
    return ""


class OmnigentDriver:
    def __init__(self, name: str, executor: str) -> None:
        self.descriptor = DriverDescriptor(
            name=name, executor=executor, protocol="omnigent",
            capabilities=frozenset({"snapshot", "elicitation", "resume", "interrupt"}),
        )

    def configured(self, cfg):
        from ..execution_orchestration import valid_config

        runtime = runtime_config(cfg)
        allow = {str(value) for value in runtime.get("projects") or []}
        common = (runtime.get("enabled") is True
                  and bool(str(runtime.get("server_url") or "").strip())
                  and bool(str(runtime.get("token_file") or runtime.get("auth_file") or "").strip())
                  and not (runtime.get("token_file") and runtime.get("auth_file"))
                  and bool(str(runtime.get("provider_host_ref") or "").strip())
                  and bool(str(runtime.get("provider_harness") or "").strip())
                  and bool(allow))
        if runtime.get("agent_mode") == "session-bundle":
            return common and valid_config(runtime)
        policy = runtime.get("agent_policy")
        agent_version = _agent_version(runtime)
        return (common
                and bool(str(runtime.get("provider_agent_ref") or "").strip())
                and agent_version > 0
                and _AGENT_SPEC_REVISION.fullmatch(
                    str(runtime.get("agent_spec_revision") or "")
                ) is not None
                and _BUNDLE_SHA256.fullmatch(
                    str(runtime.get("agent_bundle_sha256") or "")
                ) is not None
                and _POLICY_REVISION.fullmatch(
                    str(runtime.get("agent_policy_revision") or "")
                ) is not None
                and _attested_policy(policy)
                and runtime.get("agent_policy_revision") == _policy_revision(policy))

    def health(self, cfg):
        if not self.configured(cfg):
            return DriverHealth(
                False,
                "Omnigent lane requires enabled/server/credential/host/harness/project allow-list; "
                "registered-Agent mode also requires its pinned attestation",
            )
        runtime = runtime_config(cfg)
        try:
            client = OmnigentSessionClient(runtime_config(cfg))
            health = client.health()
            if runtime.get("agent_mode") == "session-bundle":
                placement = client.host_harness_health(
                    host_ref=str(runtime.get("provider_host_ref")),
                    harness_ref=str(runtime.get("provider_harness")),
                )
                placement["agent_mode"] = "session-bundle"
            else:
                placement = client.placement_health(
                    host_ref=str(runtime.get("provider_host_ref")),
                    harness_ref=str(runtime.get("provider_harness")),
                    agent_ref=str(runtime.get("provider_agent_ref")),
                    agent_version=_agent_version(runtime),
                )
            detail = {"server_status": health.get("status"), **placement}
        except (RuntimeClientError, ValueError) as error:
            return DriverHealth(False, "runtime.health:%s" % type(error).__name__)
        return DriverHealth(True, detail=detail)

    def run(self, card, context, cfg, app):
        from ..execution_orchestration import enabled as orchestration_enabled
        from ..execution_orchestration import run as run_orchestration

        runtime = runtime_config(cfg)
        if (orchestration_enabled(runtime)
                and not card.get("_execution_orchestration_stage")):
            return run_orchestration(card, context, cfg, app, self.run)
        session_bundle = runtime.get("agent_mode") == "session-bundle"
        project = str(card.get("project") or "")
        if project not in {str(value) for value in runtime.get("projects") or []}:
            raise DriverUnavailable("Project is outside OC_RUNNER_OMNIGENT_PROJECTS")
        receipt = card.get("_tool_policy") if isinstance(card.get("_tool_policy"), dict) else {}
        effective = receipt.get("effective") if isinstance(receipt.get("effective"), dict) else {}
        policy_ok = (
            receipt.get("enforcement") == "native"
            and effective.get("enforcement") == "native"
            and _attested_policy(effective.get("policy"))
            and effective.get("agent_policy_revision") == _policy_revision(effective.get("policy"))
        )
        if session_bundle:
            policy_ok = policy_ok and effective.get("kind") == "omnigent-session-agent-spec"
        else:
            policy_ok = (policy_ok
                         and effective.get("kind") == "omnigent-agent-spec"
                         and effective.get("agent_spec_revision") == runtime.get("agent_spec_revision")
                         and effective.get("agent_bundle_sha256") == runtime.get("agent_bundle_sha256")
                         and effective.get("agent_policy_revision") == runtime.get("agent_policy_revision")
                         and effective.get("provider_agent_version") == _agent_version(runtime)
                         and effective.get("policy") == runtime.get("agent_policy"))
        if not policy_ok:
            raise DriverUnavailable("runtime.policy.not_enforced")
        log = RunLog(
            (cfg.get("runlog") or {}).get("dir") or "~/.oc/runlogs",
            project=project, board=card.get("board"), card_id=card.get("id"),
            run_id=card.get("run_id"),
        )
        checkpoint = card.get("_checkpoint") if isinstance(card.get("_checkpoint"), dict) else {}
        handle = dict(checkpoint.get("external_handle") or {})
        binding_id = str(handle.get("binding_id") or "")
        session_ref = str(handle.get("provider_session_ref") or "")
        revision = int(handle.get("binding_revision") or 0)
        binding = None
        if not binding_id:
            create_args = {
                "runner_id": card.get("_runner_id"),
                "provider_agent_ref": None if session_bundle else runtime["provider_agent_ref"],
                "executor_kind": runtime["provider_harness"],
                "idempotency_key": "runtime:%s:%s:execute" % (card.get("run_id"), card.get("id")),
                "project_ref": "project://" + project,
                "card_ref": "card://%s/%s" % (card.get("board"), card.get("id")),
                "role_ref": _role_ref(card.get("assignee")),
                "title": str(card.get("title") or card.get("id"))[:200],
                "provider_host_ref": runtime["provider_host_ref"],
                "model_override": runtime.get("model_override") or None,
                "reasoning_effort": runtime.get("reasoning_effort") or None,
                "autonomy": "autonomous",
                "policy_revision": effective.get("agent_policy_revision"),
            }
            if session_bundle:
                workitem_ref = _workitem_ref(context)
                if not workitem_ref:
                    raise DriverUnavailable("runtime.context.workitem_ref_missing")
                create_args["workitem_ref"] = workitem_ref
                create_args["filesystem_ceiling"] = effective["policy"]["filesystem"]
            else:
                create_args.update({
                    "workspace": card.get("workdir"),
                    "initial_message": _prompt(card, context),
                    "agent_spec_revision": runtime.get("agent_spec_revision") or None,
                })
            created = app.call("hands/create-managed-session", create_args)
            if created.get("state") != "bound":
                raise DriverUnavailable("runtime.create.%s" % created.get("state", "unknown"))
            binding = created["binding"]
            binding_id = str(binding["binding_id"])
            session_ref = str(binding["provider_session_ref"])
            revision = int(binding["revision"])
            log.append("runtime.session_bound", {
                "binding_id": binding_id, "provider_session_ref": session_ref,
            })
        attestation = binding if isinstance(binding, dict) else handle
        handle.update({
            "binding_id": binding_id, "provider_session_ref": session_ref,
            "binding_revision": revision, "provider": "omnigent",
            "workspace": card.get("workdir"), "tool_policy": card.get("_tool_policy"),
        })
        if session_bundle:
            for key in (
                "provider_agent_ref", "provider_agent_version", "agent_bundle_sha256",
                "agent_spec_revision", "policy_revision",
            ):
                if attestation.get(key) is not None:
                    handle[key] = attestation[key]
        writer = card.get("_checkpoint_fn")
        if session_bundle and not callable(writer):
            raise DriverUnavailable("runtime.checkpoint.required")
        if callable(writer):
            writer("running", external_handle=handle,
                   pending_request_id=checkpoint.get("pending_request_id"))

        client = OmnigentSessionClient(runtime)
        try:
            agent_ref = (
                str(handle.get("provider_agent_ref") or "")
                if session_bundle else str(runtime["provider_agent_ref"])
            )
            agent_version = (
                int(handle.get("provider_agent_version") or 0)
                if session_bundle else _agent_version(runtime)
            )
            bundle_sha256 = (
                str(handle.get("agent_bundle_sha256") or "")
                if session_bundle else str(runtime["agent_bundle_sha256"])
            )
            spec_revision = (
                str(handle.get("agent_spec_revision") or "")
                if session_bundle else str(runtime["agent_spec_revision"])
            )
            policy_revision = (
                str(handle.get("policy_revision") or "")
                if session_bundle else str(runtime["agent_policy_revision"])
            )
            if (not agent_ref or agent_version < 1
                    or _BUNDLE_SHA256.fullmatch(bundle_sha256) is None
                    or _AGENT_SPEC_REVISION.fullmatch(spec_revision) is None
                    or _POLICY_REVISION.fullmatch(policy_revision) is None
                    or policy_revision != effective.get("agent_policy_revision")):
                raise ValueError("managed Session binding has no valid Agent attestation")
            client.bound_agent_health(
                session_ref,
                agent_ref=agent_ref,
                harness_ref=str(runtime["provider_harness"]),
                agent_version=agent_version,
                agent_bundle_sha256=bundle_sha256,
                agent_spec_revision=spec_revision,
                agent_policy_revision=policy_revision,
                agent_policy=dict(effective["policy"]),
            )
        except (RuntimeClientError, ValueError):
            app.call("hands/interrupt-managed-session", {
                "runner_id": card.get("_runner_id"), "binding_id": binding_id,
                "expected_revision": revision,
            })
            return {
                "sig": "failed", "reason": "runtime.session.agent_attestation_failed",
                "binding_id": binding_id, "provider_session_ref": session_ref,
                "runlog": log.path,
            }
        if session_bundle:
            try:
                launched = client.ensure_runner(
                    session_ref, host_ref=str(runtime["provider_host_ref"]),
                    workspace=str(card.get("workdir") or ""),
                )
            except (RuntimeClientError, ValueError):
                return {
                    "sig": "failed", "reason": "runtime.session.runner_launch_failed",
                    "binding_id": binding_id, "provider_session_ref": session_ref,
                    "runlog": log.path,
                }
            handle["provider_runner_ref"] = launched["runner_id"]
            if callable(writer):
                writer("running", external_handle=handle,
                       pending_request_id=checkpoint.get("pending_request_id"))

            prompt = _prompt(card, context)
            prompt_sha256 = hashlib.sha256(prompt.encode()).hexdigest()
            prior_sha256 = str(handle.get("initial_message_sha256") or "")
            if prior_sha256 and prior_sha256 != prompt_sha256:
                return {
                    "sig": "failed", "reason": "runtime.initial_message.context_drift",
                    "binding_id": binding_id, "provider_session_ref": session_ref,
                    "runlog": log.path,
                }
            dispatch_state = str(handle.get("initial_message_state") or "")
            if dispatch_state != "committed":
                may_send = dispatch_state != "dispatching"
                if may_send:
                    handle.update({
                        "initial_message_state": "dispatching",
                        "initial_message_sha256": prompt_sha256,
                    })
                    writer("running", external_handle=handle,
                           pending_request_id=checkpoint.get("pending_request_id"))
                try:
                    message_receipt = client.ensure_initial_message(
                        session_ref, prompt, may_send=may_send,
                    )
                except (RuntimeClientError, ValueError):
                    return {
                        "sig": "blocked", "reason": "runtime.initial_message.outcome_unknown",
                        "binding_id": binding_id, "provider_session_ref": session_ref,
                        "runlog": log.path,
                    }
                handle.update({
                    "initial_message_state": "committed",
                    "initial_message_sha256": message_receipt["message_sha256"],
                })
                writer("running", external_handle=handle,
                       pending_request_id=checkpoint.get("pending_request_id"))
        answer = checkpoint.get("pending_answer")
        pending_id = str(checkpoint.get("pending_request_id") or "")
        if isinstance(answer, dict) and pending_id.startswith("omnigent:%s:" % session_ref):
            if str(answer.get("request_id") or "") != pending_id:
                return {"sig": "failed", "reason": "runtime.hitl.answer_request_mismatch",
                        "binding_id": binding_id, "provider_session_ref": session_ref,
                        "runlog": log.path}
            elicitation_ref = pending_id.rsplit(":", 1)[-1]
            option_kind = str(answer.get("option_kind") or "")
            if option_kind == "session_gone":
                return {"sig": "failed", "reason": "runtime.session.gone",
                        "binding_id": binding_id, "provider_session_ref": session_ref,
                        "runlog": log.path}
            if option_kind != "resolved_external":
                denied = {"reject_once", "reject_always", "deny", "decline", "cancel"}
                allowed = {"allow_once", "allow_always", "accept", "approve"}
                text_answer = str(answer.get("text") or "").strip()
                if option_kind not in denied | allowed and not (
                        str(answer.get("kind") or "input") == "input" and text_answer):
                    return {"sig": "failed", "reason": "runtime.hitl.answer_invalid",
                            "binding_id": binding_id, "provider_session_ref": session_ref,
                            "runlog": log.path}
                client.resolve_elicitation(
                    session_ref, elicitation_ref, accepted=option_kind not in denied,
                    content={"answer": text_answer} if text_answer else None,
                )
            if callable(writer):
                writer("running", external_handle=handle, pending_request_id=None)

        started = time.monotonic()
        interval = max(0.2, min(float(runtime.get("observe_seconds") or 2), 30.0))
        maximum = max(30.0, min(float(runtime.get("max_run_seconds") or 3600), 86_400.0))
        stream_wait = max(1.0, min(float(runtime.get("stream_wait_seconds") or 20), 60.0))
        saw_working = False
        while True:
            if time.monotonic() - started > maximum:
                app.call("hands/interrupt-managed-session", {
                    "runner_id": card.get("_runner_id"), "binding_id": binding_id,
                    "expected_revision": revision,
                })
                return {"sig": "blocked", "reason": "runner.timeout: Omnigent Session exceeded limit",
                        "binding_id": binding_id, "provider_session_ref": session_ref,
                        "runlog": log.path}
            try:
                snapshot = client.snapshot(session_ref)
            except RuntimeGone:
                return {"sig": "failed", "reason": "runtime.session.gone",
                        "binding_id": binding_id, "provider_session_ref": session_ref,
                        "runlog": log.path}
            pending = _pending(snapshot)
            actual_host = str(snapshot.get("host_id") or "")
            actual_harness = str(snapshot.get("harness") or "")
            if actual_host and actual_host != str(runtime["provider_host_ref"]):
                return {"sig": "failed", "reason": "runtime.placement.host_mismatch",
                        "binding_id": binding_id, "provider_session_ref": session_ref,
                        "runlog": log.path}
            if actual_harness and actual_harness != str(runtime["provider_harness"]):
                return {"sig": "failed", "reason": "runtime.placement.harness_mismatch",
                        "binding_id": binding_id, "provider_session_ref": session_ref,
                        "runlog": log.path}
            if pending:
                request = _elicitation(pending, session_ref, card)
                if callable(writer):
                    writer("waiting_human", external_handle=handle,
                           pending_request_id=request["request_id"])
                return {"sig": "blocked", "reason": "runtime.elicitation",
                        "hitl_request": request, "binding_id": binding_id,
                        "provider_session_ref": session_ref, "runlog": log.path}
            status = str(snapshot.get("status") or "unknown").lower()
            saw_working = saw_working or status in {"running", "waiting", "queued", "starting"}
            if status in {"failed", "cancelled", "canceled", "error"}:
                return {"sig": "failed", "reason": "Omnigent Session %s" % status,
                        "binding_id": binding_id, "provider_session_ref": session_ref,
                        "runlog": log.path}
            if status == "idle":
                text = _assistant_text(client.items(session_ref))
                if text:
                    if callable(writer):
                        writer("terminal", external_handle=handle)
                    return {"sig": "done", "result": text.splitlines()[-1][:500],
                            "summary": text[-4000:], "binding_id": binding_id,
                            "provider_session_ref": session_ref, "runlog": log.path}
                if saw_working:
                    return {"sig": "failed", "reason": "runtime.idle_without_assistant_result",
                            "binding_id": binding_id, "provider_session_ref": session_ref,
                            "runlog": log.path}
            # The stream is live-tail only.  It wakes this loop, while the
            # snapshot at the top of the next iteration remains authoritative
            # across disconnects and races.  JSON-only test transports and
            # older servers return None and retain bounded polling behavior.
            signal = client.wait_for_signal(session_ref, timeout_seconds=stream_wait)
            if signal is None:
                time.sleep(interval)
