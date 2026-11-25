"""An Agent's session records and self-description, from the Agent's write to the page's read.

The Agent writes over MCP with its own credential; the person reads the same
records over the human HTTP routes. Both ends run through the real composition.
"""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from contexture import Principal, current_principal
from contexture.core.model.system_api import SystemAPI
from contexture.core.principal import bound
from contexture.server.application import compile_parts

from oc_app.capabilities.agent import AgentRole
from oc_app.http_api.application import build_module_route_api
from oc_app.modules.account.adapters import users
from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.domain import Project
from oc_app.modules.agent.domain import MAX_UPLOAD_BYTES, agent_key
from oc_app.tests.account_sql_fixture import account_store, bind
from oc_app.tests.content_fixture import content_fixture

NOW = "2026-11-22T08:00:00+00:00"
CLAUDE = Principal(subject="alice", client_id="oauth-client-claude",
                   claims={"credential_kind": "oauth_mcp", "hand": "Claude Code"})
CODEX = Principal(subject="alice", client_id="oauth-client-codex",
                  claims={"credential_kind": "oauth_mcp", "hand": "Codex"})
SCANNER = Principal(subject="alice", client_id="oauth-client-scanner",
                    claims={"credential_kind": "oauth_mcp", "hand": "Session Scout"})
PERSON = Principal(subject="alice", claims={"credential_kind": "account_session"})
OWNER = Principal(subject="alice", scopes=frozenset({"oc:founder"}),
                  claims={"credential_kind": "account_session", "founder": True})


async def call(api, ref, arguments):
    """Invoke as the principal the test bound, the way an MCP request carries it."""
    return await api.invoke(ref, arguments, principal=current_principal())


async def read(api, ref, arguments):
    return await api.invoke_read_only(ref, arguments, principal=current_principal())


class Auth:
    async def __call__(self, request):
        return PERSON if request.headers.get("authorization") == "Bearer human" else None


async def http(app, target: str) -> tuple[int, dict]:
    path, _, query = target.partition("?")
    sent: list[dict] = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    handled = await app.try_handle({
        "type": "http", "method": "GET", "path": path, "query_string": query.encode(),
        "headers": [(b"authorization", b"Bearer human")],
    }, receive, send)
    assert handled, target
    body = b"".join(message.get("body", b"") for message in sent if message["type"] == "http.response.body")
    return sent[0]["status"], json.loads(body)


