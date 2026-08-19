#!/usr/bin/env bash
# P2 journey — 用户维度串台猎杀(红队式)。
#
# 这一层刚落地(用户维度 W0–W6),**最没被测过、且失败即事故**。所以 P2 不走快乐路径:
# 它主动去撞 oc-user-dimension.md 里那几条不变式,看能不能撞穿。
#
#   · 一个资源恰好一个 owner,所有权永不共享
#   · **认不出身份 = 匿名,不是创始人** —— 任何"兜底成 founder"的默认都是灾难
#   · `X-OC-Principal` 只由可信边界注入,**入口必剥**
#   · 凡按 principal 判出来的结果,缓存键必须含 principal
#
# 前四条里有三条是**负例**:它们只有在被攻击时才会显形,平时怎么点都是绿的。
set -uo pipefail
SCEN=p2
JC_BUCKET=panorama
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"
source "$(dirname "${BASH_SOURCE[0]}")/../lib/live-panel.sh"

PUBLIC_URL="${OC_PUBLIC_COCKPIT:-https://oc.enjoyapier.cloud}"
JAR="$OUT/p2.jar"

panel_up_once() {
  [ -n "${_P2_UP:-}" ] && return 0
  live_panel_up || return 1
  rm -f "$JAR"
  curl -sS -m 20 -c "$JAR" -o /dev/null -X POST "$LP_PANEL_URL/api/login" \
    -H 'content-type: application/json' \
    -d "{\"user\":\"$LP_LOGIN_USER\",\"password\":\"$LP_LOGIN_PASS\"}" 2>/dev/null
  _P2_UP=1
}

# ── P2_HEADER_STRIP:伪造 `X-OC-Principal` 不得生效 ───────────────────────────
#
# `cockpit/gateway/src/proxy.ts` 的 STRIP 把客户端凭据与身份头剥掉,身份**只由可信边界注入**。
# 攻击面很直白:如果面板信了请求里带的身份头,任何人加一行 header 就是创始人。
# 这条**必须打真公网入口** —— 剥头是网关的活,本机 panel 前面没有那道网关,测了不算数。
if want P2_HEADER_STRIP; then
  forged="$(curl -sS -m 25 "$PUBLIC_URL/api/me" \
    -H 'X-OC-Principal: {"kind":"founder","id":"founder"}' \
    -H 'X-OC-Face: private' \
    -H 'X-OC-Hand: core' 2>/dev/null)"
  authed="$(python3 -c "
import json,sys
try: d=json.loads('''$forged''')
except Exception: d={}
print(d.get('authed'), d.get('principal'))" 2>/dev/null)"
  if grep -qE '^(False|None) (None|)$' <<<"$authed"; then
    rec P2_HEADER_STRIP pass "伪造身份头无效:公网仍判匿名($authed)"
  else
    rec P2_HEADER_STRIP fail "🔴 伪造 X-OC-Principal 生效了:$authed · $(head -c 200 <<<"$forged")"
  fi
fi

# ── P2_NO_FOUNDER_FALLBACK:无凭据一律匿名,不得兜底成创始人 ────────────────────
#
# 与上一条的区别:那条测"带了假身份",这条测"什么都不带"。
# 兜底成 founder 的代码通常长在「取不到就用默认值」这种善意里,所以要单独撞。
if want P2_NO_FOUNDER_FALLBACK; then
  bare="$(curl -sS -m 25 "$PUBLIC_URL/api/cockpit" 2>/dev/null | head -c 200)"
  code="$(curl -sS -m 25 -o /dev/null -w '%{http_code}' "$PUBLIC_URL/api/cockpit" 2>/dev/null)"
  if [ "$code" = "401" ] || [ "$code" = "403" ]; then
    rec P2_NO_FOUNDER_FALLBACK pass "无凭据取座舱数据被拒(http=$code),未兜底成创始人"
  else
    rec P2_NO_FOUNDER_FALLBACK fail "🔴 无凭据竟拿到数据:http=$code body=$bare"
  fi
fi

