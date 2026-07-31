#!/usr/bin/env python3
"""brain-mcp · projection/fixtures/make_fixture — 生成"满数据"样本快照,供前端离线开发与设计评估。

**关键:它不是手写的 JSON。** 合成数据喂进**真实的** `egress` / `snapshot` 构造路径,
所以样本永远不会和契约漂移——契约改了,重跑一次样本就跟着改;
手写 JSON 则会悄悄过期,变成"照着假契约做出来的前端"。

用法:
    python3 brain-mcp/projection/fixtures/make_fixture.py > brain-mcp/projection/fixtures/populated.json
"""
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import snapshot  # noqa: E402
import egress as W  # noqa: E402


def _now():
    return datetime.datetime.now().astimezone().replace(microsecond=0).isoformat()


# ── 合成的 board_digest 产出(形状照 kanban_tools.board_digest 的真实返回)──────
DIGEST = {
    "board": "one-creator",
    "cursor": 4821,
    "running": [
        {"id": 312, "title": "dumper 接 usage 探头", "assignee": "dev", "status": "running", "priority": 2},
        {"id": 315, "title": "PC 工作台第一屏", "assignee": "frontend", "status": "running", "priority": 2},
    ],
    "ready": [
        {"id": 318, "title": "意图白名单补 team 分支", "assignee": "dev", "status": "ready", "priority": 3},
        {"id": 319, "title": "bus 保留策略实测", "assignee": "devops", "status": "ready", "priority": 4},
        {"id": 320, "title": "doctor 探头活性接入", "assignee": "devops", "status": "ready", "priority": 3},
    ],
    "blocked": [
        {"id": 305, "title": "公网端点准入机制选型", "assignee": "architect", "status": "blocked", "priority": 1},
        {"id": 309, "title": "team 写入接 materialize api", "assignee": "dev", "status": "blocked", "priority": 2},
    ],
    "recent_events": [
        {"id": 4819, "card": 312, "kind": "discovery", "created_at": "2026-07-25T01:52:00+08:00",
         "payload": {"need": "gateway 探头是死件,成本只能靠 hermes 那路"}},
        {"id": 4820, "card": 300, "kind": "completed", "created_at": "2026-07-25T02:01:00+08:00", "payload": None},
    ],
    # 故意塞脏字段,验证白名单是【构造】而非过滤 —— 这些都不该出现在样本里
    "text": "预渲染的中文大段,不该进快照",
}

RUNS = [
    {"board": "one-creator", "card_id": 312, "run_id": 9012,
     "title": "dumper 接 usage 探头", "assignee": "dev", "status": "running",
    "holder": "external", "depends_on": [300], "unlocks": [318],
     "last_event": {"id": 4819, "kind": "discovery", "created_at": "2026-07-25T01:52:00+08:00",
                    "payload": {"private": "不许出境"}}},
    {"board": "one-creator", "card_id": 318, "run_id": None,
     "title": "意图白名单补 team 分支", "assignee": "dev", "status": "ready",
    "holder": "system", "depends_on": [312], "unlocks": [], "last_event": None},
    {"board": "one-creator", "card_id": 305, "run_id": None,
     "title": "公网端点准入机制选型", "assignee": "architect", "status": "blocked",
    "holder": "human", "depends_on": [299], "unlocks": [309],
     "last_event": {"id": 4817, "kind": "blocked", "created_at": "2026-07-25T01:30:00+08:00"}},
]