async def check() -> None:
    with (tempfile.TemporaryDirectory(prefix="oc-agent-records-") as directory,
          content_fixture(directory) as content):
        path = Path(directory) / "object.db"
        store = account_store(path)
        with bind(store):
            users.ensure_owner("alice")
        ObjectDbProjectRepository(factory=store.factory).put(Project.model_validate({
            "slug": "apollo", "title": "Apollo", "tags": [], "description": "Apollo.",
            "owner_ref": "principal://alice", "revision": 1, "created_at": NOW, "updated_at": NOW,
        }), expected_revision=None)
        environment = {**content.environment, "OC_RUNTIME_PROFILE": "personal",
                       "OC_ACCOUNT_SESSION_SECRET": "agent-records-session-secret-32b",
                       "OC_MESSAGE_RECIPIENT_REF": "principal://alice"}
        with patch.dict(os.environ, environment, clear=False), bind(store):
            from oc_app.bootstrap.services import ApplicationServices

            services = ApplicationServices(goal_db_path=path, storage_root=directory,
                                           principal="alice", founder=True)
            changes = []
            services.resource_changes.observe(changes.append)
            compiled = compile_parts(name="agent-records", roots=(AgentRole,),
                                     channels=services)
            api = SystemAPI(compiled.disclosure)
            web = build_module_route_api(services, Auth())
            claude_key = agent_key(CLAUDE.client_id)

            # -- scan is discovery; each chosen Session becomes its own reviewed plan --
            with bound(SCANNER):
                scanned = await call(api, "agent/report-session-scan", {
                    "project": "apollo", "period": "最近 7 天",
                    "sessions": [
                        {"source_key": "provider-native-session-17", "title": "发布复盘",
                         "summary": "整理了发布风险", "session_at": "2026-11-20T08:00:00Z"},
                        {"source_key": "provider-native-session-18", "title": "候选想法",
                         "summary": "还没有决定是否保留", "session_at": "2026-11-19T08:00:00Z"},
                    ],
                })
                assert scanned["count"] == 2
                assert {row["status"] for row in scanned["sessions"]} == {"discovered"}
                assert "provider-native-session" not in json.dumps(scanned, ensure_ascii=False)
                for broken, said in (
                    ({"period": "今天", "sessions": [
                        {"source_key": "bad-extra", "title": "x", "summary": "x",
                         "session_at": NOW, "transcript": "must not cross the boundary"}]},
                     "unsupported fields"),
                    ({"period": "今天", "sessions": [
                        {"source_key": f"too-many-{index}", "title": "x", "summary": "x",
                         "session_at": NOW} for index in range(21)]}, "at most 20"),
                ):
                    try:
                        await call(api, "agent/report-session-scan", broken)
                    except Exception as error:
                        assert said in str(error.__cause__ or error), error
                    else:
                        raise AssertionError(f"accepted unsafe scan payload: {said}")
                chosen = scanned["sessions"][0]
                prepared = await call(api, "agent/prepare-session-archive", {
                    "run_ref": chosen["session_ref"],
                    "target_policy": {"project_ref": "project://apollo"},
                    "upload": {"content": "风险：发布前要核对迁移和回滚。"},
                })
                assert prepared["session"]["status"] == "pending"
                assert prepared["session"]["scanned_at"] == scanned["scanned_at"]
                # Repeating a scan refreshes metadata, but cannot roll the
                # independently prepared archive back to discovery.
                rescanned = await call(api, "agent/report-session-scan", {
                    "project": "apollo", "period": "最近 7 天",
                    "sessions": [{"source_key": "provider-native-session-17",
                                  "title": "发布复盘（更新）", "summary": "补充了回滚风险",
                                  "session_at": "2026-11-20T08:00:00Z"}],
                })
                assert rescanned["sessions"][0]["session_ref"] == chosen["session_ref"]
                assert rescanned["sessions"][0]["status"] == "pending"
                await call(api, "agent/decide-session", {
                    "run_ref": prepared["run_ref"], "plan_digest": prepared["plan_digest"],
                    "decision": "dismiss",
                })
                empty = await call(api, "agent/report-session-scan", {
                    "project": "apollo", "period": "今天", "sessions": [],
                })
                assert empty["count"] == 0
                scan_page = await read(api, "agent/list-sessions", {})
                assert scan_page["last_scan_at"] and scan_page["count"] == 2
                assert {row["status"] for row in scan_page["sessions"]} == {
                    "discovered", "not_archived"}
            with bound(CODEX):
                try:
                    await call(api, "agent/prepare-session-archive", {
                        "run_ref": chosen["session_ref"], "upload": {"content": "not mine"},
                    })
                except Exception as error:
                    assert "only be prepared" in str(error.__cause__ or error), error
                else:
                    raise AssertionError("another Agent prepared a scanned Session")
            with store.factory.read() as connection:
                scan_docs = " ".join(row[0] for row in connection.execute(
                    "SELECT doc FROM reconcile_run WHERE doc LIKE '%session-scan%'"))
            assert "provider-native-session" not in scan_docs

            # -- sessions: the Agent uploads a summary, the person archives it --------
            with bound(CLAUDE):
                too_big = "x" * (MAX_UPLOAD_BYTES + 1)
                try:
                    await call(api, "agent/submit-session", {
                        "idempotency_key": "too-big", "selector": {"kind": "upload"},
                        "upload": {"name": "whole transcript", "content": too_big},
                    })
                except Exception as error:
                    assert "never a full transcript" in str(error.__cause__ or error), error
                else:
                    raise AssertionError("a transcript-sized upload must be refused")
                planned = await call(api, "agent/submit-session", {
                    "idempotency_key": "session-1", "selector": {"kind": "upload"},
                    "target_policy": {"project_ref": "project://apollo"},
                    "upload": {"name": "定价讨论", "summary": "定下了三档定价\n和试用期",
                               "session_at": "2026-11-21T09:30:00Z",
                               "content": "决定：三档定价，试用 14 天。"},
                })
                assert planned["session"]["status"] == "pending"
                assert planned["session"]["status_label"] == "待你批准"
                own = await read(api, "agent/list-sessions", {})
                assert own["client_id"] == CLAUDE.client_id and own["agent_key"] == claude_key, own
                [session] = own["sessions"]
                assert session["title"] == "定价讨论" and session["summary"] == "定下了三档定价 和试用期"
                assert session["session_at"] == "2026-11-21T09:30:00Z" and session["project"] == "apollo"
                assert session["agent"]["label"] == "Claude Code"
                assert [(row["kind"], row["state"]) for row in session["outputs"]] == [("page", "planned")]
            with bound(CODEX):
                dismissed = await call(api, "agent/submit-session", {
                    "idempotency_key": "session-2", "selector": {"kind": "upload"},
                    "target_policy": {"project_ref": "project://apollo"},
                    "upload": {"name": "闲聊", "summary": "没什么要留的", "content": "随便聊聊"},
                })
                await call(api, "agent/decide-session", {
                    "run_ref": dismissed["run_ref"], "plan_digest": dismissed["plan_digest"],
                    "decision": "dismiss",
                })
                assert [row["title"] for row in (await read(api, 
                    "agent/list-sessions", {}))["sessions"]] == ["闲聊"]

            changes.clear()
            with bound(PERSON):
                await services.reconciliation_api.decide(
                    run_ref=planned["run_ref"], plan_digest=planned["plan_digest"],
                    decision="approve_exact")
            # A run's changes refresh its Agent's page (05-F6: never the work domain).
            assert {(row.resource, row.resource_id) for row in changes if row.resource == "agent"} == {
                ("agent", f"agent://{claude_key}")}
            assert [row.scope["event"] for row in changes if row.resource == "agent"].count(
                "session-archived") == 1
            assert not any(row.resource == "work" for row in changes)
            # One Agent's sessions are read by Agent in the repository (TA-N11).
            newest = services.reconciliation_api.repository.list_runs("principal://alice", 1)
            claude_only = services.reconciliation_api.repository.list_runs(
                "principal://alice", 1, client_id=CLAUDE.client_id)
            assert newest[0].run_ref == planned["run_ref"]  # approving made it the newest
            assert [run.run_ref for run in services.reconciliation_api.repository.list_runs(
                "principal://alice", 1, client_id=CODEX.client_id)] == [dismissed["run_ref"]]
            assert [run.run_ref for run in claude_only] == [planned["run_ref"]]

            status, page = await http(web, f"/v1/reconciliation/sessions?client_id={CLAUDE.client_id}")
            assert status == 200, page
            [archived] = page["sessions"]
            assert archived["status"] == "archived" and archived["status_label"] == "已归档"
            assert [row["state"] for row in archived["outputs"]] == ["written"]
            assert archived["outputs"][0]["ref"].startswith("project://apollo/context/resources/")
            status, everyone = await http(web, "/v1/reconciliation/sessions")
            assert status == 200 and {row["status_label"] for row in everyone["sessions"]} == {
                "待归档", "已归档", "不归档"}
            with store.factory.read() as connection:
                docs = " ".join(row[0] for row in connection.execute("SELECT doc FROM reconcile_run"))
            assert "三档定价，试用 14 天" not in docs, "the upload itself is never stored"

            # -- a live conversation: the Agent wrote with the owner Tools, then records it --
            changes.clear()
            with bound(CODEX):
                recorded = await call(api, "agent/record-session", {
                    "session_key": "codex-live-1", "name": "官网改版讨论",
                    "summary": "定了首页结构，\n拆出三个任务", "project": "apollo",
                    "session_at": "2026-11-22T07:00:00Z",
                    "outputs": [{"kind": "page", "ref": "project://apollo/context/resources/decisions.md",
                                 "title": "决定记录"}],
                })
                assert recorded["added_outputs"] == 1 and recorded["session"]["status"] == "archived"
                assert recorded["session"]["summary"] == "定了首页结构， 拆出三个任务"
                # A second action in the same conversation adds to the same record.
                again = await call(api, "agent/record-session", {
                    "session_key": "codex-live-1", "name": "",
                    "outputs": [{"kind": "task", "ref": "T-12", "title": "改首页"},
                                {"kind": "team_draft", "ref": "draft-7", "title": "改版检查清单"},
                                {"kind": "page", "ref": "project://apollo/context/resources/decisions.md"}],
                })
                assert again["session_ref"] == recorded["session_ref"] and again["added_outputs"] == 2
                live = (await read(api, "agent/list-sessions", {}))["sessions"][0]
                assert live["title"] == "官网改版讨论" and live["project"] == "apollo", live
                assert live["session_at"] == "2026-11-22T07:00:00Z" and live["agent"]["label"] == "Codex"
                assert [(row["kind"], row["title"], row["state"]) for row in live["outputs"]] == [
                    ("page", "决定记录", "written"), ("task", "改首页", "written"),
                    ("team_draft", "改版检查清单", "written")], live["outputs"]
                assert live["allowed_decisions"] == [] and live["plan_digest"] is None
                for broken, said in (
                    ({"session_key": "codex-live-2", "name": ""}, "name is required"),
                    ({"session_key": "codex-live-1", "name": "x", "summary": "长" * 281}, "one line"),
                    ({"session_key": "codex-live-1", "name": "x",
                      "outputs": [{"kind": "transcript", "ref": "x"}]}, "kind"),
                    ({"session_key": "session-2", "name": "x"}, "submitted for review"),
                ):
                    try:
                        await call(api, "agent/record-session", broken)
                    except Exception as error:
                        assert said in str(error.__cause__ or error), (broken, error)
                    else:
                        raise AssertionError(f"accepted {broken}")
            # Recording refreshes the Agent's page; it writes to no other module and tells no one.
            assert {(row.resource, row.scope["event"]) for row in changes} == {("agent", "session")}, changes
            assert {row.resource_id for row in changes} == {f"agent://{agent_key(CODEX.client_id)}"}
            status, page = await http(web, f"/v1/agent/sessions?client_id={CODEX.client_id}")
            assert status == 200 and [row["title"] for row in page["sessions"]] == ["官网改版讨论", "闲聊"]
            assert (await http(web, f"/v1/agent/session?run_ref={recorded['session_ref']}"))[0] == 200

            # -- self-description: the Agent writes its own page, the person reads it --
            with bound(PERSON):
                try:
                    services.agent_self_api.write(skills="- x", connections="- y")
                except PermissionError:
                    pass
                else:
                    raise AssertionError("only an Agent writes its own self-description")
            changes.clear()
            with bound(CLAUDE):
                empty = await read(api, "agent/read-self-description", {})
                assert empty["exists"] is False and empty["agent_key"] == claude_key
                written = await call(api, "agent/write-self-description", {
                    "skills": "- 写代码\n- 审查改动", "connections": "- GitHub（api_key=abcdefgh12345678）",
                })
                assert written["exists"] and written["path"] == f"agents/{claude_key}/self.md"
                assert "abcdefgh12345678" not in written["text"]
                try:
                    await call(api, "agent/write-self-description", {
                        "skills": "- 写代码", "connections": "- GitHub", "expected_etag": "0" * 64})
                except Exception as error:
                    assert "changed" in str(error.__cause__ or error), error
                else:
                    raise AssertionError("a stale etag must not overwrite the page")
                await call(api, "agent/write-self-description", {
                    "skills": "- 写代码\n- 审查改动\n- 写测试", "connections": "- GitHub",
                    "expected_etag": written["etag"]})
            assert [row.resource_id for row in changes if row.resource == "agent"] == [
                f"agent://{claude_key}", f"agent://{claude_key}"]
            on_disk = content.store.read(f"content/agents/{claude_key}/self.md")["data"].decode()
            assert "## 会什么" in on_disk and "## 连着什么" in on_disk and "写测试" in on_disk
            status, mine = await http(web, f"/v1/agent/self?client_id={CLAUDE.client_id}")
            assert status == 200 and mine["skills"] == "- 写代码\n- 审查改动\n- 写测试"
            assert mine["connections"] == "- GitHub" and mine["modified_at"]
            status, other = await http(web, f"/v1/agent/self?client_id={CODEX.client_id}")
            assert status == 200 and other["exists"] is False
            status, _ = await http(web, "/v1/agent/self")
            assert status == 422, "a person names the Agent whose page to read"
            # R1-2: the page is a space file in agents/, with its versions in the history.
            with bound(OWNER):
                top = [row["name"] for row in services.space_api.tree("")["entries"]]
                assert "agents" in top, top
                listed = services.space_api.tree(f"agents/{claude_key}")["entries"]
                assert [row["name"] for row in listed] == ["self.md"], listed
                assert "写测试" in services.space_api.file(f"agents/{claude_key}/self.md")["text"]
                versions = services.space_api.history_entries(f"agents/{claude_key}")["entries"]
                assert [row["op"] for row in versions] == ["write", "write"], versions
                assert versions[0]["actor"] == "Claude Code"
                first = services.space_api.version(versions[-1]["id"])
                assert "写测试" not in first["text"] and "审查改动" in first["text"]

            # Both Agent writes leave one durable notice for their person.
            notices = [row["message"] for row in services.message_api.list_messages()["messages"]
                       if row["message"]["message_type"] == "agent.change"]
            assert [row["subject_refs"] for row in notices] == [[f"agent://{claude_key}"]], services.message_api.list_messages()
            modules = services.automation_api.attention()["modules"]
            # The notice lands on the Agent page's dot, not on 自动化.
            assert sum(modules["agent"].values()) == 1 and not sum(modules["automation"].values()), modules


