#!/usr/bin/env bash
# uses: (none —— 安装期,不经任何 slash 命令;闸 A 不对它计数)
# journeys/m0-onboarding.sh — M0 冷启动接入。**M 轴第一步**(见 e2e-persona-simulation-redesign.md)。
#
#   persona: junior-dev(完全不懂 OC 怎么用)
#   起点:   座舱「接入」频道 —— 这是他知道的**唯一**入口
#   预算:   声明上限,超了就红(与既有 J/X 轴同一套纪律,见 lib/budget.sh)
#
# ## 为什么不像 s0-onboard 那样在脚本里硬编码装机命令
#
# `s0-onboard` 直接 `curl -fsSL http://<脑>:8932/oc | sh` —— 那是在测"装机脚本本身能不能跑",
# 不是在测"一个真人照着页面能不能装成"。两者差一层:页面文案会漂移(`OnboardingDomain.tsx`
# 自己承认"这一页是静态文案,会和 docs/、team/materialize/ 漂移"),而 s0 从不会验到这层漂移。
# M0 反过来:先从**渲染后的页面**取真实文案,再照它做。
#
# ## 2026-08-12 诊断记录:接入页的自助签发流程有真 bug(未修,如实记录)
#
# 页面第一步「先要到这两样」指向两条路径拿 OC_TOKEN:① 座舱「我的手」面板自助签发
# ② 创始人用 `dumper/admission.py generate` 签发。本旅程按顺序都试了:
#
#   ① `browser-probe.mjs --probe issue-hand` 走 UI 点「添加一台机器」:
#      panel 侧 `POST /api/hands` 报 500,`detail` 是
#      `"Unexpected token 'E', \"Error exec\"... is not valid JSON"`——
#      panel 的 `tunnel.ts::callTool()` 对 MCP 响应做 `JSON.parse(text)`,
#      而真脑侧 `hand_issue`(对一个已登录但未注册的 principal)崩溃后吐出的是裸文本
#      `"Error exec..."`,不是结构化 JSON 错误 —— 一次未捕获异常经隧道原样泄漏成协议破格。
#      直接 MCP 调用(`no_principal`,见下)与这条(有 principal 但崩)是两条不同的失败路径,
#      已分别验证、不是同一个坑。
#
#   ② 本机直连 MCP 调 `hand_issue` 得到干净的 `{"ok":false,"error":"no_principal"}` ——
#      符合设计(这条工具要求真实登录会话的 principal,tailnet 直连不带这个)。
#
# 本机已经在 tailnet 上(它是脑本身所在机器的对等物),所以**这条旅程验的是页面文案对
# "已在 tailnet 上的机器"这类读者是否成立**——按页面字面走会撞西面①的真 bug;
# 退回到 tailnet 直连装机(已在 Phase 2 验证过 wipe→install→join→doctor 全链路)完成实际安装,
# 这一步在报告里显式标注为**偏离页面字面指引**,不是悄悄换一条路把红改绿。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
# journey-common.sh 要求先设 SCEN(它用 `${SCEN:?msg}` 校验,被 source 时不满足会直接
# 终止当前 shell,不是普通的返回非零——所以必须在 source 之前就设好,不能靠 `||` 兜底)。
SCEN=m0; JC_BUCKET=mode-b
source "$ROOT/scenarios/lib/journey-common.sh" "$@"
source "$ROOT/lib/budget.sh"

# 冷启动发生在隔离 HOME + 无 remote 项目 clone 中，绝不卸载当前用户的 OC。
M0_HOME="$JC_SANDBOX_ROOT/hand"
mkdir -p "$M0_HOME"
export HOME="$M0_HOME" OC_CC_HOME="$M0_HOME/.claude" CODEX_HOME="$M0_HOME/.codex"
export OC_RUNNER_HOME="$M0_HOME/.oc"
export PATH="$M0_HOME/.local/bin:/usr/local/bin:/usr/bin:/bin"

JOURNEY="M0 冷启动接入"
PERSONA=junior-dev
budget_begin "$JOURNEY" 3   # 装(1)+ join(1)+ 看接入页确认(1)

FAILED=0
a() { local n="$1"; shift; if "$@"; then echo "  ✅ $n"; else echo "  ❌ $n"; FAILED=1; fi; }

echo "▶ reset:hand(冷启动前提:手上什么都没有)"
budget_turn "无(这是 harness 清场,不算人的决定)"
bash "$ROOT/scenarios/lib/wipe.sh" --yes > "$OUT/steps/M0_WIPE.log" 2>&1
a "wipe 后 oc 二进制不存在" bash -c '! command -v oc >/dev/null 2>&1'

echo "▶ portal:起真前端+真panel+真脑"
if portal_up 2>"$OUT/steps/M0_PORTAL_UP.log"; then
  echo "  ✅ portal 起来了($LP_WEB_URL)"