TASK_URI = "https://oc.enjoyapier.cloud/extensions/task/v1"
TASKS = [
    {
        "id": "task_fixture_direct_01",
        "contextId": "ctx_fixture_01",
        "status": {
            "state": "TASK_STATE_WORKING",
            "timestamp": "2026-07-28T13:42:00+08:00",
            "message": {"metadata": {TASK_URI: {
                "holder": {"kind": "agent", "ref": "agent://dev-codex"},
                "substate": "waiting-agent",
                "nextAction": {"actor": "agent", "label": "Continue implementation",
                               "guide": "Report evidence before completing.",
                               "surfaceRef": "hand://codex-windows-dev/one-creator"},
            }}},
        },
        "metadata": {TASK_URI: {
            "schemaVersion": 1,
            "title": "Task Plane consumer migration",
            "objective": "Make Cockpit runs view Task-first without losing legacy recovery.",
            "labels": {
                "kind": "migration", "intent": "build", "source": "founder",
                "impact": "high", "urgency": "soon", "risk": "medium",
                "horizon": "this-cycle", "tags": ["task-plane", "cockpit"],
            },
            "projectRef": "project://one-creator",
            "goalRefs": ["goal://task-plane"],
            "successCriteria": ["Task detail is primary", "Runs remain a fallback"],
            "constraints": ["Do not expose backend internals by default"],
            "createdByRef": "principal://founder",
            "assignedAgentRef": "agent://dev-codex",
            "coordinatorRef": None,
            "dependencyTaskRefs": [],
            "execution": {"mode": "delegated", "backendRef": None, "nativeRefs": []},
        }},
        "artifacts": [{"artifactId": "contract", "name": "Consumer contract",
                       "parts": [{"url": "repo://oc-cockpit/contract/task.ts"}]}],
        "updatedAt": "2026-07-28T13:42:00+08:00",
        "_snapshot": {
            "evidenceRefs": ["repo://one-creator/docs/design/task-plane.md"],
            "binding": None,
            "attempt": {
                "id": "attempt_fixture_01",
                "executorRef": "agent://dev-codex",
                "handRef": "hand://codex-windows-dev",
                "state": "active",
                "startedAt": "2026-07-28T13:40:00+08:00",
                "heartbeatAt": "2026-07-28T13:42:00+08:00",
                "endedAt": None,
                "outcome": None,
            },
            "legacy": False,
        },
        "history": [{"parts": [{"text": "private history must not leave egress"}]}],
    },
    {
        "id": "legacy:hermes:one-creator:312",
        "status": {"state": "TASK_STATE_WORKING", "message": {"metadata": {TASK_URI: {
            "holder": {"kind": "external", "ref": "external://hermes-worker"},
            "substate": "waiting-external",
        }}}},
        "metadata": {TASK_URI: {
            "schemaVersion": 1,
            "title": "dumper 接 usage 探头",
            "objective": "Unknown: this legacy Hermes Card did not declare a system-level objective.",
            "projectRef": "project://one-creator",
            "createdByRef": "principal://legacy-hermes",
            "assignedAgentRef": "agent://hermes",
            "coordinatorRef": None,
            "dependencyTaskRefs": [],
            "execution": {"mode": "orchestrated", "backendRef": "infra://hermes-kanban",
                          "nativeRefs": ["kanban://one-creator/312"],
                          "surfaceRef": "hermes-webui://kanban"},
        }},
        "_snapshot": {"evidenceRefs": [], "binding": None, "legacy": True},
    },
    {
        "id": "task_fixture_completed_01",
        "contextId": "ctx_fixture_completed",
        "status": {
            "state": "TASK_STATE_COMPLETED",
            "timestamp": "2026-07-28T10:06:00+08:00",
            "message": {"metadata": {TASK_URI: {
                "holder": {"kind": "none"}, "substate": "unknown",
            }}},
        },
        "metadata": {TASK_URI: {
            "schemaVersion": 1, "title": "Publish Task receipt",
            "objective": "Close the metadata-only Task receipt and Memory loop.",
            "labels": {
                "kind": "feature", "intent": "build", "source": "workflow",
                "impact": "medium", "urgency": "normal", "risk": "low",
                "horizon": "this-cycle", "tags": ["task-receipt"],
            },
            "projectRef": "project://one-creator", "goalRefs": ["goal://task-plane"],
            "successCriteria": ["Task receipt indexes Artifact refs"],
            "constraints": ["Do not copy Task history or Artifact bodies"],
            "createdByRef": "principal://founder", "assignedAgentRef": "agent://dev-codex",
            "coordinatorRef": None, "dependencyTaskRefs": [],
            "execution": {"mode": "delegated", "backendRef": None, "nativeRefs": [],
                          "surfaceRef": "hand://codex/one-creator"},
        }},
        "artifacts": [{"artifactId": "receipt-contract", "name": "Receipt contract",
                       "parts": [{"url": "repo://one-creator/brain-mcp/native/records/task_outcomes.py"}]}],
        "updatedAt": "2026-07-28T10:06:00+08:00",
        "_snapshot": {"evidenceRefs": ["records://task:task_fixture_completed_01"],
                      "binding": None, "legacy": False},
    },
]