async def check_stream_visibility() -> None:
    """/v1/changes carries an Agent change to whoever can read that Agent's records."""
    from oc_app.http_api.changes import ChangeStreamHttpApplication
    from oc_app.platform.resource_changes import ChangePublisher, ResourceChange

    stream = ChangeStreamHttpApplication(Auth(), ChangePublisher())
    reads = []

    async def read(token, path, query=None):
        reads.append((path, query))
        return (200, {}) if path.startswith("/v1/reconciliation/") else (403, {})

    stream._read = read
    archived = ResourceChange("agent", "agent://connection-abc", 1, {
        "read_path": "/v1/reconciliation/sessions", "query": {"client_id": "c"}, "aggregate": True})
    assert await stream._visible(archived, "token", "principal://alice")
    assert reads == [("/v1/reconciliation/sessions", {"client_id": "c"})]
    self_page = ResourceChange("agent", "agent://connection-abc", 2, {
        "read_path": "/v1/agent/self", "query": {"client_id": "c"}, "aggregate": True})
    assert not await stream._visible(self_page, "token", "principal://alice")
    foreign = ResourceChange("agent", "agent://connection-abc", 3, {
        "read_path": "/v1/account/me", "aggregate": True})
    assert not await stream._visible(foreign, "token", "principal://alice")


