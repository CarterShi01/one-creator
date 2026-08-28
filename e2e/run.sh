#!/usr/bin/env bash
# run.sh — OC+CC end-to-end test runner.
#
#   ./run.sh dry                 run all bash-runnable (auto) cases, NO model spend  [default]
#   ./run.sh live                also run claude -p mock (live) cases — bills metered pool
#   ./run.sh llm                 run true-model journey cases — explicit, metered, headless gate respected
#   ./run.sh list                list registered cases
#   ./run.sh audit               assert CASES.md catalog ↔ runnable cases are in sync
#   ./run.sh record <id> <pass|fail|skip> <detail...>   record an operator-driven (browser) case
#   ./run.sh report [results.jsonl]                     render a markdown report
#   ./run.sh runner <zone0|online|full|endurance|list>   run unattended Runner axis
#   ./run.sh golden [--mode contract|full] [--journey all|hand|runner|resident]
#                                               run the three release-level user journeys
#
# Filters:  --surface <name>   --only <ID[,ID...]>   --tag <tag>
#
# COST: `live` flips team/.cc-allow-headless ON in $LIVE_HOME for the legacy mock batch and
# ALWAYS restores it OFF on exit (trap), and sets OC_E2E_ALLOW_CC=1 only for that
# window. `llm` does NOT flip that gate; true-model journeys run only after the
# operator has explicitly enabled it. dry mode can never invoke claude -p.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Preserve operator endpoint overrides before common.sh fills its localhost defaults.
E2E_INPUT_TS_IP="${OC_TS_IP-}"
E2E_INPUT_EP_ORCH="${OC_E2E_EP_ORCH-}"
E2E_INPUT_APP_BASE_URL="${OC_APP_BASE_URL-}"
source "$HERE/lib/common.sh"
source "$HERE/lib/webui.sh"

SUB="${1:-dry}"; shift || true
FILTER_SURFACE=""; FILTER_ONLY=""; FILTER_TAG=""
ARGS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --surface) FILTER_SURFACE="$2"; shift 2;;
    --only) FILTER_ONLY="$2"; shift 2;;
    --tag) FILTER_TAG="$2"; shift 2;;
    *) ARGS+=("$1"); shift;;
  esac
done

declare -A CASE_SCRIPT_OF=()
E2E_SUITE_SANDBOX=""

cleanup_suite_sandbox() {
  [ -z "$E2E_SUITE_SANDBOX" ] && return 0
  case "$E2E_SUITE_SANDBOX" in
    "${TMPDIR:-/tmp}"/oc-e2e-suite-*) rm -rf -- "$E2E_SUITE_SANDBOX" ;;
    *) err "refuse unsafe suite cleanup: $E2E_SUITE_SANDBOX" ;;
  esac
}

prepare_suite_sandbox() {
  [ -n "$E2E_SUITE_SANDBOX" ] && return 0
  E2E_SUITE_SANDBOX="$(mktemp -d "${TMPDIR:-/tmp}/oc-e2e-suite-XXXXXX")"
  export OC_E2E_SANDBOX_ROOT="$E2E_SUITE_SANDBOX" OC_E2E_ISOLATED_HOME=1
  if [ -d "$DEMO_DIR/.git" ]; then
    local sandbox_demo="$E2E_SUITE_SANDBOX/demo"
    git clone --quiet --no-hardlinks "$DEMO_DIR" "$sandbox_demo" || return
    git -C "$sandbox_demo" remote remove origin 2>/dev/null || true
    DEMO_DIR="$sandbox_demo"
    export DEMO_DIR OC_E2E_DEMO_DIR="$DEMO_DIR"
  fi
  export OC_E2E_HEADLESS_GATE="$E2E_SUITE_SANDBOX/.cc-allow-headless"
  [ "$E2E_MODE" = live ] && : > "$OC_E2E_HEADLESS_GATE"
  trap cleanup_suite_sandbox EXIT INT TERM
}

register_journey() {
  local id="$1" tags="$2" desc="$3" script="$4"
  [ -f "$script" ] || return 0
  CASE "$id" journey "$tags" "$desc"
  CASE_SCRIPT_OF[$id]="$script"
}