# W5 的权威样本。上面的 TASKS 只留到 W6 删除旧 Task Plane 时一起物理清理;
# build() 已不再读取它,避免 W5a 把 fixture 删除与 W6 大删除混成一个提交。
WORKITEMS = [
    {
        "id": "wi_fixture_projection", "project_ref": "project://one-creator",
        "title": "Cockpit 切到 WorkItem 业务投影",
        "objective": "按业务改变展示 Context、整体验收与 Hermes root graph 聚合。",
        "goal_refs": ["goal://context-os"],
        "success_criteria": ["WorkItem 是业务主对象", "Card DAG 只作执行细节"],
        "constraints": ["不恢复第二套 Task runtime"],
        "labels": {"kind": "migration", "intent": "simplify", "source": "founder",
                   "impact": "high", "urgency": "soon", "risk": "medium",
                   "horizon": "this-cycle", "tags": ["workitem", "cockpit"]},
        "context": {"root_ref": "repo://one-creator/docs/work/wi_fixture_projection/",
                    "revision": "78cd194"},
        "execution_policy": {
            "coordinator_role_ref": "agent://cto",
            "required_role_refs": ["agent://dev", "agent://qa"],
            "allowed_role_refs": ["agent://cto", "agent://dev", "agent://qa"],
            "preferred_hand_refs": ["hand://codex-windows-dev"],
            "allowed_hand_refs": ["hand://codex-windows-dev", "hand://cc-core"],
            "workflow_ref": None,
        },
        "runtime": {"board_ref": "kanban://one-creator",
                    "root_card_ref": "kanban://one-creator/318",
                    "binding_state": "bound", "last_error": None},
        "artifact_index_ref": "repo://one-creator/docs/work/wi_fixture_projection/artifact-index.yaml",
        "status": "active", "created_by_ref": "principal://founder",
        "created_at": "2026-07-28T13:40:00+08:00",
        "updated_at": "2026-07-31T10:06:00+08:00", "revision": 4,
        "_execution": {
            "state": "blocked",
            "summary": {"total": 4, "done": 1, "running": 1, "blocked": 1,
                        "ready": 1, "complete": True},
            "current_role_refs": ["agent://dev", "agent://qa"],
            "current_hand_refs": None,
            "exceptions": [{"kind": "blocked-cards", "count": 1,
                            "summary": "1 Card is blocked"}],
        },
    },
    {
        "id": "wi_fixture_running", "project_ref": "project://one-creator",
        "title": "Context 编译链接入项目工作面",
        "objective": "让 Project × WorkItem 成为共享 Context 的最小持久粒度。",
        "goal_refs": ["goal://context-os"],
        "success_criteria": ["跨 Role 复用同一 Context"],
        "constraints": ["执行日志留在 Hermes"],
        "labels": {"kind": "feature", "intent": "build", "source": "workflow",
                   "impact": "medium", "urgency": "normal", "risk": "low",
                   "horizon": "this-cycle", "tags": ["context"]},
        "context": {"root_ref": "repo://one-creator/docs/work/wi_fixture_running/",
                    "revision": None},
        "execution_policy": {
            "coordinator_role_ref": "agent://cto", "required_role_refs": ["agent://dev"],
            "allowed_role_refs": ["agent://cto", "agent://dev"],
            "preferred_hand_refs": ["hand://codex-windows-dev"],
            "allowed_hand_refs": ["hand://codex-windows-dev"],
            "workflow_ref": "workflow://context-rollout",
        },
        "runtime": {"board_ref": "kanban://one-creator",
                    "root_card_ref": "kanban://one-creator/402",
                    "binding_state": "bound", "last_error": None},
        "artifact_index_ref": None, "status": "active",
        "created_by_ref": "principal://founder",
        "created_at": "2026-07-30T09:00:00+08:00",
        "updated_at": "2026-07-31T09:30:00+08:00", "revision": 2,
        "_execution": {
            "state": "running",
            "summary": {"total": 3, "done": 1, "running": 1, "blocked": 0,
                        "ready": 1, "complete": True},
            "current_role_refs": ["agent://dev"],
            "current_hand_refs": ["hand://codex-windows-dev"],
            "exceptions": [],
        },
    },
    {
        "id": "wi_fixture_accepted", "project_ref": "project://one-creator",
        "title": "收口 Workflow 第二运行时",
        "objective": "Workflow 只保留 Hermes DAG 模板语义。",
        "goal_refs": ["goal://context-os"],
        "success_criteria": ["无 Workflow 自有 checkpoint"], "constraints": [],
        "labels": {"kind": "deprecation", "intent": "simplify", "source": "founder",
                   "impact": "medium", "urgency": "normal", "risk": "low",
                   "horizon": "this-cycle", "tags": ["workflow"]},
        "context": {"root_ref": "repo://one-creator/docs/work/wi_fixture_accepted/",
                    "revision": "78cd194"},
        "execution_policy": {
            "coordinator_role_ref": "agent://cto", "required_role_refs": [],
            "allowed_role_refs": ["agent://cto"], "preferred_hand_refs": [],
            "allowed_hand_refs": [], "workflow_ref": None,
        },
        "runtime": {"board_ref": "kanban://one-creator",
                    "root_card_ref": "kanban://one-creator/410",
                    "binding_state": "bound", "last_error": None},
        "artifact_index_ref": "repo://one-creator/docs/work/wi_fixture_accepted/artifact-index.yaml",
        "status": "accepted", "created_by_ref": "principal://founder",
        "created_at": "2026-07-27T08:00:00+08:00",
        "updated_at": "2026-07-30T18:00:00+08:00", "revision": 5,
        "_execution": {
            "state": "completed",
            "summary": {"total": 5, "done": 5, "running": 0, "blocked": 0,
                        "ready": 0, "complete": True},
            "current_role_refs": [], "current_hand_refs": [], "exceptions": [],
        },
    },
]

