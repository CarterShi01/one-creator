#!/usr/bin/env bash
# e2e/runner/lib/producer.sh — 直接经 MCP 建可被自动 Runner 领取的卡,不经 persona/LLM。
#
# 全部 Zone-0(纯 MCP JSON-RPC,免费、无模型花费)。这条线没有 actor —— 生产者本来就该是
# 幂等的机器调用,不是人在打字。
#
# ★ 实测踩出来的真实链路(2026-08-12,直连生产 3-node 栈验证过):
#   workitem_create(单独调) 只会把根卡钉在 raw status=triage、assignee=null——
#   `work_next` 完全看不到它(automation_filtered 四项全 0,说明它连"被过滤掉"都算不上,
#   根本没进 ready_ids 现算集合)。必须紧接着调 `team_commit(workitem_ref=..., subtasks=[...])`
#   才会触发 `backlog_graph_writer.write_graph(mode="decompose")`,把根卡从 triage 提到
#   "todo"、子卡进 ready_ids。这条 triage→ready 的隐藏依赖没有写在 automation-runner.md
#   里,是这次建 producer.sh 时才实测出来的——留着当 R-axis 自己的一条发现,不是本文档的错。
#
# ★ 另一条实测坑(同一天):`work_signal` 不传 `runner_id` 时,即使 task_id/run_id 都对,
#   也会被 fencing 拒成 "run superseded"——`runner_id` 必须和 `work_next` 领卡时用的
#   完全一致,不是可选装饰。observe.sh 的 complete 帮助函数已经把这个坑焊死。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUNNER_DIR="$(cd "$HERE/.." && pwd)"
E2E_DIR="$(cd "$RUNNER_DIR/.." && pwd)"
# shellcheck disable=SC1091
source "$E2E_DIR/lib/common.sh"

R_HAND_REF="${OC_R_HAND_REF:-hand://cc-core}"
R_EXECUTOR="${OC_R_EXECUTOR:-claude-code}"
R_ASSIGNEE_ROLE="${OC_R_ASSIGNEE_ROLE:-dev}"

# producer_workitem <project> <title> <objective> <autonomy mode-a|mode-b>
#                   [request_id] [allowed_hand_refs_csv] [preferred_hand_refs_csv]
#                   [labels_json]
# 回显 workitem id(裸 id,不带 workitem:// 前缀)。
producer_workitem() {
  local project="$1" title="$2" objective="$3" autonomy="$4"
  local reqid="${5:-$(python3 -c 'import uuid;print(uuid.uuid4())')}"
  local allowed="${6:-$R_HAND_REF}" preferred="${7:-}"
  # `${8:-{}}` looks tempting but Bash parses the closing braces as
  # "parameter expansion + one literal }" when $8 is set.  That turned every
  # caller-supplied JSON object into invalid JSON and silently kept the low-risk
  # defaults.  Keep the fallback outside parameter expansion so labels survive
  # byte-for-byte.
  local labels_json="${8-}"
  [ -n "$labels_json" ] || labels_json='{}'
  python3 - "$project" "$title" "$objective" "$autonomy" "$reqid" "$allowed" "$preferred" "$labels_json" <<'PY'
import json, subprocess, sys
project, title, objective, autonomy, reqid, allowed_csv, preferred_csv, labels_json = sys.argv[1:9]
allowed = [item.strip() for item in allowed_csv.split(",") if item.strip()]
preferred = [item.strip() for item in preferred_csv.split(",") if item.strip()]
try:
    label_overrides = json.loads(labels_json)
except (TypeError, ValueError):
    label_overrides = {}
if not isinstance(label_overrides, dict):
    label_overrides = {}
labels = {"kind": "automation", "intent": "build", "source": "founder",
          "impact": "low", "urgency": "normal", "risk": "low",
          "horizon": "this-cycle", "tags": ["e2e-runner-axis"]}
labels.update(label_overrides)
args = {
    "request_id": reqid,
    "project_ref": "project://%s" % project,
    "title": title,
    "objective": objective,
    "success_criteria": ["e2e Runner 轴探针完成且可被观测到终态"],
    "labels": labels,
}
if autonomy:
    args["autonomy"] = autonomy
    args["execution_policy"] = {"allowed_hand_refs": allowed,
                                "preferred_hand_refs": preferred}
out = subprocess.run(
    ["python3", "e2e/lib/mcp_call.py", __import__("os").environ["EP_ORCH"],
     "workitem_create", json.dumps(args)],
    capture_output=True, text=True, cwd=__import__("os").environ.get("REPO_DIR", "."))
print(out.stdout, file=sys.stderr)
try:
    d = json.loads(out.stdout)
except Exception:
    print("", end="")
    sys.exit(0)
item = d.get("workitem") or d.get("entry") or {}
print(item.get("id") or "")
PY
}

# producer_stage <project> <workitem-id> <subtask_title> [assignee_role] [body_file]
# 把根卡从 triage 提到可被自动领取。回显三个字段(空格分隔):"<board> <root_card_id> <child_card_id>"。
# body_file(可选)给 worker 更详细的任务说明(比如显式"不要 push"这类边界)。
producer_stage() {
  local project="$1" wid="$2" title="$3" role="${4:-$R_ASSIGNEE_ROLE}" body_file="${5:-}"
  python3 - "$project" "$wid" "$title" "$role" "$body_file" <<'PY'
import json, os, subprocess, sys
project, wid, title, role, body_file = sys.argv[1:6]
subtask = {"title": title, "assignee": role}
if body_file and os.path.isfile(body_file):
    subtask["body"] = open(body_file, encoding="utf-8").read()
args = {"workitem_ref": "workitem://%s/%s" % (project, wid), "project": project,
        "subtasks": [subtask]}
out = subprocess.run(
    ["python3", "e2e/lib/mcp_call.py", os.environ["EP_ORCH"],
     "team_commit", json.dumps(args)],
    capture_output=True, text=True, cwd=os.environ.get("REPO_DIR", "."))
print(out.stdout, file=sys.stderr)
try:
    d = json.loads(out.stdout)
except Exception:
    print("  ")
    sys.exit(0)
print("%s %s %s" % (d.get("board") or "", d.get("root_id") or "", (d.get("ids") or [""])[0]))
PY
}

# producer_idempotency_key — 生成一个稳定周期 key(R0 用),同一小时内两次调用相同。
producer_idempotency_key() { date +%Y%m%d%H; }
