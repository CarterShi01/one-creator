#!/usr/bin/env bash
# Surface: discuss — team_discuss (议事面 v1, ADR 0032) over the real MCP wire.
# Structural / dry-safe: asserts the card is staged + carries the discuss routing skill + the
# cockpit-only gate holds. The actual multi-profile discussion runs async in the driver
# (oc-discuss --card-worker, real hermes -p turns) — NOT asserted here (would spend tokens).
# Live full-chain (card → dispatcher → bridge → driver → memo) is exercised separately.

CASE DSC01 discuss auto "team_discuss stages a discuss-skill card (async; returns id + started, no block)"
tc_DSC01() {
  local out; out="$(mcp_orch team_discuss '{"question":"e2e:要不要给议事加硬轮数上限?","panel":["architect","security"],"board":"demo","rounds":2}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  local cid; cid="$(printf '%s' "$out" | jval "d.get('id') or ''")"
  # cleanup the staged card regardless of later assertions (don't leave it for the dispatcher)
  [ -n "$cid" ] && mcp_orch kanban_cancel "{\"task_id\":\"$cid\",\"board\":\"demo\"}" >/dev/null 2>&1
  assert_nonempty "$cid" "card id" || { case_fail "no card id: $out"; return; }
  assert_contains "$out" "started" "discussion started (async)" || { case_fail "$CASE_ERR"; return; }
  local has_skill; has_skill="$(printf '%s' "$out" | jval "'discuss' in (d.get('skills') or [])")"
  local chair; chair="$(printf '%s' "$out" | jval "d.get('chair')")"
  if [ "$has_skill" = "True" ] && [ "$chair" = "team-discuss" ]; then
    case_pass "card $cid staged with discuss skill, chair=team-discuss, async"
  else
    case_fail "missing routing skill / chair: skill=$has_skill chair=$chair ($out)"
  fi
}

CASE DSC02 discuss auto "ADR 0091:议事对任何**已认证**的手都开放;拦的是无归属的板,不是身份"
tc_DSC02() {
  # ⚠️ 本例的断言随 ADR 0091 **翻转**。原来验的是「team_discuss 是 cockpit-only,
  #    thin 手(:8930)召集不了议事」——那是按面收窄能力,而 0091 之后:
  #      · 能力由**认证**统一放行(通过即全能力,议事也不例外);
  #      · 跨用户边界由**归属**逐请求判(`intent/control/scope.py`)。
  #    `:8930` 本身也已退役,`$EP_THIN` 现在就是主端点。
  #
  # 所以槽位从「身份拦不拦得住」改成「**归属拦不拦得住**」——一进一出,
  # 这个位置仍然有人守,只是守的东西换了(同 CC03/CC17 的处置)。

  # ① 正:已认证的手能召集议事(落卡即通,随后清掉)
  local ok; ok="$(mcp "$EP_THIN" team_discuss "{\"question\":\"e2e DSC02 probe\",\"project\":\"$PROJECT\"}" 2>&1)"
  local cid; cid="$(printf '%s' "$ok" | jval "d.get('id') or (d.get('staged') or [{}])[0].get('id','')")"
  if [ -z "$cid" ]; then
    case_fail "已认证的手竟召集不了议事 → 0091 面塌缩没生效:$(printf '%s' "$ok" | head -c 160)"; return; fi
  mcp "$EP_ORCH" kanban_cancel "{\"task_id\":\"$cid\",\"board\":\"$PROJECT\"}" >/dev/null 2>&1

  # ② 负:往一块**受分区且不归你**的板上召集,必须被归属闸拦下。
  #    用 `wi_*` 形状 —— 项目板未声明 members 时不分区,拿它当负例会永远绿(CC17 同注)。
  local deny; deny="$(mcp "$EP_THIN" team_discuss "{\"question\":\"e2e DSC02 deny\",\"project\":\"wi_nosuch$$\"}" 2>&1)"
  if printf '%s' "$deny" | grep -qiE 'board-not-found|not_found|不归你'; then
    case_pass "议事已对已认证的手放开(落卡 $cid,已清理);归属闸仍拦得住不归你的板"
  else
    case_fail "归属闸没拦住不归你的板:$(printf '%s' "$deny" | head -c 160)"; fi
}

CASE DSC03 discuss auto "team_discuss rejects an empty question"
tc_DSC03() {
  local out; out="$(mcp_orch team_discuss '{"question":"   ","board":"demo"}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  local cid; cid="$(printf '%s' "$out" | jval "d.get('id') or ''")"
  [ -n "$cid" ] && mcp_orch kanban_cancel "{\"task_id\":\"$cid\",\"board\":\"demo\"}" >/dev/null 2>&1
  if [ -z "$cid" ]; then case_pass "empty question refused (no card)"
  else case_fail "staged a card for empty question: $cid"; fi
}
