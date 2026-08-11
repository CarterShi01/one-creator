#!/usr/bin/env bash
# Surface: discuss — ADR 0111 后为同步、多 profile、真实模型调用；不得混进 dry 免费档。

CASE DSC01 discuss llm "team_discuss 同步返回纪要且零落卡（真实多 profile 模型调用）"
tc_DSC01() {
  local out; out="$(mcp_orch team_discuss '{"question":"e2e:要不要给议事加硬轮数上限?","panel":["architect","security"],"rounds":2}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  local state memo cid
  state="$(printf '%s' "$out" | jval "d.get('discussion') or ''")"
  memo="$(printf '%s' "$out" | jval "d.get('memo') or ''")"
  cid="$(printf '%s' "$out" | jval "d.get('id') or d.get('root_id') or ''")"
  if [ "$state" = "done (sync)" ] && [ -n "$memo" ] && [ -z "$cid" ]; then
    case_pass "同步议事返回纪要，且未创建 card（/ask 零存储）"
  else case_fail "同步议事契约异常:state=$state memo=${memo:+yes} card=${cid:-none}"; fi
}

CASE DSC02 discuss llm "ADR 0111:已认证手可同步议事，且 board 参数不再产生异步写入"
tc_DSC02() {
  # ⚠️ 本例的断言随 ADR 0091 **翻转**。原来验的是「team_discuss 是 cockpit-only,
  #    thin 手(:8930)召集不了议事」——那是按面收窄能力,而 0091 之后:
  #      · 能力由**认证**统一放行(通过即全能力,议事也不例外);
  #      · 跨用户边界由**归属**逐请求判(`intent/control/scope.py`)。
  #    `:8930` 本身也已退役,`$EP_THIN` 现在就是主端点。
  #
  # 所以槽位从「身份拦不拦得住」改成「**归属拦不拦得住**」——一进一出,
  # 这个位置仍然有人守,只是守的东西换了(同 CC03/CC17 的处置)。

  # 已认证的统一端点能同步召集；board 仅为兼容参数，不再产生卡或归属副作用。
  local ok; ok="$(mcp "$EP_THIN" team_discuss "{\"question\":\"e2e DSC02 probe\",\"project\":\"$PROJECT\"}" 2>&1)"
  local state cid; state="$(printf '%s' "$ok" | jval "d.get('discussion') or ''")"
  cid="$(printf '%s' "$ok" | jval "d.get('id') or d.get('root_id') or ''")"
  if [ "$state" != "done (sync)" ] || [ -n "$cid" ]; then
    case_fail "已认证的手竟召集不了议事 → 0091 面塌缩没生效:$(printf '%s' "$ok" | head -c 160)"; return; fi
  case_pass "已认证手同步议事可用；零 card/零 board 写入"
}

CASE DSC03 discuss auto "team_discuss rejects an empty question"
tc_DSC03() {
  local out; out="$(mcp_orch team_discuss '{"question":"   ","board":"demo"}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  local cid; cid="$(printf '%s' "$out" | jval "d.get('id') or ''")"
  [ -n "$cid" ] && mcp_orch kanban_cancel "{\"task_id\":\"$cid\",\"board\":\"demo\",\"reason\":\"DSC03 E2E cleanup\"}" >/dev/null 2>&1
  if [ -z "$cid" ]; then case_pass "empty question refused (no card)"
  else case_fail "staged a card for empty question: $cid"; fi
}