#: Each /v1/agent/* route and the /v1/reconciliation/* path it replaces.
AGENT_PATHS = {
    "overview": ("/v1/agent/overview", "/v1/reconciliation/overview"),
    "session": ("/v1/agent/session", "/v1/reconciliation/run"),
    "sessions": ("/v1/agent/sessions", "/v1/reconciliation/sessions"),
    "request": ("/v1/agent/sessions", "/v1/reconciliation/request"),
    "decision": ("/v1/agent/session/decision", "/v1/reconciliation/decision"),
    "resume": ("/v1/agent/session/resume", "/v1/reconciliation/resume"),
}


async def send(app, method: str, target: str, body: dict | None = None) -> tuple[int, dict]:
    path, _, query = target.partition("?")
    sent: list[dict] = []
    payload = json.dumps(body or {}).encode()

    async def receive():
        return {"type": "http.request", "body": payload, "more_body": False}

    async def respond(message):
        sent.append(message)

    handled = await app.try_handle({
        "type": "http", "method": method, "path": path, "query_string": query.encode(),
        "headers": [(b"authorization", b"Bearer human")],
    }, receive, respond)
    assert handled, target
    data = b"".join(message.get("body", b"") for message in sent if message["type"] == "http.response.body")
    return sent[0]["status"], json.loads(data)


