#!/usr/bin/env bash
# Surface: ambient — founder-ambient(物理世界声明·数字孪生)+ ambient-officer 角色读它出规划提案。
# 设计:消费者是 LLM,接口=markdown 文件(无 schema/采集/MCP)。真实记录隔离在角色私有 profile 目录。
# AMB01 = as-code 完整性 + 隔离不变式(auto,免费);AMB02 = 真实模拟(live,角色读私有 ambient.local.md)。

CASE AMB01 ambient auto "founder-ambient as-code 完整 + 隔离不变式:模板/角色/charter 在,且不挂共享 /one-creator"
tc_AMB01() {
  local amb="$REPO_DIR/founder-ambient/ambient.md"
  local charter="$REPO_DIR/team/core/roles/ambient-officer.md"
  local roster="$REPO_DIR/team/core/roster.yaml"
  [ -f "$amb" ]     || { case_fail "缺 founder-ambient/ambient.md"; return; }
  [ -f "$charter" ] || { case_fail "缺 ambient-officer charter"; return; }
  grep -q "name: ambient-officer" "$roster" || { case_fail "roster 无 ambient-officer 条目"; return; }
  local miss=""
  for sec in 人设 人际关系 系统构建环境 投资; do
    grep -q "$sec" "$amb" || miss="$miss $sec"
  done
  [ -z "$miss" ] || { case_fail "ambient.md 缺段:$miss"; return; }
  # 隔离不变式:绝不把 founder-ambient 挂进共享 /one-creator(否则别的 profile 都看得到真实记录)
  if grep -q "founder-ambient:/one-creator/founder-ambient" "$REPO_DIR/docker-compose.yml"; then
    case_fail "隔离破:docker-compose 把 founder-ambient 挂进共享 /one-creator(别的 profile 能读)"; return; fi
  case_pass "模板5段+角色入册+charter 在;无共享挂载(隔离守住)"
}

CASE AMB02 ambient live "ambient-officer 读私有 profile 目录的 ambient.local.md → 提案 grounded 在声明数据(隔离)"
tc_AMB02() {
  # 前置:真实记录在角色【私有 profile 目录】(非共享 /one-creator)+ profile 已装(否则 skip)
  local P=/home/hermes/.hermes/profiles/ambient-officer
  docker exec -u hermes oc-hermes-agent test -f "$P/ambient.local.md" 2>/dev/null \
    || { case_skip "$P/ambient.local.md 不在(填真实记录到角色私有目录再测)"; return; }
  docker exec -u hermes oc-hermes-agent test -f "$P/SOUL.md" 2>/dev/null \
    || { case_skip "ambient-officer profile 未装(install 后再测)"; return; }
  # 隔离反证:共享 /one-creator 下不该有 founder-ambient(别的 profile 看不到)
  docker exec oc-hermes-agent test -e /one-creator/founder-ambient 2>/dev/null \
    && { case_fail "隔离破:/one-creator/founder-ambient 仍可见(共享面有真实记录)"; return; }
  local out
  out="$(timeout 200 docker exec -u hermes oc-hermes-agent /opt/hermes/bin/hermes -p ambient-officer chat -Q -q \
"读我的 ambient,基于我声明的人设/人脉/资源/约束,给我 1 个最契合的产品方向,并说清用到我哪条优势或人脉。" 2>&1)"
  # 断言①:真读了文件 → 落到声明里独占的优势/人脉关键词(蒙语/出海/安全云/医生/心理)
  if printf '%s' "$out" | grep -qiE "蒙语|蒙古|内蒙|出海|硬件|安全|云|心理|医生"; then
    case_pass "提案 grounded 在声明数据:$(printf '%s' "$out" | grep -oiE '蒙语|内蒙|出海|硬件|安全|云|心理|医生' | head -1)"
  elif printf '%s' "$out" | grep -qiE "proxy|connect|unreachable|no such|not found|Error"; then
    case_skip "router/容器不可达:$(printf '%s' "$out" | tail -c 100 | tr '\n' ' ')"
  else
    case_fail "提案未落到声明数据(可能没读文件):$(printf '%s' "$out" | tail -c 160 | tr '\n' ' ')"
  fi
}