BOARD_GRAPHS = [{
    "board": "one-creator", "root_id": 318,
    "cards": [
        {"id": 318, "title": "意图白名单补 team 分支", "assignee": "dev",
         "status": "ready", "run_id": None, "depth": 0},
        {"id": 312, "title": "dumper 接 usage 探头", "assignee": "dev",
         "status": "running", "run_id": 9012, "depth": 1},
        {"id": 305, "title": "公网端点准入机制选型", "assignee": "architect",
         "status": "blocked", "run_id": None, "depth": 1},
    ],
    "links": [{"parent_id": 312, "child_id": 318},
              {"parent_id": 305, "child_id": 318}],
    "truncated": False,
}]

SWEEP = {
    "hermes": {"input_tokens": 184320, "output_tokens": 41207, "requests": 96,
               "note": "字符串不该出现在成本里"},
    "gateway": {"__error__": "connection refused"},
}

HEALTH = [
    ("docker-daemon", "host", "substrate", True, "ok", "`docker info` rc=0"),
    ("hermes-agent", "runtime", "brain", True, "ok", "container 在跑"),
    ("brain-mcp", "runtime", "brain", True, "ok", "container 在跑"),
    ("host-cron-doctor", "host", "substrate", False, "red", "crontab 缺 'doctor.py'"),
    ("gateway_scrape", "probe", "usage", False, "red", "探头无产出(ADR 0059 死件)"),
    ("notebook", "runtime", "knowledge", False, "ok", ""),
]

# 只出项目维度(线 B 简报 §2 更正):profile 级策展快照 MEMORY.md/USER.md 不在本线范围,
# 样本也不该带它们——否则样本和真实构造路径(adapters/memory.py)就漂移了。
MEMORY = [{"slug": "one-creator", "bytes": 20481, "remote": False},
          {"slug": "monge-ai", "bytes": 3092, "remote": True}]
NOTEBOOK = [{"name": "leverage-loop.md"}, {"name": "hermes-team-research.md"},
            {"name": "cross-domain-bus.md"}]
ROSTER = [{"name": n} for n in
          ("cto", "architect", "dev", "frontend", "qa", "security", "devops",
           "pm", "researcher", "ruthless-vc", "team-consult", "team-discuss")]