async def _session_walk(which: int) -> list[tuple[str, int, dict]]:
    """One person's session lifecycle over HTTP, on path set ``which`` (0 new, 1 old).

    Ids and clock are fixed so two walks on fresh stores are comparable byte for byte.
    """
    paths = {name: pair[which] for name, pair in AGENT_PATHS.items()}
    counter = iter(range(1, 1000))
    with (tempfile.TemporaryDirectory(prefix="oc-agent-paths-") as directory,
          content_fixture(directory) as content,
          patch("uuid.uuid4", lambda: __import__("uuid").UUID(int=next(counter)))):
        path = Path(directory) / "object.db"
        store = account_store(path)
        with bind(store):
            users.ensure_owner("alice")
        ObjectDbProjectRepository(factory=store.factory).put(Project.model_validate({
            "slug": "apollo", "title": "Apollo", "tags": [], "description": "Apollo.",
            "owner_ref": "principal://alice", "revision": 1, "created_at": NOW, "updated_at": NOW,
        }), expected_revision=None)
        environment = {**content.environment, "OC_RUNTIME_PROFILE": "personal",
                       "OC_ACCOUNT_SESSION_SECRET": "agent-records-session-secret-32b",
                       "OC_MESSAGE_RECIPIENT_REF": "principal://alice"}
        with patch.dict(os.environ, environment, clear=False), bind(store):
            from oc_app.bootstrap.services import ApplicationServices

            services = ApplicationServices(goal_db_path=path, storage_root=directory,
                                           principal="alice", founder=True, clock=lambda: NOW)
            web = build_module_route_api(services, Auth())
            upload = {"idempotency_key": "pair-1", "selector": {"kind": "upload"},
                      "target_policy": {"project_ref": "project://apollo"},
                      "upload": {"name": "定价讨论", "summary": "三档定价",
                                 "content": "决定：三档定价。"}}
            seen: list[tuple[str, int, dict]] = []

            async def step(name, method, target, body=None):
                status, value = await send(web, method, target, body)
                seen.append((name, status, value))
                return value

            planned = await step("request", "POST", paths["request"], upload)
            await step("request-replay", "POST", paths["request"], upload)
            await step("request-invalid", "POST", paths["request"], {"idempotency_key": ""})
            run, digest = planned["run_ref"], planned["plan_digest"]
            await step("session", "GET", f"{paths['session']}?run_ref={run}")
            await step("session-missing", "GET", f"{paths['session']}?run_ref=rrun_{'0' * 32}")
            await step("overview", "GET", paths["overview"])
            await step("sessions", "GET", f"{paths['sessions']}?limit=10")
            await step("decision", "POST", paths["decision"], {
                "run_ref": run, "plan_digest": digest, "decision": "approve_exact"})
            await step("decision-again", "POST", paths["decision"], {
                "run_ref": run, "plan_digest": digest, "decision": "approve_exact"})
            await step("resume", "POST", paths["resume"], {"run_ref": run, "plan_digest": digest})
            await step("sessions-after", "GET", paths["sessions"])
            return seen


