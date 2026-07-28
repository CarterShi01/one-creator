"""SQLite authority for Brain-owned A2A Tasks."""

import contextlib
import base64
import datetime
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import sys
import urllib.parse

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = os.path.dirname(os.path.dirname(_HERE))
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)

import _repo
from task_errors import Conflict, NotAllowed, StoreCorrupt, TaskNotFound, ValidationError


task_api = _repo.task_api()


SCHEMA_VERSION = 3
EXTENSION_URI = task_api.EXTENSION_URI
TERMINAL_STATES = frozenset({
    "TASK_STATE_COMPLETED",
    "TASK_STATE_FAILED",
    "TASK_STATE_CANCELED",
    "TASK_STATE_REJECTED",
})
TASK_STATES = frozenset({
    "TASK_STATE_UNSPECIFIED",
    "TASK_STATE_SUBMITTED",
    "TASK_STATE_WORKING",
    "TASK_STATE_INPUT_REQUIRED",
    "TASK_STATE_AUTH_REQUIRED",
}) | TERMINAL_STATES
_TRANSITIONS = {
    "TASK_STATE_UNSPECIFIED": frozenset(),
    "TASK_STATE_SUBMITTED": frozenset({
        "TASK_STATE_WORKING", "TASK_STATE_INPUT_REQUIRED", "TASK_STATE_AUTH_REQUIRED",
        "TASK_STATE_COMPLETED", "TASK_STATE_FAILED", "TASK_STATE_CANCELED", "TASK_STATE_REJECTED",
    }),
    "TASK_STATE_WORKING": frozenset({
        "TASK_STATE_INPUT_REQUIRED", "TASK_STATE_AUTH_REQUIRED", "TASK_STATE_COMPLETED",
        "TASK_STATE_FAILED", "TASK_STATE_CANCELED",
    }),
    "TASK_STATE_INPUT_REQUIRED": frozenset({
        "TASK_STATE_WORKING", "TASK_STATE_FAILED", "TASK_STATE_CANCELED", "TASK_STATE_REJECTED",
    }),
    "TASK_STATE_AUTH_REQUIRED": frozenset({
        "TASK_STATE_WORKING", "TASK_STATE_FAILED", "TASK_STATE_CANCELED", "TASK_STATE_REJECTED",
    }),
}
BINDING_STATES = frozenset({"pending", "bound", "unknown", "failed", "detached"})
_BINDING_TRANSITIONS = {
    "pending": frozenset({"bound", "unknown", "failed", "detached"}),
    "unknown": frozenset({"bound", "failed", "detached"}),
    "bound": frozenset({"bound", "unknown", "failed", "detached"}),
    "failed": frozenset({"pending", "detached"}),
    "detached": frozenset(),
}
_RUNTIME_DEFAULTS = task_api.load_contract()["runtime_defaults"]
ATTEMPT_HEARTBEAT_SEC = int(_RUNTIME_DEFAULTS["attempt_heartbeat_sec"])
ATTEMPT_LEASE_TTL_SEC = int(_RUNTIME_DEFAULTS["attempt_lease_ttl_sec"])
MAX_ARTIFACT_BYTES = 64 * 1024
MAX_TASK_ARTIFACT_BYTES = 1024 * 1024
MAX_TASK_ARTIFACTS = 100
_ARTIFACT_REF_SCHEMES = frozenset({
    "https", "repo", "memory", "records", "kanban", "task", "brain-mcp", "artifact",
})

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    context_id TEXT NOT NULL,
    state TEXT NOT NULL,
    status_message TEXT,
    status_timestamp TEXT NOT NULL,
    metadata TEXT NOT NULL,
    project_ref TEXT NOT NULL,
    assigned_agent_ref TEXT NOT NULL,
    coordinator_ref TEXT,
    backend_ref TEXT,
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    terminal_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_tasks_context ON tasks(context_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_tasks_assigned ON tasks(assigned_agent_ref, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_tasks_project ON tasks(project_ref, updated_at DESC);

CREATE TABLE IF NOT EXISTS task_messages (
    message_id TEXT NOT NULL,
    principal TEXT NOT NULL,
    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    context_id TEXT NOT NULL,
    role TEXT NOT NULL,
    parts TEXT NOT NULL,
    metadata TEXT,
    extensions TEXT,
    reference_task_ids TEXT,
    request_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (principal, message_id)
);
CREATE INDEX IF NOT EXISTS idx_task_messages_task ON task_messages(task_id, created_at, message_id);

CREATE TABLE IF NOT EXISTS task_artifacts (
    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    artifact_id TEXT NOT NULL,
    name TEXT,
    description TEXT,
    parts_or_refs TEXT NOT NULL,
    metadata TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (task_id, artifact_id)
);

CREATE TABLE IF NOT EXISTS task_events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_task_events_task ON task_events(task_id, seq);

CREATE TABLE IF NOT EXISTS task_attempts (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    executor_ref TEXT NOT NULL,
    hand_ref TEXT,
    state TEXT NOT NULL,
    lease_hash TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    started_at TEXT NOT NULL,
    heartbeat_at TEXT NOT NULL,
    ended_at TEXT,
    outcome TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_task_attempt_active
    ON task_attempts(task_id) WHERE state = 'active';

CREATE TABLE IF NOT EXISTS task_dependencies (
    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    depends_on_task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE RESTRICT,
    PRIMARY KEY (task_id, depends_on_task_id),
    CHECK (task_id <> depends_on_task_id)
);
CREATE INDEX IF NOT EXISTS idx_task_dependencies_reverse
    ON task_dependencies(depends_on_task_id, task_id);

CREATE TABLE IF NOT EXISTS task_bindings (
    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    backend_ref TEXT NOT NULL,
    native_ref TEXT,
    cursor TEXT,
    state TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    updated_at TEXT NOT NULL,
    PRIMARY KEY (task_id, backend_ref)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_task_binding_native
    ON task_bindings(backend_ref, native_ref) WHERE native_ref IS NOT NULL;
"""


def _utc_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _decode(value, default=None):
    if value is None:
        return default
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError) as error:
        raise StoreCorrupt("Task Store contains invalid JSON") from error


def _opaque_id(prefix):
    return "%s_%s" % (prefix, secrets.token_urlsafe(18).rstrip("="))


def _request_hash(principal, message, metadata, context_id):
    body = _json({
        "principal": principal,
        "message": message,
        "metadata": metadata,
        "contextId": context_id,
    }).encode("utf-8")
    return hashlib.sha256(body).hexdigest()


def _parse_time(value):
    try:
        return datetime.datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except (AttributeError, ValueError) as error:
        raise StoreCorrupt("Task Store contains an invalid timestamp") from error


def _cursor(updated_at, task_id):
    encoded = _json({"updatedAt": updated_at, "id": task_id}).encode("utf-8")
    return base64.urlsafe_b64encode(encoded).decode("ascii").rstrip("=")


def _parse_cursor(value):
    try:
        padded = value + "=" * (-len(value) % 4)
        document = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        return document["updatedAt"], document["id"]
    except Exception as error:  # noqa: BLE001
        raise ValidationError("invalid Task page token") from error


def default_db_path():
    override = os.environ.get("OC_TASK_DB")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    home = os.environ.get("HERMES_HOME")
    if not home:
        home = os.path.join(_repo.REPO, "hermes-home")
    return os.path.join(os.path.abspath(os.path.expanduser(home)), "tasks", "tasks.db")


class TaskStore:
    def __init__(self, path=None, clock=None):
        self.path = os.path.abspath(path or default_db_path())
        self._clock = clock or _utc_now
        self._read_only = False
        self.initialize()

    @classmethod
    def open_existing(cls, path=None, clock=None):
        """Open an existing Store without creating or migrating it."""
        target = os.path.abspath(path or default_db_path())
        if not os.path.isfile(target):
            raise FileNotFoundError("Task Store database does not exist")
        store = cls.__new__(cls)
        store.path = target
        store._clock = clock or _utc_now
        store._read_only = True
        connection = store._connect()
        try:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version != SCHEMA_VERSION:
                raise StoreCorrupt(
                    "Task Store schema version is %s, expected %s" % (version, SCHEMA_VERSION))
        finally:
            connection.close()
        return store

    def _connect(self):
        if getattr(self, "_read_only", False):
            path = urllib.parse.quote(self.path.replace("\\", "/"), safe="/:")
            connection = sqlite3.connect(
                "file:%s?mode=ro" % path, timeout=30, isolation_level=None, uri=True)
        else:
            connection = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=30000")
        return connection

    @contextlib.contextmanager
    def _transaction(self):
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        connection = self._connect()
        try:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA synchronous=FULL")
            current = connection.execute("PRAGMA user_version").fetchone()[0]
            if current not in (0, 1, 2, SCHEMA_VERSION):
                raise StoreCorrupt("unsupported Task Store schema version %s" % current)
            if current == 1:
                connection.execute("ALTER TABLE task_messages ADD COLUMN extensions TEXT")
                connection.execute("ALTER TABLE task_messages ADD COLUMN reference_task_ids TEXT")
            connection.executescript(_SCHEMA)
            if current in (1, 2):
                attempt_columns = {
                    row[1] for row in connection.execute("PRAGMA table_info(task_attempts)")}
                if "hand_ref" not in attempt_columns:
                    connection.execute("ALTER TABLE task_attempts ADD COLUMN hand_ref TEXT")
            connection.execute("PRAGMA user_version=%d" % SCHEMA_VERSION)
        finally:
            connection.close()

    def _row_task(self, connection, task_id, history_length=0, include_artifacts=False):
        row = connection.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if row is None:
            raise TaskNotFound("Task not found")
        status = {"state": row["state"], "timestamp": row["status_timestamp"]}
        message = _decode(row["status_message"])
        if message is not None:
            status["message"] = message
        task = {
            "id": row["id"],
            "contextId": row["context_id"],
            "status": status,
            "metadata": _decode(row["metadata"], {}),
            "revision": row["revision"],
            "createdAt": row["created_at"],
            "updatedAt": row["updated_at"],
        }
        if row["terminal_at"] is not None:
            task["terminalAt"] = row["terminal_at"]
        if history_length:
            rows = connection.execute(
                "SELECT * FROM task_messages WHERE task_id=? ORDER BY created_at DESC, message_id DESC LIMIT ?",
                (task_id, int(history_length)),
            ).fetchall()
            task["history"] = [self._message_from_row(item) for item in reversed(rows)]
        if include_artifacts:
            rows = connection.execute(
                "SELECT * FROM task_artifacts WHERE task_id=? ORDER BY created_at, artifact_id", (task_id,)
            ).fetchall()
            task["artifacts"] = [self._artifact_from_row(item) for item in rows]
        return task

    @staticmethod
    def _task_row(connection, task_id):
        row = connection.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if row is None:
            raise TaskNotFound("Task not found")
        return row

    @staticmethod
    def _message_from_row(row):
        message = {
            "messageId": row["message_id"],
            "contextId": row["context_id"],
            "taskId": row["task_id"],
            "role": row["role"],
            "parts": _decode(row["parts"], []),
        }
        metadata = _decode(row["metadata"])
        if metadata is not None:
            message["metadata"] = metadata
        extensions = _decode(row["extensions"], [])
        if extensions:
            message["extensions"] = extensions
        references = _decode(row["reference_task_ids"], [])
        if references:
            message["referenceTaskIds"] = references
        return message

    @staticmethod
    def _artifact_from_row(row):
        artifact = {
            "artifactId": row["artifact_id"],
            "parts": _decode(row["parts_or_refs"], []),
        }
        for source, target in (("name", "name"), ("description", "description")):
            if row[source] is not None:
                artifact[target] = row[source]
        metadata = _decode(row["metadata"])
        if metadata is not None:
            artifact["metadata"] = metadata
        return artifact

    def get(self, task_id, history_length=0, include_artifacts=False):
        try:
            history = int(history_length)
        except (TypeError, ValueError) as error:
            raise ValidationError("history_length must be an integer") from error
        if history < 0 or history > 1000:
            raise ValidationError("history_length must be between 0 and 1000")
        if type(include_artifacts) is not bool:
            raise ValidationError("include_artifacts must be a boolean")
        connection = self._connect()
        try:
            return self._row_task(connection, task_id, history, include_artifacts)
        finally:
            connection.close()

    def list(self, context_id=None, state=None, assigned_agent_ref=None, project_refs=None,
             page_size=50, page_token=None, updated_after=None):
        try:
            limit = int(page_size)
        except (TypeError, ValueError) as error:
            raise ValidationError("page_size must be an integer") from error
        if limit < 1 or limit > 100:
            raise ValidationError("page_size must be between 1 and 100")
        if state is not None and state not in TASK_STATES:
            raise ValidationError("unknown Task state")

        clauses = []
        values = []
        if context_id is not None:
            clauses.append("context_id=?")
            values.append(context_id)
        if state is not None:
            clauses.append("state=?")
            values.append(state)
        if assigned_agent_ref is not None:
            clauses.append("assigned_agent_ref=?")
            values.append(assigned_agent_ref)
        if project_refs is not None:
            projects = sorted(frozenset(project_refs))
            if not projects:
                return {"tasks": [], "nextPageToken": "", "pageSize": limit, "totalSize": 0}
            clauses.append("project_ref IN (%s)" % ",".join("?" for _ in projects))
            values.extend(projects)
        if updated_after is not None:
            _parse_time(updated_after)
            clauses.append("updated_at>=?")
            values.append(updated_after)
        count_where = " WHERE " + " AND ".join(clauses) if clauses else ""
        count_values = list(values)
        if page_token:
            cursor_time, cursor_id = _parse_cursor(page_token)
            clauses.append("(updated_at < ? OR (updated_at = ? AND id < ?))")
            values.extend([cursor_time, cursor_time, cursor_id])
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        connection = self._connect()
        try:
            total_size = connection.execute(
                "SELECT COUNT(*) FROM tasks%s" % count_where, tuple(count_values)
            ).fetchone()[0]
            rows = connection.execute(
                "SELECT id,updated_at FROM tasks%s ORDER BY updated_at DESC,id DESC LIMIT ?" % where,
                tuple(values + [limit + 1]),
            ).fetchall()
            visible = rows[:limit]
            tasks = [self._row_task(connection, row["id"]) for row in visible]
            next_token = ""
            if len(rows) > limit and visible:
                next_token = _cursor(visible[-1]["updated_at"], visible[-1]["id"])
            return {"tasks": tasks, "nextPageToken": next_token,
                    "pageSize": limit, "totalSize": total_size}
        finally:
            connection.close()

    def snapshot_tasks(self, limit=500):
        """Read bounded Cockpit metadata with one SQLite connection."""
        try:
            maximum = int(limit)
        except (TypeError, ValueError) as error:
            raise ValidationError("snapshot Task limit must be an integer") from error
        if maximum < 1 or maximum > 500:
            raise ValidationError("snapshot Task limit must be between 1 and 500")
        connection = self._connect()
        try:
            ids = [row["id"] for row in connection.execute(
                "SELECT id FROM tasks ORDER BY updated_at DESC,id DESC LIMIT ?", (maximum,)
            ).fetchall()]
            if not ids:
                return []
            tasks = [self._row_task(connection, task_id, include_artifacts=True) for task_id in ids]
            marks = ",".join("?" for _ in ids)
            bindings = {
                (row["task_id"], row["backend_ref"]): dict(row)
                for row in connection.execute(
                    "SELECT * FROM task_bindings WHERE task_id IN (%s)" % marks, ids
                ).fetchall()
            }
            attempts = {}
            for row in connection.execute(
                    "SELECT id,task_id,executor_ref,hand_ref,state,started_at,heartbeat_at,ended_at,outcome "
                    "FROM task_attempts WHERE task_id IN (%s) ORDER BY started_at,id" % marks,
                    ids).fetchall():
                attempts[row["task_id"]] = {
                    "id": row["id"],
                    "executorRef": row["executor_ref"],
                    "handRef": row["hand_ref"],
                    "state": row["state"],
                    "startedAt": row["started_at"],
                    "heartbeatAt": row["heartbeat_at"],
                    "endedAt": row["ended_at"],
                    "outcome": row["outcome"],
                }
            evidence = {task_id: [] for task_id in ids}
            for row in connection.execute(
                    "SELECT task_id,payload FROM task_events WHERE kind='backend-observed' "
                    "AND task_id IN (%s) ORDER BY seq" % marks, ids).fetchall():
                refs = (_decode(row["payload"], {}) or {}).get("evidenceRefs") or []
                for ref in refs:
                    if ref not in evidence[row["task_id"]] and len(evidence[row["task_id"]]) < 100:
                        evidence[row["task_id"]].append(ref)
            for task in tasks:
                backend_ref = ((task.get("metadata") or {}).get(EXTENSION_URI) or {}).get(
                    "execution", {}).get("backendRef")
                task["_snapshot"] = {
                    "evidenceRefs": evidence[task["id"]],
                    "binding": bindings.get((task["id"], backend_ref)),
                    "attempt": attempts.get(task["id"]),
                    "legacy": False,
                }
            return tasks
        finally:
            connection.close()

    def terminal_receipt_tasks(self, limit=5000):
        """Read terminal Task receipt facts with one connection and no history Parts."""
        try:
            maximum = int(limit)
        except (TypeError, ValueError) as error:
            raise ValidationError("terminal Task limit must be an integer") from error
        if maximum < 1 or maximum > 5000:
            raise ValidationError("terminal Task limit must be between 1 and 5000")
        connection = self._connect()
        try:
            ids = [row["id"] for row in reversed(connection.execute(
                "SELECT id FROM tasks WHERE terminal_at IS NOT NULL "
                "ORDER BY terminal_at DESC,id DESC LIMIT ?", (maximum,)
            ).fetchall())]
            tasks = [self._row_task(connection, task_id, include_artifacts=True) for task_id in ids]
            actors = {}
            evidence = {task_id: [] for task_id in ids}
            for offset in range(0, len(ids), 400):
                chunk = ids[offset:offset + 400]
                marks = ",".join("?" for _ in chunk)
                rows = connection.execute(
                    "SELECT task_id,payload FROM task_events WHERE task_id IN (%s) ORDER BY seq" % marks,
                    chunk,
                ).fetchall()
                for row in rows:
                    payload = _decode(row["payload"], {}) or {}
                    if payload.get("to") in TERMINAL_STATES and payload.get("actor"):
                        actors[row["task_id"]] = str(payload["actor"])
                    for ref in payload.get("evidenceRefs") or []:
                        if ref not in evidence[row["task_id"]] and len(evidence[row["task_id"]]) < 100:
                            evidence[row["task_id"]].append(ref)
            for task in tasks:
                task["_receipt"] = {
                    "actor": actors.get(task["id"]),
                    "evidenceRefs": evidence[task["id"]],
                }
            return tasks
        finally:
            connection.close()

    def create(self, principal, message, metadata, context_id=None):
        principal = str(principal or "").strip()
        if not principal:
            raise ValidationError("principal is required")
        core_errors = task_api.validate_core_document("Message", message)
        if core_errors:
            raise ValidationError("invalid A2A Message: %s" % "; ".join(core_errors))
        if message.get("taskId"):
            raise ValidationError("client must not set taskId when creating a Task")
        message_id = message["messageId"]
        requested_context = context_id or message.get("contextId")
        if context_id and message.get("contextId") and context_id != message["contextId"]:
            raise ValidationError("message contextId does not match requested contextId")
        context = requested_context or _opaque_id("ctx")
        fingerprint = _request_hash(principal, message, metadata, requested_context)

        extension = (metadata or {}).get(EXTENSION_URI)
        try:
            task_api.validate_extension("taskMetadata", extension)
        except task_api.ExtensionValidationError as error:
            raise ValidationError("invalid OC Task metadata: %s" % error) from error

        now = self._clock()
        task_id = _opaque_id("task")
        execution = extension.get("execution") or {}
        with self._transaction() as connection:
            existing = connection.execute(
                "SELECT task_id, request_hash FROM task_messages WHERE principal=? AND message_id=?",
                (principal, message_id),
            ).fetchone()
            if existing is not None:
                if existing["request_hash"] != fingerprint:
                    raise Conflict("messageId was already used with different content")
                return self._row_task(connection, existing["task_id"], history_length=1)

            dependency_ids = self._dependency_ids(extension.get("dependencyTaskRefs") or [])
            dependency_rows = []
            for dependency_id in dependency_ids:
                dependency = self._task_row(connection, dependency_id)
                if dependency["project_ref"] != extension["projectRef"]:
                    raise ValidationError("Task dependencies must belong to the same project")
                dependency_rows.append(dependency)
            graph = {}
            for edge in connection.execute(
                    "SELECT task_id,depends_on_task_id FROM task_dependencies").fetchall():
                graph.setdefault("task://" + edge["task_id"], []).append(
                    "task://" + edge["depends_on_task_id"])
            graph["task://" + task_id] = list(extension.get("dependencyTaskRefs") or [])
            try:
                task_api.validate_dependency_graph(graph)
            except task_api.ExtensionValidationError as error:
                raise ValidationError("invalid Task dependency graph: %s" % error) from error
            initial_state, status_message = self._initial_status(
                task_id, context, extension, dependency_rows)
            candidate = {
                "id": task_id,
                "contextId": context,
                "status": {"state": initial_state, "message": status_message, "timestamp": now},
                "metadata": metadata,
            }
            contract_errors = task_api.validate_task_document(candidate)
            if contract_errors:
                raise ValidationError("invalid Task: %s" % "; ".join(contract_errors))

            connection.execute(
                "INSERT INTO tasks(id,context_id,state,status_message,status_timestamp,metadata,project_ref,"
                "assigned_agent_ref,coordinator_ref,backend_ref,revision,created_at,updated_at,terminal_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,1,?,?,NULL)",
                (
                    task_id, context, initial_state, _json(status_message), now, _json(metadata),
                    extension["projectRef"], extension["assignedAgentRef"], extension.get("coordinatorRef"),
                    execution.get("backendRef"), now, now,
                ),
            )
            connection.execute(
                "INSERT INTO task_messages(message_id,principal,task_id,context_id,role,parts,metadata,"
                "extensions,reference_task_ids,request_hash,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (
                    message_id, principal, task_id, context, message["role"], _json(message["parts"]),
                    _json(message.get("metadata")) if "metadata" in message else None,
                    _json(message.get("extensions") or []),
                    _json(message.get("referenceTaskIds") or []), fingerprint, now,
                ),
            )
            for dependency_id in dependency_ids:
                connection.execute(
                    "INSERT INTO task_dependencies(task_id,depends_on_task_id) VALUES(?,?)",
                    (task_id, dependency_id),
                )
            if execution.get("backendRef"):
                connection.execute(
                    "INSERT INTO task_bindings(task_id,backend_ref,native_ref,cursor,state,revision,updated_at) "
                    "VALUES(?,?,NULL,NULL,'pending',1,?)",
                    (task_id, execution["backendRef"], now),
                )
            self._event(connection, task_id, "task-created", {"principal": principal, "revision": 1}, now)
            return self._row_task(connection, task_id, history_length=1)

    @staticmethod
    def _dependency_ids(refs):
        ids = []
        for ref in refs:
            if not isinstance(ref, str) or not ref.startswith("task://"):
                raise ValidationError("dependencyTaskRefs must contain task:// refs")
            task_id = ref[len("task://"):]
            if not task_id or task_id in ids:
                raise ValidationError("dependencyTaskRefs must be unique non-empty refs")
            ids.append(task_id)
        return ids

    def _initial_status(self, task_id, context_id, extension, dependency_rows):
        failed = [row for row in dependency_rows if row["state"] in {
            "TASK_STATE_FAILED", "TASK_STATE_CANCELED", "TASK_STATE_REJECTED"}]
        waiting = [row for row in dependency_rows if row["state"] != "TASK_STATE_COMPLETED"]
        if failed:
            return "TASK_STATE_INPUT_REQUIRED", self._status_message(
                task_id, context_id, "A dependency did not complete.", "unknown", None,
                "dependency-failed", None)
        if waiting:
            return "TASK_STATE_SUBMITTED", self._status_message(
                task_id, context_id, "Waiting for dependencies.", "none", None,
                "waiting-dependency", None)
        assigned = extension["assignedAgentRef"]
        if (extension.get("execution") or {}).get("backendRef"):
            return "TASK_STATE_SUBMITTED", self._status_message(
                task_id, context_id, "Waiting for execution backend binding.",
                "agent", assigned, "waiting-backend",
                {"actor": "agent", "label": "Bind execution backend",
                 "guide": "The Task runtime will recover or create the native execution binding."})
        return "TASK_STATE_SUBMITTED", self._status_message(
            task_id, context_id, "Task submitted.", "agent", assigned, "queued",
            {"actor": "agent", "label": "Claim task",
             "guide": "Claim the Task before reporting progress or artifacts."})

    @staticmethod
    def _status_message(task_id, context_id, text, holder_kind, holder_ref, substate, next_action):
        holder = {"kind": holder_kind}
        if holder_ref is not None:
            holder["ref"] = holder_ref
        extension = {"holder": holder, "substate": substate}
        if next_action is not None:
            extension["nextAction"] = next_action
        message = {
            "messageId": _opaque_id("msg"),
            "taskId": task_id,
            "contextId": context_id,
            "role": "ROLE_AGENT",
            "parts": [{"text": text}],
            "metadata": {EXTENSION_URI: extension},
        }
        core_errors = task_api.validate_core_document("Message", message)
        if core_errors:
            raise ValidationError("invalid Task status Message: %s" % "; ".join(core_errors))
        try:
            task_api.validate_extension_placement("TaskStatusMessage", message)
        except task_api.ExtensionValidationError as error:
            raise ValidationError("invalid Task status metadata: %s" % error) from error
        return message

    def transition(self, task_id, new_state, expected_revision, message, actor="system", kind="status-updated"):
        now = self._clock()
        with self._transaction() as connection:
            row = self._task_row(connection, task_id)
            self._validate_status_message(row, message)
            self._apply_status(connection, row, new_state, message, expected_revision, actor, kind, now)
            return self._row_task(connection, task_id)

    @staticmethod
    def _validate_status_message(row, message):
        errors = task_api.validate_core_document("Message", message)
        if errors:
            raise ValidationError("invalid status Message: %s" % "; ".join(errors))
        if message.get("taskId") != row["id"] or message.get("contextId") != row["context_id"]:
            raise ValidationError("status Message task/context does not match the Task")
        try:
            task_api.validate_extension_placement("TaskStatusMessage", message)
        except task_api.ExtensionValidationError as error:
            raise ValidationError("invalid status Message metadata: %s" % error) from error

    def _apply_status(self, connection, row, new_state, message, expected_revision, actor, kind, now,
                      refresh_dependents=True):
        if new_state not in TASK_STATES:
            raise ValidationError("unknown Task state")
        if row["revision"] != expected_revision:
            raise Conflict("Task revision changed")
        old_state = row["state"]
        if old_state in TERMINAL_STATES:
            raise Conflict("terminal Task is immutable")
        if new_state != old_state and new_state not in _TRANSITIONS.get(old_state, frozenset()):
            raise Conflict("Task state transition %s -> %s is not allowed" % (old_state, new_state))
        if new_state == "TASK_STATE_WORKING" and row["backend_ref"] is not None:
            binding = connection.execute(
                "SELECT state FROM task_bindings WHERE task_id=? AND backend_ref=?",
                (row["id"], row["backend_ref"]),
            ).fetchone()
            if binding is None or binding["state"] != "bound":
                raise Conflict("backend-bound Task cannot enter WORKING before binding is bound")
        terminal_at = now if new_state in TERMINAL_STATES else None
        cursor = connection.execute(
            "UPDATE tasks SET state=?,status_message=?,status_timestamp=?,revision=revision+1,"
            "updated_at=?,terminal_at=? WHERE id=? AND revision=?",
            (new_state, _json(message) if message is not None else None, now, now, terminal_at,
             row["id"], expected_revision),
        )
        if cursor.rowcount != 1:
            raise Conflict("Task revision changed")
        revision = expected_revision + 1
        self._event(connection, row["id"], kind, {
            "actor": actor, "from": old_state, "to": new_state, "revision": revision}, now)
        if new_state in TERMINAL_STATES and refresh_dependents:
            self._refresh_dependents(connection, row["id"], now)
        return revision

    def _refresh_dependents(self, connection, dependency_id, now):
        dependents = connection.execute(
            "SELECT t.* FROM tasks t JOIN task_dependencies d ON d.task_id=t.id "
            "WHERE d.depends_on_task_id=?", (dependency_id,)
        ).fetchall()
        for dependent in dependents:
            if dependent["state"] in TERMINAL_STATES or dependent["state"] == "TASK_STATE_WORKING":
                continue
            states = [row[0] for row in connection.execute(
                "SELECT t.state FROM tasks t JOIN task_dependencies d ON d.depends_on_task_id=t.id "
                "WHERE d.task_id=?", (dependent["id"],)
            ).fetchall()]
            metadata = _decode(dependent["metadata"], {})[EXTENSION_URI]
            if any(state in {"TASK_STATE_FAILED", "TASK_STATE_CANCELED", "TASK_STATE_REJECTED"}
                   for state in states):
                state = "TASK_STATE_INPUT_REQUIRED"
                message = self._status_message(
                    dependent["id"], dependent["context_id"], "A dependency did not complete.",
                    "unknown", None, "dependency-failed", None)
            elif states and all(state == "TASK_STATE_COMPLETED" for state in states):
                state = "TASK_STATE_SUBMITTED"
                assigned = metadata["assignedAgentRef"]
                if (metadata.get("execution") or {}).get("backendRef"):
                    message = self._status_message(
                        dependent["id"], dependent["context_id"],
                        "Dependencies completed; waiting for execution backend binding.",
                        "agent", assigned, "waiting-backend",
                        {"actor": "agent", "label": "Bind execution backend",
                         "guide": "The Task runtime will recover or create the native binding."})
                else:
                    message = self._status_message(
                        dependent["id"], dependent["context_id"], "Dependencies completed.",
                        "agent", assigned, "queued",
                        {"actor": "agent", "label": "Claim task",
                         "guide": "All dependencies completed; claim the Task."})
            else:
                continue
            if state == dependent["state"] and _decode(dependent["status_message"], {}) == message:
                continue
            self._apply_status(
                connection, dependent, state, message, dependent["revision"], "dependency-runtime",
                "dependency-refreshed", now, refresh_dependents=False)

    @staticmethod
    def _lease_digest(attempt_id, lease_token):
        return hashlib.sha256((attempt_id + "\0" + lease_token).encode("utf-8")).hexdigest()

    @staticmethod
    def _substate(row):
        message = _decode(row["status_message"], {})
        return (((message.get("metadata") or {}).get(EXTENSION_URI) or {}).get("substate"))

    def _verify_attempt(self, connection, task_row, attempt_id, lease_token, expected_revision):
        if task_row["revision"] != expected_revision:
            raise Conflict("Task revision changed")
        attempt = connection.execute(
            "SELECT * FROM task_attempts WHERE id=? AND task_id=?", (attempt_id, task_row["id"])
        ).fetchone()
        if attempt is None or attempt["state"] != "active":
            raise Conflict("Task attempt is no longer active")
        expected_hash = self._lease_digest(attempt_id, lease_token)
        if not hmac.compare_digest(attempt["lease_hash"], expected_hash):
            raise Conflict("Task attempt lease is invalid")
        if task_row["backend_ref"] is None:
            expires = _parse_time(attempt["heartbeat_at"]) + datetime.timedelta(seconds=ATTEMPT_LEASE_TTL_SEC)
            if _parse_time(self._clock()) >= expires:
                raise Conflict("Task attempt lease expired")
        return attempt

    def claim(self, task_id, executor_ref, hand_ref, surface_ref, expected_revision):
        executor_ref = str(executor_ref or "").strip()
        hand_ref = str(hand_ref or "").strip()
        surface_ref = str(surface_ref or "").strip()
        if not hand_ref.startswith("hand://") or not surface_ref.startswith(hand_ref + "/"):
            raise ValidationError("direct Task claim requires a matching handRef/surfaceRef")
        now = self._clock()
        with self._transaction() as connection:
            row = self._task_row(connection, task_id)
            metadata = _decode(row["metadata"], {})[EXTENSION_URI]
            if metadata.get("assignedAgentRef") != executor_ref:
                raise TaskNotFound("Task not found")
            if row["revision"] != expected_revision:
                raise Conflict("Task revision changed")
            if row["state"] in TERMINAL_STATES:
                raise Conflict("terminal Task is immutable")
            active = connection.execute(
                "SELECT id FROM task_attempts WHERE task_id=? AND state='active'", (task_id,)
            ).fetchone()
            if active is not None:
                raise Conflict("Task already has an active attempt")
            dependency_states = [item[0] for item in connection.execute(
                "SELECT t.state FROM tasks t JOIN task_dependencies d ON d.depends_on_task_id=t.id "
                "WHERE d.task_id=?", (task_id,)
            ).fetchall()]
            if any(state != "TASK_STATE_COMPLETED" for state in dependency_states):
                raise Conflict("Task dependencies are not completed")
            if row["state"] == "TASK_STATE_WORKING" and self._substate(row) != "stalled":
                raise Conflict("WORKING Task can only be reclaimed from stalled")
            if row["state"] not in ("TASK_STATE_SUBMITTED", "TASK_STATE_WORKING"):
                raise Conflict("Task is not claimable")

            attempt_id = _opaque_id("attempt")
            lease_token = secrets.token_urlsafe(32)
            connection.execute(
                "INSERT INTO task_attempts(id,task_id,executor_ref,hand_ref,state,lease_hash,revision,started_at,"
                "heartbeat_at,ended_at,outcome) VALUES(?,?,?,?,'active',?,1,?,?,NULL,NULL)",
                (attempt_id, task_id, executor_ref, hand_ref,
                 self._lease_digest(attempt_id, lease_token), now, now),
            )
            message = self._status_message(
                task_id, row["context_id"], "Task claimed.", "agent", executor_ref, "unknown",
                {"actor": "agent", "label": "Report progress",
                 "guide": "Heartbeat the attempt and report evidence before completing.",
                 "surfaceRef": surface_ref})
            revision = self._apply_status(
                connection, row, "TASK_STATE_WORKING", message, expected_revision,
                executor_ref, "attempt-claimed", now)
            return {
                "task": self._row_task(connection, task_id),
                "attemptId": attempt_id,
                "handRef": hand_ref,
                "leaseToken": lease_token,
                "attemptRevision": 1,
                "revision": revision,
                "heartbeatSec": ATTEMPT_HEARTBEAT_SEC,
                "leaseTtlSec": ATTEMPT_LEASE_TTL_SEC,
            }

    def heartbeat(self, task_id, attempt_id, lease_token, expected_revision,
                  expected_attempt_revision):
        now = self._clock()
        with self._transaction() as connection:
            row = self._task_row(connection, task_id)
            attempt = self._verify_attempt(connection, row, attempt_id, lease_token, expected_revision)
            if attempt["revision"] != expected_attempt_revision:
                raise Conflict("Task attempt revision changed")
            cursor = connection.execute(
                "UPDATE task_attempts SET heartbeat_at=?,revision=revision+1 "
                "WHERE id=? AND state='active' AND revision=?",
                (now, attempt_id, expected_attempt_revision),
            )
            if cursor.rowcount != 1:
                raise Conflict("Task attempt revision changed")
            return {
                "attemptId": attempt_id,
                "attemptRevision": expected_attempt_revision + 1,
                "revision": row["revision"],
                "heartbeatAt": now,
            }

    def report(self, task_id, attempt_id, lease_token, expected_revision,
               expected_attempt_revision, state, message):
        if state not in {"TASK_STATE_WORKING", "TASK_STATE_INPUT_REQUIRED", "TASK_STATE_AUTH_REQUIRED"}:
            raise ValidationError("report state must be WORKING, INPUT_REQUIRED, or AUTH_REQUIRED")
        now = self._clock()
        with self._transaction() as connection:
            row = self._task_row(connection, task_id)
            attempt = self._verify_attempt(connection, row, attempt_id, lease_token, expected_revision)
            if attempt["revision"] != expected_attempt_revision:
                raise Conflict("Task attempt revision changed")
            self._validate_status_message(row, message)
            updated_attempt = connection.execute(
                "UPDATE task_attempts SET heartbeat_at=?,revision=revision+1 "
                "WHERE id=? AND state='active' AND revision=?",
                (now, attempt_id, expected_attempt_revision),
            )
            if updated_attempt.rowcount != 1:
                raise Conflict("Task attempt revision changed")
            revision = self._apply_status(
                connection, row, state, message, expected_revision, attempt["executor_ref"],
                "attempt-reported", now)
            self._append_message(connection, attempt["executor_ref"], row, message, now)
            return {"task": self._row_task(connection, task_id), "revision": revision,
                    "attemptRevision": expected_attempt_revision + 1}

    @staticmethod
    def _append_message(connection, principal, task_row, message, now):
        fingerprint = hashlib.sha256(_json(message).encode("utf-8")).hexdigest()
        existing = connection.execute(
            "SELECT request_hash FROM task_messages WHERE principal=? AND message_id=?",
            (principal, message["messageId"]),
        ).fetchone()
        if existing is not None:
            if existing["request_hash"] != fingerprint:
                raise Conflict("messageId was already used with different content")
            return False
        connection.execute(
            "INSERT INTO task_messages(message_id,principal,task_id,context_id,role,parts,metadata,"
            "extensions,reference_task_ids,request_hash,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (message["messageId"], principal, task_row["id"], task_row["context_id"], message["role"],
             _json(message["parts"]), _json(message.get("metadata")) if "metadata" in message else None,
             _json(message.get("extensions") or []), _json(message.get("referenceTaskIds") or []),
             fingerprint, now),
        )
        return True

    def add_artifact(self, task_id, attempt_id, lease_token, expected_revision,
                     expected_attempt_revision, artifact, allow_inline=False):
        errors = task_api.validate_core_document("Artifact", artifact)
        if errors:
            raise ValidationError("invalid Artifact: %s" % "; ".join(errors))
        if not allow_inline:
            for part in artifact["parts"]:
                if set(part) - {"url", "filename", "mediaType", "metadata"} or "url" not in part:
                    raise NotAllowed("Artifact bodies must use URL/ref Parts by default")
                parsed = urllib.parse.urlsplit(part["url"])
                if parsed.scheme not in _ARTIFACT_REF_SCHEMES:
                    raise NotAllowed("Artifact URL/ref scheme is not allowed")
        encoded = _json(artifact).encode("utf-8")
        if len(encoded) > MAX_ARTIFACT_BYTES:
            raise ValidationError("Artifact exceeds the per-artifact size limit")
        now = self._clock()
        with self._transaction() as connection:
            row = self._task_row(connection, task_id)
            attempt = self._verify_attempt(connection, row, attempt_id, lease_token, expected_revision)
            if attempt["revision"] != expected_attempt_revision:
                raise Conflict("Task attempt revision changed")
            updated_attempt = connection.execute(
                "UPDATE task_attempts SET heartbeat_at=?,revision=revision+1 "
                "WHERE id=? AND state='active' AND revision=?",
                (now, attempt_id, expected_attempt_revision),
            )
            if updated_attempt.rowcount != 1:
                raise Conflict("Task attempt revision changed")
            existing = connection.execute(
                "SELECT * FROM task_artifacts WHERE task_id=? AND artifact_id=?",
                (task_id, artifact["artifactId"]),
            ).fetchone()
            if existing is not None:
                if self._artifact_from_row(existing) != artifact:
                    raise Conflict("artifactId was already used with different content")
                return {"task": self._row_task(connection, task_id, include_artifacts=True),
                    "revision": row["revision"],
                    "attemptRevision": expected_attempt_revision + 1, "deduped": True}
            rows = connection.execute(
                "SELECT parts_or_refs,metadata,name,description FROM task_artifacts WHERE task_id=?",
                (task_id,),
            ).fetchall()
            if len(rows) >= MAX_TASK_ARTIFACTS:
                raise ValidationError("Task has too many Artifacts")
            total = sum(len(_json({
                "parts": _decode(item["parts_or_refs"], []),
                "metadata": _decode(item["metadata"]),
                "name": item["name"],
                "description": item["description"],
            }).encode("utf-8")) for item in rows)
            if total + len(encoded) > MAX_TASK_ARTIFACT_BYTES:
                raise ValidationError("Task Artifacts exceed the total size limit")
            cursor = connection.execute(
                "UPDATE tasks SET revision=revision+1,updated_at=? WHERE id=? AND revision=?",
                (now, task_id, expected_revision),
            )
            if cursor.rowcount != 1:
                raise Conflict("Task revision changed")
            connection.execute(
                "INSERT INTO task_artifacts(task_id,artifact_id,name,description,parts_or_refs,metadata,"
                "created_at) VALUES(?,?,?,?,?,?,?)",
                (task_id, artifact["artifactId"], artifact.get("name"), artifact.get("description"),
                 _json(artifact["parts"]), _json(artifact.get("metadata"))
                 if "metadata" in artifact else None, now),
            )
            self._event(connection, task_id, "artifact-added", {
                "actor": attempt["executor_ref"], "artifactId": artifact["artifactId"],
                "revision": expected_revision + 1}, now)
            return {"task": self._row_task(connection, task_id, include_artifacts=True),
                    "revision": expected_revision + 1,
                    "attemptRevision": expected_attempt_revision + 1, "deduped": False}

    def complete(self, task_id, attempt_id, lease_token, expected_revision,
                 expected_attempt_revision, state="TASK_STATE_COMPLETED", text=None):
        if state not in {"TASK_STATE_COMPLETED", "TASK_STATE_FAILED"}:
            raise ValidationError("attempt completion must be COMPLETED or FAILED")
        now = self._clock()
        with self._transaction() as connection:
            row = self._task_row(connection, task_id)
            attempt = self._verify_attempt(connection, row, attempt_id, lease_token, expected_revision)
            if attempt["revision"] != expected_attempt_revision:
                raise Conflict("Task attempt revision changed")
            message = self._status_message(
                task_id, row["context_id"], text or ("Task completed." if state == "TASK_STATE_COMPLETED"
                                                       else "Task failed."),
                "none", None, "unknown", None)
            updated_attempt = connection.execute(
                "UPDATE task_attempts SET state='closed',ended_at=?,outcome=?,revision=revision+1 "
                "WHERE id=? AND state='active' AND revision=?",
                (now, state, attempt_id, expected_attempt_revision),
            )
            if updated_attempt.rowcount != 1:
                raise Conflict("Task attempt revision changed")
            revision = self._apply_status(
                connection, row, state, message, expected_revision, attempt["executor_ref"],
                "attempt-completed", now)
            return {"task": self._row_task(connection, task_id, include_artifacts=True),
                    "revision": revision, "attemptRevision": expected_attempt_revision + 1}

    def cancel(self, task_id, actor, reason=None, expected_revision=None):
        now = self._clock()
        with self._transaction() as connection:
            row = self._task_row(connection, task_id)
            revision = row["revision"] if expected_revision is None else expected_revision
            connection.execute(
                "UPDATE task_attempts SET state='closed',ended_at=?,outcome='canceled',revision=revision+1 "
                "WHERE task_id=? AND state='active'", (now, task_id),
            )
            message = self._status_message(
                task_id, row["context_id"], reason or "Task canceled.",
                "none", None, "unknown", None)
            updated = self._apply_status(
                connection, row, "TASK_STATE_CANCELED", message, revision, actor, "task-canceled", now)
            return {"task": self._row_task(connection, task_id), "revision": updated}

    def reclaim(self, task_id, actor, reason, expected_revision):
        now = self._clock()
        with self._transaction() as connection:
            row = self._task_row(connection, task_id)
            if row["backend_ref"] is not None:
                raise NotAllowed("backend-bound Tasks use backend stall authority")
            active = connection.execute(
                "SELECT * FROM task_attempts WHERE task_id=? AND state='active'", (task_id,)
            ).fetchone()
            if active is None:
                raise Conflict("Task has no active attempt")
            connection.execute(
                "UPDATE task_attempts SET state='closed',ended_at=?,outcome='reclaimed',revision=revision+1 "
                "WHERE id=? AND state='active'", (now, active["id"]),
            )
            message = self._status_message(
                task_id, row["context_id"], reason, "agent", row["assigned_agent_ref"], "stalled",
                {"actor": "agent", "label": "Recover task",
                 "guide": "Claim a new attempt after reviewing the previous evidence."})
            revision = self._apply_status(
                connection, row, "TASK_STATE_WORKING", message, expected_revision,
                actor, "attempt-reclaimed", now)
            return {"task": self._row_task(connection, task_id), "revision": revision,
                    "closedAttemptId": active["id"]}

    def reclaim_expired(self, now=None):
        current = now or self._clock()
        current_dt = _parse_time(current)
        reclaimed = []
        with self._transaction() as connection:
            attempts = connection.execute(
                "SELECT a.*,t.* FROM task_attempts a JOIN tasks t ON t.id=a.task_id "
                "WHERE a.state='active' AND t.backend_ref IS NULL"
            ).fetchall()
            for joined in attempts:
                if current_dt < _parse_time(joined["heartbeat_at"]) + datetime.timedelta(
                        seconds=ATTEMPT_LEASE_TTL_SEC):
                    continue
                task_id = joined["task_id"]
                row = self._task_row(connection, task_id)
                if row["state"] in TERMINAL_STATES:
                    continue
                connection.execute(
                    "UPDATE task_attempts SET state='closed',ended_at=?,outcome='expired',revision=revision+1 "
                    "WHERE id=? AND state='active'", (current, joined["id"]),
                )
                message = self._status_message(
                    task_id, row["context_id"], "Task attempt lease expired.",
                    "agent", row["assigned_agent_ref"], "stalled",
                    {"actor": "agent", "label": "Recover task",
                     "guide": "Review evidence and claim a new attempt; expiry does not imply failure."})
                self._apply_status(
                    connection, row, "TASK_STATE_WORKING", message, row["revision"],
                    "lease-runtime", "attempt-expired", current)
                reclaimed.append(task_id)
        return {"reclaimed": reclaimed, "count": len(reclaimed)}

    def events(self, task_id, after_seq=0, limit=200):
        try:
            maximum = int(limit)
            after = int(after_seq)
        except (TypeError, ValueError) as error:
            raise ValidationError("event cursor and limit must be integers") from error
        if maximum < 1 or maximum > 1000 or after < 0:
            raise ValidationError("event cursor or limit is outside its allowed range")
        connection = self._connect()
        try:
            self._task_row(connection, task_id)
            rows = connection.execute(
                "SELECT * FROM task_events WHERE task_id=? AND seq>? ORDER BY seq LIMIT ?",
                (task_id, after, maximum),
            ).fetchall()
            return [{"seq": row["seq"], "taskId": row["task_id"], "kind": row["kind"],
                     "payload": _decode(row["payload"], {}), "createdAt": row["created_at"]}
                    for row in rows]
        finally:
            connection.close()

    def get_binding(self, task_id, backend_ref):
        connection = self._connect()
        try:
            self._task_row(connection, task_id)
            row = connection.execute(
                "SELECT * FROM task_bindings WHERE task_id=? AND backend_ref=?", (task_id, backend_ref)
            ).fetchone()
            if row is None:
                raise TaskNotFound("Task binding not found")
            return dict(row)
        finally:
            connection.close()

    def submit_binding(self, task_id, backend_ref, submitter):
        """Serialize one recoverable native submission across Brain processes.

        The callback runs while this Store holds ``BEGIN IMMEDIATE``. If the
        process dies after the native commit, SQLite rolls this transaction
        back and the next caller recovers by the backend's durable marker.
        """
        now = self._clock()
        with self._transaction() as connection:
            task_row = self._task_row(connection, task_id)
            binding = connection.execute(
                "SELECT * FROM task_bindings WHERE task_id=? AND backend_ref=?",
                (task_id, backend_ref),
            ).fetchone()
            if binding is None:
                raise TaskNotFound("Task binding not found")
            if binding["state"] in ("bound", "detached"):
                return {"task": self._row_task(connection, task_id),
                        "binding": dict(binding)}
            if task_row["state"] in TERMINAL_STATES:
                connection.execute(
                    "UPDATE task_bindings SET state='detached',revision=revision+1,updated_at=? "
                    "WHERE task_id=? AND backend_ref=? AND revision=?",
                    (now, task_id, backend_ref, binding["revision"]),
                )
                self._event(connection, task_id, "binding-updated", {
                    "backendRef": backend_ref, "state": "detached",
                    "revision": binding["revision"] + 1}, now)
                return {"task": self._row_task(connection, task_id),
                        "binding": self.get_binding_in_transaction(
                            connection, task_id, backend_ref)}

            if binding["state"] == "failed":
                if binding["native_ref"] is not None:
                    return {"task": self._row_task(connection, task_id),
                            "binding": dict(binding)}
                connection.execute(
                    "UPDATE task_bindings SET state='pending',revision=revision+1,updated_at=? "
                    "WHERE task_id=? AND backend_ref=? AND revision=?",
                    (now, task_id, backend_ref, binding["revision"]),
                )
                self._event(connection, task_id, "binding-updated", {
                    "backendRef": backend_ref, "state": "pending",
                    "revision": binding["revision"] + 1}, now)
                binding = connection.execute(
                    "SELECT * FROM task_bindings WHERE task_id=? AND backend_ref=?",
                    (task_id, backend_ref),
                ).fetchone()

            submission = submitter(self._row_task(connection, task_id), dict(binding)) or {}
            state = submission.get("state")
            native_ref = submission.get("nativeRef")
            cursor = submission.get("cursor")
            if state not in ("bound", "unknown", "failed"):
                raise ValidationError("binding submitter must return bound, unknown, or failed")
            if state == "bound" and not native_ref:
                raise ValidationError("bound Task binding requires nativeRef")
            if state == binding["state"]:
                result = {"task": self._row_task(connection, task_id),
                          "binding": dict(binding)}
                if submission.get("error"):
                    result["error"] = str(submission["error"])[:200]
                return result
            if state not in _BINDING_TRANSITIONS[binding["state"]]:
                raise Conflict("Task binding transition %s -> %s is not allowed" % (
                    binding["state"], state))
            if native_ref is not None and binding["native_ref"] not in (None, native_ref):
                raise Conflict("Task binding native identity is immutable")
            try:
                updated = connection.execute(
                    "UPDATE task_bindings SET state=?,native_ref=?,cursor=?,revision=revision+1,"
                    "updated_at=? WHERE task_id=? AND backend_ref=? AND revision=?",
                    (state, native_ref or binding["native_ref"], cursor or binding["cursor"], now,
                     task_id, backend_ref, binding["revision"]),
                )
            except sqlite3.IntegrityError as error:
                raise Conflict("backend native identity is already bound") from error
            if updated.rowcount != 1:
                raise Conflict("Task binding revision changed")
            self._event(connection, task_id, "binding-updated", {
                "backendRef": backend_ref, "state": state,
                "revision": binding["revision"] + 1}, now)
            result = {"task": self._row_task(connection, task_id),
                      "binding": self.get_binding_in_transaction(
                          connection, task_id, backend_ref)}
            if submission.get("error"):
                result["error"] = str(submission["error"])[:200]
            return result

    def update_binding(self, task_id, backend_ref, state, expected_revision, native_ref=None, cursor=None):
        if state not in BINDING_STATES:
            raise ValidationError("unknown Task binding state")
        now = self._clock()
        with self._transaction() as connection:
            row = connection.execute(
                "SELECT * FROM task_bindings WHERE task_id=? AND backend_ref=?", (task_id, backend_ref)
            ).fetchone()
            if row is None:
                raise TaskNotFound("Task binding not found")
            if row["revision"] != expected_revision:
                raise Conflict("Task binding revision changed")
            if state not in _BINDING_TRANSITIONS[row["state"]]:
                raise Conflict("Task binding transition %s -> %s is not allowed" % (row["state"], state))
            effective_native_ref = row["native_ref"] if native_ref is None else native_ref
            effective_cursor = row["cursor"] if cursor is None else cursor
            if row["native_ref"] is not None and effective_native_ref != row["native_ref"]:
                raise Conflict("Task binding native identity is immutable")
            if state == "pending" and effective_native_ref is not None:
                raise Conflict("a binding with native identity cannot return to pending")
            if state == "bound" and not effective_native_ref:
                raise ValidationError("bound Task binding requires native_ref")
            try:
                updated = connection.execute(
                    "UPDATE task_bindings SET state=?,native_ref=?,cursor=?,revision=revision+1,updated_at=? "
                    "WHERE task_id=? AND backend_ref=? AND revision=?",
                    (state, effective_native_ref, effective_cursor, now,
                     task_id, backend_ref, expected_revision),
                )
            except sqlite3.IntegrityError as error:
                raise Conflict("backend native identity is already bound") from error
            if updated.rowcount != 1:
                raise Conflict("Task binding revision changed")
            self._event(connection, task_id, "binding-updated", {
                "backendRef": backend_ref, "state": state, "revision": expected_revision + 1}, now)
            return self.get_binding_in_transaction(connection, task_id, backend_ref)

    def apply_backend_observation(self, task_id, backend_ref, expected_revision,
                                  expected_binding_revision, state, message,
                                  cursor=None, evidence_refs=(), attempt=None):
        """Atomically advance Task status and backend sync cursor.

        Native Card/Run state remains backend authority. This method only writes
        the Brain-owned Task projection and binding cursor under independent CAS
        guards; it never writes native backend state.
        """
        refs = []
        for value in evidence_refs or ():
            ref = str(value or "").strip()
            if not ref or "://" not in ref or len(ref) > 2048 or any(ch.isspace() for ch in ref):
                raise ValidationError("backend evidence_refs must be bounded semantic refs")
            if ref not in refs:
                refs.append(ref)
        now = self._clock()
        with self._transaction() as connection:
            task_row = self._task_row(connection, task_id)
            binding = connection.execute(
                "SELECT * FROM task_bindings WHERE task_id=? AND backend_ref=?",
                (task_id, backend_ref),
            ).fetchone()
            if binding is None:
                raise TaskNotFound("Task binding not found")
            if binding["state"] != "bound" or not binding["native_ref"]:
                raise Conflict("Task binding is not bound")
            if binding["revision"] != expected_binding_revision:
                raise Conflict("Task binding revision changed")
            self._validate_status_message(task_row, message)

            if task_row["state"] in TERMINAL_STATES:
                if state != task_row["state"]:
                    raise Conflict("terminal Task is immutable")
                revision = task_row["revision"]
            else:
                revision = self._apply_status(
                    connection, task_row, state, message, expected_revision,
                    backend_ref, "backend-status-synced", now)

            updated = connection.execute(
                "UPDATE task_bindings SET cursor=?,revision=revision+1,updated_at=? "
                "WHERE task_id=? AND backend_ref=? AND revision=? AND state='bound'",
                (cursor, now, task_id, backend_ref, expected_binding_revision),
            )
            if updated.rowcount != 1:
                raise Conflict("Task binding revision changed")
            if attempt is not None:
                self._sync_backend_attempt(connection, task_id, attempt, now)
            self._event(connection, task_id, "backend-observed", {
                "backendRef": backend_ref,
                "nativeRef": binding["native_ref"],
                "cursor": cursor,
                "evidenceRefs": refs,
                "revision": revision,
                "bindingRevision": expected_binding_revision + 1,
                "attemptId": (attempt or {}).get("id"),
            }, now)
            return {
                "task": self._row_task(connection, task_id, include_artifacts=True),
                "binding": self.get_binding_in_transaction(connection, task_id, backend_ref),
            }

    @staticmethod
    def _sync_backend_attempt(connection, task_id, attempt, now):
        if (attempt or {}).get("closeActive") is True:
            connection.execute(
                "UPDATE task_attempts SET state='closed',heartbeat_at=?,ended_at=?,outcome=?,"
                "revision=revision+1 WHERE task_id=? AND state='active'",
                (now, now, (attempt or {}).get("outcome"), task_id),
            )
            return
        attempt_id = str((attempt or {}).get("id") or "").strip()
        executor_ref = str((attempt or {}).get("executorRef") or "").strip()
        hand_ref = str((attempt or {}).get("handRef") or "").strip() or None
        state = (attempt or {}).get("state")
        outcome = (attempt or {}).get("outcome")
        if not attempt_id or not executor_ref or state not in ("active", "closed"):
            raise ValidationError("backend attempt requires id/executorRef/active|closed")
        lease_hash = hashlib.sha256(("backend\0" + attempt_id).encode("utf-8")).hexdigest()
        existing = connection.execute(
            "SELECT * FROM task_attempts WHERE id=? AND task_id=?", (attempt_id, task_id)
        ).fetchone()
        if state == "active":
            connection.execute(
                "UPDATE task_attempts SET state='closed',ended_at=?,outcome='superseded',"
                "revision=revision+1 WHERE task_id=? AND state='active' AND id!=?",
                (now, task_id, attempt_id),
            )
            if existing is None:
                connection.execute(
                    "INSERT INTO task_attempts(id,task_id,executor_ref,hand_ref,state,lease_hash,revision,"
                    "started_at,heartbeat_at,ended_at,outcome) "
                    "VALUES(?,?,?,?,'active',?,1,?,?,NULL,NULL)",
                    (attempt_id, task_id, executor_ref, hand_ref, lease_hash, now, now),
                )
            elif existing["state"] == "active":
                connection.execute(
                    "UPDATE task_attempts SET heartbeat_at=?,revision=revision+1 WHERE id=?",
                    (now, attempt_id),
                )
            else:
                raise Conflict("closed backend attempt cannot become active")
            return
        if existing is None:
            connection.execute(
                "INSERT INTO task_attempts(id,task_id,executor_ref,hand_ref,state,lease_hash,revision,"
                "started_at,heartbeat_at,ended_at,outcome) "
                "VALUES(?,?,?,?,'closed',?,1,?,?,?,?)",
                (attempt_id, task_id, executor_ref, hand_ref, lease_hash, now, now, now, outcome),
            )
        elif existing["state"] == "active":
            connection.execute(
                "UPDATE task_attempts SET state='closed',heartbeat_at=?,ended_at=?,outcome=?,"
                "revision=revision+1 WHERE id=? AND state='active'",
                (now, now, outcome, attempt_id),
            )

    def attempts(self, task_id):
        connection = self._connect()
        try:
            self._task_row(connection, task_id)
            rows = connection.execute(
                "SELECT id,task_id,executor_ref,hand_ref,state,revision,started_at,heartbeat_at,ended_at,outcome "
                "FROM task_attempts WHERE task_id=? ORDER BY started_at,id", (task_id,)
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            connection.close()

    def make_status_message(self, task_id, text, holder_kind, holder_ref,
                            substate, next_action):
        task = self.get(task_id)
        return self._status_message(
            task_id, task["contextId"], text, holder_kind, holder_ref,
            substate, next_action)

    @staticmethod
    def get_binding_in_transaction(connection, task_id, backend_ref):
        row = connection.execute(
            "SELECT * FROM task_bindings WHERE task_id=? AND backend_ref=?", (task_id, backend_ref)
        ).fetchone()
        return dict(row)

    @staticmethod
    def _event(connection, task_id, kind, payload, created_at):
        connection.execute(
            "INSERT INTO task_events(task_id,kind,payload,created_at) VALUES(?,?,?,?)",
            (task_id, kind, _json(payload), created_at),
        )