TEAM_PORTAL = {
    "stats": {"roles": len(ROSTER), "resources": 3,
              "by_kind": {"skill": 1, "tool": 1, "executor": 1},
              "marketplaces": 1, "orphans": 0, "thin_roles": 0},
    "roles": [
        {"name": "cto", "division": "leadership", "hand": "hermes",
         "is_orchestrator": True, "does": "资源管理与按需协调",
         "resources": {"tool": ["oc-workflows"]}},
        {"name": "dev", "division": "engineering", "hand": "claude-code",
         "is_orchestrator": False, "does": "实现与验证",
         "resources": {"skill": ["software-development"],
                       "executor": ["claude-code"]}},
    ],
    "resources": [
        {"name": "software-development", "kind": "skill", "does": "软件工程",
         "source": "team/core/resources.yaml", "consumers": ["dev"],
         "consumers_direct": ["dev"], "consumers_inherited": [], "consumer_count": 1},
        {"name": "oc-workflows", "kind": "tool", "does": "确定性工作流",
         "source": "team/core/resources.yaml", "consumers": ["cto"],
         "consumers_direct": ["cto"], "consumers_inherited": [], "consumer_count": 1},
        {"name": "claude-code", "kind": "executor", "does": "代码执行器",
         "source": "team/core/resources.yaml", "consumers": ["dev"],
         "consumers_direct": ["dev"], "consumers_inherited": [], "consumer_count": 1},
    ],
    "health": {"orphans": [], "thin_roles": [], "no_desc": [], "dup_desc": []},
}
RECORDS = [
    {"schema_version": 1, "receipt_id": "task:task_fixture_completed_01", "type": "task",
     "timestamp": "2026-07-28T10:06:00+08:00", "actor": "agent://dev-codex",
     "target_refs": ["task://task_fixture_completed_01", "project://one-creator"],
     "outcome": "completed",
     "evidence_refs": ["task://task_fixture_completed_01",
                       "artifact://task_fixture_completed_01/receipt-contract",
                       "repo://one-creator/brain-mcp/native/records/task_outcomes.py"]},
    {"schema_version": 1, "receipt_id": "run:one-creator:9012", "type": "run",
     "timestamp": "2026-07-28T10:05:00+08:00", "actor": "dev",
     "target_refs": ["project://one-creator"], "outcome": "canceled",
     "evidence_refs": ["kanban://one-creator/324#run-9012"]},
    {"schema_version": 1, "receipt_id": "run:one-creator:9011", "type": "run",
     "timestamp": "2026-07-28T10:04:00+08:00", "actor": "qa",
     "target_refs": ["project://one-creator"], "outcome": "failed",
     "evidence_refs": ["kanban://one-creator/323#run-9011"]},
    {"schema_version": 1, "receipt_id": "run:one-creator:9010", "type": "run",
     "timestamp": "2026-07-28T10:03:00+08:00", "actor": "dev",
     "target_refs": ["project://one-creator"], "outcome": "completed",
     "evidence_refs": ["kanban://one-creator/322#run-9010"]},
    {"schema_version": 1, "receipt_id": "cmd-20260728-003", "type": "run",
     "timestamp": "2026-07-28T09:50:00+08:00", "actor": "cockpit",
     "target_refs": ["project://one-creator"], "outcome": "staged",
     "evidence_refs": ["kanban://one-creator/321"]},
    {"schema_version": 1, "receipt_id": "cmd-20260728-002", "type": "change",
     "timestamp": "2026-07-28T09:45:00+08:00", "actor": "cockpit",
     "target_refs": ["goal://north-star"], "outcome": "applied",
     "evidence_refs": ["intent://it-20260728-0001"]},
    {"schema_version": 1, "receipt_id": "ask-20260728-001", "type": "answer",
     "timestamp": "2026-07-28T09:40:00+08:00", "actor": "cockpit",
     "target_refs": ["cockpit://inbox"], "outcome": "answered",
     "evidence_refs": ["snapshot://2026-07-28T09:39:58+08:00"]},
]


def build():
    now = _now()
    okmeta = {"ok": True, "fetched_at": now, "error": None}
    comps = [W.health_component(n, {"layer": l, "area": a, "critical": c}, s, d)
             for n, l, a, c, s, d in HEALTH]
    sources = {k: dict(okmeta) for k in
        ("kanban", "runs", "board_graphs", "workitems", "tasks", "records", "usage",
         "health", "team", "memory", "notebook", "focus")}
    sources["tasks"]["deprecated"] = True

    return {
        "schema_version": snapshot.SCHEMA_VERSION,
        "generated_at": now,
        "generator": "fixture(满数据样本,非真实快照)",
        "is_fixture": True,
        "applied_intents": ["it-20260725-0001"],
        "sources": sources,
        "focus": {
            "main_thread": "OPC Cockpit Phase 1 落地",
            "week_top": ["M1 dumper 上脑宿主", "M3 第一屏定稿", "bus 保留策略实测"],
            "not_doing": ["飞书推送", "秒级实时", "team/memory 之外的双向写"],
        },
        "decision_queue": W.decision_queue(DIGEST),
        "work_pipeline": W.pipeline(DIGEST),
        "runs": W.runs(RUNS),
        "board_graphs": W.card_graphs(BOARD_GRAPHS),
        "workitems": W.workitems(WORKITEMS),
        "tasks": W.deprecated_tasks(WORKITEMS),
        "cost": dict(W.cost(SWEEP), _probes={"hermes": True, "gateway": False}),
        "health": {"components": comps,
                   "summary": {"total": len(comps),
                               "red": len([c for c in comps if c["state"] == "red"]),
                               "critical_red": len([c for c in comps
                                                    if c["state"] == "red" and c["critical"]])}},
        "learning": {"memory": W.index(MEMORY), "notebook": W.index(NOTEBOOK)},
        "team": {"roster": W.index(ROSTER), "portal": W.team_portal(TEAM_PORTAL)},
        "records": W.records(RECORDS),
        "opportunity": [],          # 裁决 A:样本里也必须是空的
    }


if __name__ == "__main__":
    print(json.dumps(build(), ensure_ascii=False, indent=2))