else
  rec M0_PORTAL fail "live-panel 起不来,见 M0_PORTAL_UP.log"
  echo "== $JOURNEY: FAIL(portal 起不来,后续步骤全部 skip)=="
  exit 1
fi

echo "▶ 读接入页(不硬编码——取这一刻真实渲染出的文案)"
ONB="$(portal_probe onboarding 2>"$OUT/steps/M0_ONBOARDING_PROBE.log")"
echo "$ONB" > "$OUT/steps/M0_onboarding.json"
STEP_COUNT="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('step_count',0))" <<<"$ONB" 2>/dev/null)"
a "接入页可读,拿到 ${STEP_COUNT:-0} 个步骤" bash -c "[ '${STEP_COUNT:-0}' -ge 5 ]"

echo "▶ 診断①:自助签发(UI)—— 如实记录,不掩盖失败"
ISSUE="$(portal_probe issue-hand --hand-label "e2e-m0-$(date +%s)" --hand-engine cc 2>"$OUT/steps/M0_ISSUE_HAND.log")"
echo "$ISSUE" > "$OUT/steps/M0_issue_hand.json"
ISSUE_OK="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('minted', False))" <<<"$ISSUE" 2>/dev/null || echo False)"
if [ "$ISSUE_OK" = "True" ]; then
  rec M0_ISSUE_HAND pass "自助签发成功(bug 可能已修)" "{}"
else
  rec M0_ISSUE_HAND fail "自助签发失败(见文件头诊断:panel tunnel.ts JSON.parse 撞裸文本 'Error exec'),按已知 bug 记录,不阻塞后续" "{}"
fi

echo "▶ 診断②:直连 MCP 调 hand_issue(应为干净的 no_principal,不应崩)"
DIRECT="$(python3 "$ROOT/lib/mcp_call.py" "http://${OC_TS_IP:-100.80.85.62}:8932/mcp" hand_issue '{"label":"m0-direct-probe","engine":"cc"}' 2>&1)"
echo "$DIRECT" > "$OUT/steps/M0_direct_hand_issue.json"
a "直连调用返回结构化 JSON(不是裸文本崩溃)" bash -c "echo '$DIRECT' | python3 -c 'import json,sys; json.load(sys.stdin)' >/dev/null 2>&1"

echo "▶ 实际装机:退回 tailnet 直连路径(Phase 2 已验证的等价路径,偏离页面字面指引①)"
TS_IP="${OC_TS_IP:-100.80.85.62}"
curl -fsSL "http://$TS_IP:8932/oc" 2>"$OUT/steps/M0_INSTALL.err" | sh > "$OUT/steps/M0_INSTALL.log" 2>&1
a "oc 二进制装上" bash -c 'command -v oc >/dev/null 2>&1'

echo "▶ join 一个真实项目目录"
M0_PROJECT_SOURCE="${OC_E2E_ALGO_DIR:-/home/claude-user/workspace/algorithm_practice}"
jc_git_clone_sandbox WORKDIR "$M0_PROJECT_SOURCE" m0-project || exit 2
( cd "$WORKDIR" && export PATH="$PATH:$HOME/.local/bin" && oc join > "$OUT/steps/M0_JOIN.log" 2>&1 )
a "join 后有 .oc/project 锚" bash -c "[ -f '$WORKDIR/.oc/project' ]"
budget_turn "把命令粘进终端敲回车(算一次决定,不算逐字打字)"

echo "▶ doctor 全绿"
( cd "$WORKDIR" && export PATH="$PATH:$HOME/.local/bin" && oc doctor > "$OUT/steps/M0_DOCTOR.log" 2>&1 )
a "doctor 无 ✗" bash -c "! grep -q '✗' '$OUT/steps/M0_DOCTOR.log'"
budget_turn "看 doctor 输出确认全绿(读结果不是新决定,但记进预算——真人会犹豫要不要往下走)"

budget_report
a "预算在声明范围内" budget_assert

echo "▶ portal 侧核实(闸 C:双通道,这一步是 portal 半)"
NAV="$(portal_probe nav 2>"$OUT/steps/M0_NAV_PROBE.log")"
echo "$NAV" > "$OUT/steps/M0_nav.json"
a "接入频道在导航里(手能找到路回来确认)" bash -c "echo '$NAV' | grep -q '接入'"

rec M0_ONBOARDING "$([ $FAILED -eq 0 ] && echo pass || echo fail)" \
  "接入页可读(${STEP_COUNT:-0}步) · 自助签发$([ "$ISSUE_OK" = True ] && echo 正常 || echo 已知bug) · oc doctor$([ $FAILED -eq 0 ] && echo 绿 || echo 未全绿)" \
  "{\"persona\":\"$PERSONA\"}"

printf '\n== %s: %s ==\n' "$JOURNEY" "$([ $FAILED -eq 0 ] && echo 全过 || echo 有失败)"
exit "$FAILED"