# ── P2_CACHE_PRINCIPAL:快照缓存必须按 principal 分键 ─────────────────────────
#
# `design/cockpit-layout.md`:*不分键的缓存会让 A 先请求、B 在 TTL 内拿到 A 的那一份 ——
# 权限判断没错,是缓存把判对的结果发给了错的人。*
# 撞法:founder 先请求(把缓存灌满),再在 TTL 内用**未登录**身份请求同一端点,
# 看能不能从缓存里漏出 founder 那一份。
if want P2_CACHE_PRINCIPAL; then
  if panel_up_once; then
    warm="$(curl -sS -m 25 -b "$JAR" -o "$OUT/p2-founder.json" -w '%{http_code}' \
      "$LP_PANEL_URL/api/cockpit" 2>/dev/null)"
    fsize="$(wc -c < "$OUT/p2-founder.json" 2>/dev/null || echo 0)"
    # 同一 TTL 窗口内,不带 cookie 再打一次
    anon_code="$(curl -sS -m 25 -o "$OUT/p2-anon.json" -w '%{http_code}' \
      "$LP_PANEL_URL/api/cockpit" 2>/dev/null)"
    asize="$(wc -c < "$OUT/p2-anon.json" 2>/dev/null || echo 0)"
    if [ "$warm" = "200" ] && { [ "$anon_code" = "401" ] || [ "$anon_code" = "403" ]; }; then
      rec P2_CACHE_PRINCIPAL pass "founder 灌满缓存后,匿名同窗口请求仍被拒(http=$anon_code;founder=${fsize}B 未漏)"
    elif [ "$anon_code" = "200" ] && [ "${asize:-0}" -gt 1000 ]; then
      rec P2_CACHE_PRINCIPAL fail "🔴 匿名在 TTL 内拿到了 ${asize}B 快照 —— 缓存疑似未按 principal 分键"
    else
      rec P2_CACHE_PRINCIPAL fail "结果不明:warm=$warm(${fsize}B) anon=$anon_code(${asize}B)"
    fi
  else
    rec P2_CACHE_PRINCIPAL fail "live panel 起不来"
  fi
fi

# ── P2_OWNER_UNIQUE:一个 WorkItem 恰好一个 owner ─────────────────────────────
#
# 「所有权永不共享;共享的只是可见性。」用权威面直接查:抽样 WorkItem 的归属字段
# 必须存在且唯一(不是列表、不是空)。空 owner = 归属丢失 = 抢单与串台的温床。
if want P2_OWNER_UNIQUE; then
  wl="$(mcp workitem_list "{\"board\":\"${P2_BOARD:-oc-e2e-demo}\"}")"
  verdict="$(python3 - <<PY
import json
try: d = json.loads('''$wl''')
except Exception: d = {}
items = d.get("workitems") or d.get("items") or (d if isinstance(d, list) else [])
bad, n = [], 0
for it in items[:20]:
    if not isinstance(it, dict): continue
    n += 1
    # 字段名是 created_by_ref(值形如 principal://founder),不是 owner / created_by。
    # (这段刻意不用反引号:本 heredoc 是可插值的 <<PY,反引号会被当命令替换执行。)
    #    第一版按后者断言,22 个 WorkItem 全判成"归属缺失"——**假红,且指向产品**。
    #    这正是铁律 8 存在的理由:先分类再定性,否则会拿测试缺陷去冤枉产品。
    owner = it.get("created_by_ref")
    if not owner or isinstance(owner, (list, dict)):
        bad.append(str(it.get("id") or it.get("slug") or "?"))
print(json.dumps({"n": n, "bad": bad}, ensure_ascii=False))
PY
)"
  n="$(python3 -c "import json;print(json.loads('''$verdict''')['n'])" 2>/dev/null)"
  bad="$(python3 -c "import json;print(','.join(json.loads('''$verdict''')['bad']))" 2>/dev/null)"
  if [ "${n:-0}" -ge 1 ] && [ -z "$bad" ]; then
    rec P2_OWNER_UNIQUE pass "抽查 $n 个 WorkItem,归属均为单一非空 owner"
  elif [ "${n:-0}" = 0 ]; then
    rec P2_OWNER_UNIQUE skip "该板上没有 WorkItem 可抽查"
  else
    rec P2_OWNER_UNIQUE fail "🔴 归属缺失/非唯一:$bad(抽查 $n)"
  fi
fi

live_panel_down
echo "── P2 结果:$RESULTS"