async def check_agent_paths_match_reconciliation_aliases() -> None:
    """The same request on /v1/agent/* and on its /v1/reconciliation/* alias answers the same."""
    from oc_app.http_api.routes import HUMAN_ROUTES

    routes = {(route.method, route.path): route for route in HUMAN_ROUTES}
    for name, (new, old) in AGENT_PATHS.items():
        method = "POST" if name in {"request", "decision", "resume"} else "GET"
        fresh, alias = routes[(method, new)], routes[(method, old)]
        assert alias.alias_of == new and fresh.alias_of is None, name
        assert (fresh.channel, fresh.operation, fresh.status) == (
            alias.channel, alias.operation, alias.status), name
    assert {path for (_, path), route in routes.items() if path.startswith("/v1/reconciliation/")} == {
        old for _, old in AGENT_PATHS.values()}
    assert all(route.alias_of for (_, path), route in routes.items()
               if path.startswith("/v1/reconciliation/"))
    new = await _session_walk(0)
    old = await _session_walk(1)
    assert [row[:2] for row in new] == [
        ("request", 201), ("request-replay", 201), ("request-invalid", 422), ("session", 200),
        ("session-missing", 404), ("overview", 200), ("sessions", 200), ("decision", 200),
        ("decision-again", 422), ("resume", 200), ("sessions-after", 200)], [row[:2] for row in new]
    for fresh, alias in zip(new, old, strict=True):
        assert fresh == alias, (fresh, alias)


def main() -> int:
    asyncio.run(check())
    asyncio.run(check_stream_visibility())
    asyncio.run(check_agent_paths_match_reconciliation_aliases())
    print("Agent records: sessions and self-description from Agent write to page read pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