load_cases() {
  local f
  for f in "$HERE"/cases/*.sh; do [ -f "$f" ] && source "$f"; done
  register_journey J1 llm "/do 一句话 → 真模型预演(不点头落板)" "$HERE/journeys/j1-do-real-llm.sh"
  register_journey J2 auto "work-execution 读面契约(pending/next-preview/board,零花费)" "$HERE/journeys/work-read.sh"
  register_journey J3 auto "WorkItem 写闭环:area→project→create→read→cancel+receipt(隔离实例)" "$HERE/journeys/work-write.sh"
  register_journey J6 auto "项目边界闸:入口约束/注入/负例" "$HERE/journeys/j6-project-boundary.sh"
}

selected() {  # echo IDs passing the filters, in declared order
  local id
  for id in "${CASES_ORDER[@]}"; do
    [ -n "$FILTER_SURFACE" ] && [ "${CASE_SURFACE_OF[$id]}" != "$FILTER_SURFACE" ] && continue
    [ -n "$FILTER_TAG" ] && ! has_tag "${CASE_TAGS_OF[$id]}" "$FILTER_TAG" && continue
    if [ -n "$FILTER_ONLY" ]; then case ",$FILTER_ONLY," in *",$id,"*) ;; *) continue;; esac; fi
    echo "$id"
  done
}

run_one() {  # run_one <id> ; honors mode/tags
  local id="$1" tags="${CASE_TAGS_OF[$id]}"
  export CASE_ID="$id" CASE_SURFACE="${CASE_SURFACE_OF[$id]}" CASE_DESC="${CASE_DESC_OF[$id]}" CASE_TAGS="$tags"
  CASE_ERR=""
  if has_tag "$tags" browser; then
    warn "[$id] BROWSER — operator-driven; run via a-browser then: run.sh record $id pass|fail '<note>'"; _emit skip "operator-driven (a-browser); not auto-run"; return 0
  fi
  if has_tag "$tags" live && [ "$E2E_MODE" != "live" ]; then
    warn "[$id] LIVE-only — skipped in dry mode (needs claude -p mock)"; _emit skip "live-only (dry run)"; return 0
  fi
  if has_tag "$tags" llm && [ "$E2E_MODE" != "llm" ]; then
    warn "[$id] LLM-only — skipped unless run.sh llm is used (true model, metered)"
    _emit skip "llm-only (explicit true-model mode required)"
    return 0
  fi
  if has_tag "$tags" brain1 && [ "$E2E_MODE" != "live" ] && [ "${E2E_BRAIN1:-0}" != "1" ]; then
    warn "[$id] brain-① (cheap LKEAP, slow) — skipped in dry; enable with E2E_BRAIN1=1 or run live"; _emit skip "brain1 (dry, E2E_BRAIN1!=1)"; return 0
  fi
  info "[$id] ${CASE_DESC_OF[$id]}"
  if declare -F "tc_$id" >/dev/null 2>&1; then
    "tc_$id" || true
    return 0
  fi
  local script="${CASE_SCRIPT_OF[$id]:-}"
  if [ -n "$script" ]; then
    bash "$script"
    local rc=$?
    if [ "$rc" = 0 ]; then
      case_pass "journey script passed"
    elif [ "$rc" = 77 ]; then
      case_skip "journey prerequisites unavailable"
    else
      case_fail "journey script failed (rc=$rc)"
    fi
    return 0
  fi
  case_fail "registered case has no tc_$id and no journey script"
}

cmd_list() {
  load_cases
  printf "%-7s %-12s %-20s %s\n" ID SURFACE TAGS DESC
  local id; for id in $(selected); do
    printf "%-7s %-12s %-20s %s\n" "$id" "${CASE_SURFACE_OF[$id]}" "${CASE_TAGS_OF[$id]}" "${CASE_DESC_OF[$id]}"
  done
  echo; echo "total: $(selected | wc -l | tr -d ' ') cases"
}

cmd_audit() {  # consistency invariant: every CASES.md id ↔ a runnable tc_; and counts
  load_cases
  local md="$HERE/CASES.md" rc=0
  local declared; declared="$(printf '%s\n' "${CASES_ORDER[@]}" | sort -u)"
  # 退役用例以 ~~ID~~ 删除线行保留作历史(CC02/CC08/GV01/GV02/TM06/TM07…);审计跳过这些行,只比对在册的活用例。
  local in_md; in_md="$(grep -v '~~' "$md" | grep -oE '\b(PC|KB|CC|TM|CP|MEM|NB|RF|LN|KX|WF|RT|GV|AMB|EQ|DSC|BR)[0-9]{2}\b|\bJ[0-9]+\b' 2>/dev/null | sort -u)"
  info "audit: runnable=$(echo "$declared"|grep -c .) cataloged=$(echo "$in_md"|grep -c .)"
  local id
  for id in $declared; do grep -q "\b$id\b" "$md" 2>/dev/null || { err "audit: $id runnable but NOT in CASES.md"; rc=1; }; done
  for id in $in_md;   do grep -qx "$id" <<<"$declared" || { err "audit: $id in CASES.md but NO tc_$id"; rc=1; }; done
  [ "$rc" = 0 ] && ok "audit: catalog ↔ harness in sync" || err "audit: DRIFT (fix before commit)"
  info "audit: 闸 A —— M 轴命令覆盖(代码派生闭集 vs journeys/m*.sh 的 # uses: 声明)"
  python3 "$HERE/journeys/gate_command_coverage.py" || rc=1
  info "audit: 闸 B —— 工作区安全(真实 repo/HOME 不可写，模型 cwd 无 remote)"
  python3 "$HERE/journeys/gate_workspace_safety.py" || rc=1
  return $rc
}

cmd_record() {
  local id="${1:?id}" status="${2:?pass|fail|skip}"; shift 2; local detail="$*"
  load_cases >/dev/null 2>&1 || true
  export CASE_ID="$id" CASE_SURFACE="${CASE_SURFACE_OF[$id]:-browser}"
  case "$status" in pass) case_pass "$detail (operator)";; fail) case_fail "$detail (operator)";; *) case_skip "$detail (operator)";; esac
}

# resolve_app_token — the facade fails closed; every wire call needs a bearer.
# Precedence: OC_APP_TOKEN / OC_E2E_TOKEN (already honored by common.sh) → the
# repo .env's founder token (OC_COCKPIT_TOKEN). We do NOT mint or inject tokens
# into the server: the deployed facade owns its OC_APP_TOKENS_JSON; the harness is
# an external client that merely presents a principal-scoped token it was given.
resolve_app_token() {
  local envf="$LIVE_HOME/.env"
  # common.sh intentionally defaults legacy/local suites to localhost. Deployment
  # probes must instead use an explicit operator endpoint or the private deploy IP.
  if [ -n "$E2E_INPUT_EP_ORCH" ]; then
    OC_E2E_EP_ORCH="$E2E_INPUT_EP_ORCH"
    local wire_ip="$E2E_INPUT_TS_IP"
  else
    local wire_ip="$E2E_INPUT_TS_IP"
    [ -z "$wire_ip" ] && [ -f "$envf" ] && \
      wire_ip="$(grep -E '^OC_TS_IP=' "$envf" 2>/dev/null | head -1 | cut -d= -f2- | tr -d '"')"
    wire_ip="${wire_ip:-127.0.0.1}"
    OC_E2E_EP_ORCH="http://${wire_ip}:8932/mcp"
  fi
  if [ -n "$wire_ip" ]; then
    OC_TS_IP="$wire_ip"
  fi
  if [ -n "$E2E_INPUT_APP_BASE_URL" ]; then
    OC_APP_BASE_URL="$E2E_INPUT_APP_BASE_URL"
  else
    OC_APP_BASE_URL="${OC_E2E_EP_ORCH%/mcp}"
  fi
  EP_ORCH="$OC_E2E_EP_ORCH"
  export OC_TS_IP OC_APP_BASE_URL OC_E2E_EP_ORCH EP_ORCH
  # Founder principal (primary): the read/orchestrator persona.
  if [ -z "${OC_APP_TOKEN:-}" ]; then
    local tok=""
    [ -f "$envf" ] && tok="$(grep -E '^OC_COCKPIT_TOKEN=' "$envf" 2>/dev/null | head -1 | cut -d= -f2- | tr -d '"')"
    if [ -n "$tok" ]; then
      OC_APP_TOKEN="$tok"; export OC_APP_TOKEN
      log "app token resolved from $envf (founder principal)"
    else
      warn "no OC_APP_TOKEN/OC_E2E_TOKEN and no OC_COCKPIT_TOKEN in $envf — wire calls will 401"
    fi
  fi
  # Runner principal (alt, optional): the project-scoped persona the boundary
  # scope probe compares against. Absent → the scope probe just skips.
  if [ -z "${OC_APP_TOKEN_ALT:-}" ] && [ -f "$envf" ]; then
    local alt; alt="$(grep -E '^OC_RUNNER_TOKEN=' "$envf" 2>/dev/null | head -1 | cut -d= -f2- | tr -d '"')"
    [ -n "$alt" ] && { OC_APP_TOKEN_ALT="$alt"; export OC_APP_TOKEN_ALT; }
  fi
}

# ── Local master instance (code-state black-box baseline) ─────────────────────
# The live endpoint reflects the DEPLOYED state, which can lag master. To probe
# master itself, bring up oc-app+prefect+kanboard from the current checkout, on
# 127.0.0.1:8932, with an ISOLATED storage root so write journeys never touch
# production data. Overlay env lives in the repo (gitignored), so it survives
# across shells (unlike /tmp).
MASTER_OVERLAY="$LIVE_HOME/e2e/.master-local.env"
MASTER_STORAGE="$LIVE_HOME/e2e/.master-storage"
# NOTE: common.sh exports OC_TS_IP=127.0.0.1 by default, and a process env var beats
# --env-file, so we MUST pin OC_TS_IP/OC_STORAGE_ROOT inline (via env) on every
# compose call — else it binds the production IP/port and mounts prod storage.
_master_compose() {
  env OC_TS_IP=127.0.0.1 OC_STORAGE_ROOT="$MASTER_STORAGE" \
    docker compose --env-file "$LIVE_HOME/.env" --env-file "$MASTER_OVERLAY" "$@"
}

_master_overlay() {  # write the overlay env if missing (fresh secrets + isolated storage)
  [ -f "$MASTER_OVERLAY" ] && return 0
  mkdir -p "$MASTER_STORAGE"
  { echo "# e2e local master overlay — gitignored, isolated storage. Regenerate by deleting."
    echo "OC_ACCOUNT_SESSION_SECRET=$(openssl rand -hex 32)"
    echo "OC_KANBOARD_API_TOKEN=$(openssl rand -hex 16)"
    echo "OC_APP_PUBLIC_URL=http://127.0.0.1:8932"
    echo "OC_TS_IP=127.0.0.1"
    echo "OC_STORAGE_ROOT=$MASTER_STORAGE"
  } > "$MASTER_OVERLAY"
  log "wrote master overlay $MASTER_OVERLAY (isolated storage $MASTER_STORAGE)"
}

master_up() {
  command -v docker >/dev/null 2>&1 || { err "docker not available"; return 1; }
  _master_overlay
  info "master-up: building + starting oc-app+prefect+kanboard on 127.0.0.1:8932 (isolated storage)"
  _master_compose up -d --build oc-app oc-prefect oc-kanboard 2>&1 | tail -6
  local i code
  for i in $(seq 1 40); do
    code="$(curl -s -o /dev/null -w '%{http_code}' -m 4 -X POST http://127.0.0.1:8932/mcp \
      -H 'Content-Type: application/json' -d '{}' 2>/dev/null)"
    [ "$code" != "000" ] && { ok "master oc-app ready (HTTP $code) — export OC_E2E_EP_ORCH=http://127.0.0.1:8932/mcp"; return 0; }
    sleep 3
  done
  err "master oc-app did not become ready"; return 1
}

master_down() {
  [ -f "$MASTER_OVERLAY" ] || { warn "no master overlay; nothing to stop"; return 0; }
  info "master-down: stopping oc-app+prefect+kanboard"
  _master_compose stop oc-app oc-prefect oc-kanboard 2>&1 | tail -4
}

preflight() {
  info "preflight: endpoints"
  local c; c="$(webui_health "$WEBUI_LOCAL")"; log "webui(local) $WEBUI_LOCAL -> $c"
  # Wire is the single Contexture gateway; the only always-present, side-effect-free
  # probe is `contexture_discover` (lists root roles). It exercises transport, auth,
  # AND the registration surface — a healthy facade can never look UNREACHABLE here.
  assert_json_ok "$(mcp_orch contexture_discover '{}' 2>&1)" \
    && ok "oc-app gateway reachable ($EP_ORCH)" \
    || warn "oc-app gateway UNREACHABLE/UNAUTHORIZED ($EP_ORCH)"
}

run_suite() {
  prepare_suite_sandbox || { err "failed to prepare isolated E2E sandbox"; return 1; }
  load_cases
  : > "$RESULTS"
  info "mode=$E2E_MODE  board=$BOARD  results=$RESULTS"
  resolve_app_token
  preflight
  local id; for id in $(selected); do run_one "$id"; done
  echo; cmd_report "$RESULTS"
}

cmd_report() {
  local res="${1:-$RESULTS}"
  [ -f "$res" ] || { err "no results file: $res"; return 1; }
  python3 - "$res" "$HERE" <<'PY'
import json,sys,collections,os
res, here = sys.argv[1], sys.argv[2]
rows=[]
for l in open(res, encoding="utf-8", errors="replace"):
    l=l.strip()
    if not l: continue
    try: rows.append(json.loads(l))
    except Exception: pass
by=collections.Counter(r["status"] for r in rows)
surf=collections.defaultdict(lambda:collections.Counter())
for r in rows: surf[r["surface"]][r["status"]]+=1
md=[]
md.append(f"# OC+CC e2e report — {os.path.basename(res)}\n")
md.append(f"**Total** {len(rows)} · ✅ {by['pass']} pass · ❌ {by['fail']} fail · ⏭️ {by['skip']} skip\n")
md.append("| surface | pass | fail | skip |")
md.append("|---|---|---|---|")
for s in sorted(surf): c=surf[s]; md.append(f"| {s} | {c['pass']} | {c['fail']} | {c['skip']} |")
md.append("\n## Cases\n")
md.append("| id | surface | status | detail |")
md.append("|---|---|---|---|")
for r in rows:
    emo={"pass":"✅","fail":"❌","skip":"⏭️"}.get(r["status"],"·")
    md.append(f"| {r['id']} | {r['surface']} | {emo} {r['status']} | {r['detail']} |")
out="\n".join(md)+"\n"
rpt=os.path.join(here,"report",f"report-{os.path.basename(res).replace('results-','').replace('.jsonl','')}.md")
open(rpt,"w").write(out)
print(out)
print(f"\n(written: {rpt})", file=sys.stderr)
sys.exit(1 if by['fail'] else 0)
PY
}

case "$SUB" in
  dry)    E2E_MODE=dry;  export E2E_MODE; run_suite;;
  live)
    E2E_MODE=live; export E2E_MODE
    # 成本门与被测 demo 都在一次性沙箱；凭证仍由当前用户 CLI 自己读取，但测试
    # 不再创建 live repo 文件，也没有可 push 的 remote。
    info "LIVE: enabling the model mock inside an isolated, no-remote sandbox"
    export OC_E2E_ALLOW_CC=1
    run_suite
    ;;
  llm)    E2E_MODE=llm; export E2E_MODE; run_suite;;
  list)   cmd_list;;
  audit)  cmd_audit;;
  record) cmd_record "${ARGS[@]}";;
  report) cmd_report "${ARGS[@]}";;
  runner)
    resolve_app_token
    exec bash "$HERE/runner/run.sh" "${ARGS[@]}"
    ;;
  capability|sweep)
    # Black-box capability-surface probe against a running deployment. Reads OC_APP_TOKEN
    # (resolved from .env if unset) and walks the live gateway. FREE (read-only).
    resolve_app_token
    exec python3 "$HERE/capability/sweep.py" "${ARGS[@]}"
    ;;
  boundary)
    # Boundary & negative invariants (auth / read-write / namespace / scope). FREE.
    # Uses OC_APP_TOKEN (founder) and, for the scope probe, OC_APP_TOKEN_ALT (runner).
    resolve_app_token
    exec python3 "$HERE/capability/boundary.py" "${ARGS[@]}"
    ;;
  golden)
    exec python3 "$HERE/golden/run.py" "${ARGS[@]}"
    ;;
  master-up)   master_up;;
  master-down) master_down;;
  *) echo "usage: run.sh {dry|live|llm|list|audit|record|report|runner|golden|capability|boundary|master-up|master-down} [--surface S][--only IDs][--tag T]"; exit 64;;
esac
