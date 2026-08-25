#!/usr/bin/env bash
# ⚠ MIGRATING (2026-08-25): MCP tool names updated to Contexture gateway model.
# Old: recall_board/kanban_*/work_next → New: work-execution/*/workitem/* via contexture_invoke.
# This scenario is operator-driven (COCKPIT/live); auto-runnable steps verified in e2e/cases/.
# P1 journey — 一张卡的完整生命周期,跨四臂穿插(全景层的主场景)。
#
# 这条是 L5 的核心动作:**每一跳都换一个面去验**。
#
#   落卡 → 座舱面(MCP :8932)          验:浏览器屏幕上看得见  ← 换面
#   干活 → 第二引擎(Codex,统一 MCP)      验:浏览器屏幕上状态变了 ← 换面
#   收口 → 权威面(MCP :8932)          验:demo 仓里文件真被改了 ← 换面(产物对账)
#
# 单面自证抓不到投影漂移 —— 那正是 OC 的头号病(同一份真相被抄第二遍,两份各自演化,
# 而没有任何东西会因此报错)。所以写在哪个面,就绝不在那个面验。
set -uo pipefail
SCEN=p1
JC_BUCKET=panorama
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"
source "$(dirname "${BASH_SOURCE[0]}")/../lib/live-panel.sh"

SLUG="${P1_BOARD:-oc-e2e-demo}"
P1_DEMO_SOURCE="${P1_DEMO:-/home/claude-user/workspace/oc-e2e-demo}"
jc_git_clone_sandbox DEMO "$P1_DEMO_SOURCE" p1-demo || exit 2
mkdir -p "$DEMO/.oc"; printf '%s\n' "$SLUG" > "$DEMO/.oc/project"
MARK="P1-$(date +%H%M%S)"
STAMP="$DEMO/p1-panorama.txt"
PROBE="$JC_LIB/browser-probe.mjs"
WEB="$E2E/../cockpit/web"
probe() { ( cd "$WEB" && node "$PROBE" "$@" 2>>"$OUT/browser-probe.err" ); }
jqp() { python3 -c "
import json,sys
try: d=json.loads(sys.stdin.read(), strict=False)
except Exception: d={}
print($1)" 2>/dev/null; }

CARD=""; BOARD=""
card_file="$OUT/card-state.json"
if [ -f "$card_file" ]; then
  CARD="$(python3 -c "import json;print(json.load(open('$card_file')).get('card',''))")"
  BOARD="$(python3 -c "import json;print(json.load(open('$card_file')).get('board',''))")"
fi

# ── P1_SEED(臂④ 座舱面):落一张真卡 ───────────────────────────────────────────
#
# 走 `team_commit` 而不是直接摆卡 —— ADR-0009「Hermes 是看板控制结构的唯一写者」,
# 手不能自己摆卡。这也是生产里创始人真实走的那条路。
if want P1_SEED; then
  cm="$(mcp team_commit "{\"project\":\"$SLUG\",\"goal\":\"P1 全景探针 $MARK\",\"subtasks\":[
    {\"title\":\"P1 $MARK:在 p1-panorama.txt 追加一行完成标记\",
     \"body\":\"在仓库根的 p1-panorama.txt 里追加一行『$MARK done』。只做这一件事,别动别的文件,**绝不 push**。做完回写完成。\",
     \"assignee\":\"dev\"}]}")"
  CARD="$(jqp "((d.get('staged') or [{}])[0]).get('task_id') or ((d.get('staged') or [{}])[0]).get('id') or ''" <<<"$cm")"
  BOARD="$(jqp "d.get('board') or ''" <<<"$cm")"
  if [ -n "$CARD" ] && [ "$CARD" != "None" ] && [ -n "$BOARD" ] && [ "$BOARD" != "None" ]; then
    python3 - "$card_file" "$CARD" "$BOARD" <<'PY'
import json,sys
open(sys.argv[1],"w").write(json.dumps({"card":sys.argv[2],"board":sys.argv[3]})+"\n")
PY
    rec P1_SEED pass "座舱面落卡 $CARD(board=$BOARD · goal=$MARK)"
  else
    rec P1_SEED fail "落卡失败:$(head -c 300 <<<"$cm")"
  fi
fi

# ── P1_UI_SEES(臂① 浏览器):写在 MCP 面,验在**屏幕**上 ────────────────────────
#
# 第一次换面。卡是经 MCP 落的,这里不许再问 MCP —— 要问就问人眼看得到的那一层。
if want P1_UI_SEES; then
  if [ -z "$CARD" ]; then
    rec P1_UI_SEES skip "没有卡号(P1_SEED 未跑或失败)"
  elif live_panel_up; then
    seen=""
    for i in 1 2 3 4 5 6; do   # 快照有 60s TTL,给它几轮
      ui="$(probe --base "$LP_WEB_URL" --user "$LP_LOGIN_USER" --pass "$LP_LOGIN_PASS" --probe boards)"
      grep -q "$CARD" <<<"$ui" && { seen=1; break; }
      sleep 15
    done
    if [ -n "$seen" ]; then
      rec P1_UI_SEES pass "卡 $CARD 已出现在屏幕上(MCP 写 → 浏览器读,跨面成立)"
    else
      rec P1_UI_SEES fail "⚠️ 卡 $CARD 在权威面存在,但屏幕上 90s 内没出现(投影漂移或延迟)· $(head -c 200 <<<"$ui")"
    fi
  else
    rec P1_UI_SEES fail "live panel 起不来"
  fi
fi

# ── P1_HAND_WORKS(臂③ 第二引擎):Codex 经统一 MCP 领卡干活 ────────────────
if want P1_HAND_WORKS; then
  if [ -z "$CARD" ]; then
    rec P1_HAND_WORKS skip "没有卡号"
  else
    # work_next 自己原子选择并签发 lease/run_id；不再等待 resident bridge 代持。
    s="$("$JC_LIB/codex-actor.sh" --label P1_HAND_WORKS --cwd "$DEMO" \
        --msg "你是一只远程手,现在要把看板上属于你的一张卡做完。用 brain-mcp 这个 MCP 服务:

1. 调 work_next(参数 project=\"$SLUG\",必要时使用明确 board=\"$BOARD\"),由它原子领取一张卡并返回本次 run_id。
2. 确认标题含 \"$MARK\",记下它的 id、board 和 run_id。
3. 按卡里的描述,在当前目录的仓库里把活干掉(只改它指定的那个文件)。
4. 调 work_signal 回写完成,参数必须齐:task_id=<卡id>、run_id=<第2步记的>、sig=\"done\"、
   result=\"P1 done\"、board=\"$BOARD\"(**必须使用 work_next 返回的同一个不透明 ref**)。

绝不要 git push。最后用一句话说明你改了哪个文件、发了什么信号。")"
    ok="$(jqp "d.get('ok')" <<<"$s")"
    tools="$(jqp "','.join(d.get('tools') or [])" <<<"$s")"
    if [ "$ok" = "True" ] && grep -q "$MARK" "$STAMP" 2>/dev/null; then
      rec P1_HAND_WORKS pass "Codex 经统一 MCP 领卡并真改了文件($MARK 落地)· tools=$tools" "$s"
    elif [ "$ok" = "True" ]; then
      rec P1_HAND_WORKS fail "codex 跑完但文件里没有 $MARK(活没真干或改错地方)· tools=$tools" "$s"
    else
      rec P1_HAND_WORKS fail "codex 未正常结束:$(head -c 300 <<<"$s")" "$s"
    fi
  fi
fi

# ── P1_UI_REFLECTS(臂① 浏览器):写在**手面**,验在**屏幕** ─────────────────────
#
# 第二次换面,方向相反:上一跳的写发生在 Codex MCP 会话(work_signal),这里回到屏幕看它有没有
# 如实反映。这一对(MCP 写→屏幕读 / 手面写→屏幕读)才构成"三点成面"。
if want P1_UI_REFLECTS; then
  if [ -z "$CARD" ]; then
    rec P1_UI_REFLECTS skip "没有卡号"
  else
    auth="$(mcp kanban_card "{\"task_id\":\"$CARD\",\"board\":\"$BOARD\"}")"
    st="$(printf '%s' "$auth" | jqp "d.get('status','')")"
    ui="$(probe --base "$LP_WEB_URL" --user "$LP_LOGIN_USER" --pass "$LP_LOGIN_PASS" --probe boards)"
    on_screen="$(grep -c "$CARD" <<<"$ui" || true)"
    # 断言写成「权威说什么,屏幕就得说什么」,而不是写死某个状态 ——
    # 卡最终是 done 还是 blocked 取决于手怎么判,那不是本步要管的;
    # 本步只管**两面是否一致**。
    if [ "$st" = "done" ] && [ "${on_screen:-0}" = 0 ]; then
      rec P1_UI_REFLECTS pass "权威=done,屏幕上已不在活跃看板 —— 两面一致"
    elif [ -n "$st" ] && [ "${on_screen:-0}" -ge 1 ]; then
      rec P1_UI_REFLECTS pass "权威=$st,屏幕上仍在板 —— 两面一致"
    else
      rec P1_UI_REFLECTS fail "⚠️ 两面不一致:权威 status='$st',屏幕命中=$on_screen"
    fi
  fi
fi

# ── P1_ARTIFACT(第三面:文件系统):产物对账 ───────────────────────────────────
#
# 看板说 done 不等于活真干了。真相在**产物**里 —— 这是唯一不经 OC 任何一层的独立通道。
if want P1_ARTIFACT; then
  if grep -q "$MARK" "$STAMP" 2>/dev/null; then
    rec P1_ARTIFACT pass "产物对账通过:$STAMP 含 $MARK"
  else
    rec P1_ARTIFACT fail "⚠️ 产物缺失:$STAMP 里没有 $MARK(看板可能说 done 但活没干)"
  fi
fi

# ── P1_CLEANUP:撤残卡；demo clone 随沙箱精确销毁 ─────────────────────────────
if want P1_CLEANUP; then
  clean_ok=1; [ -z "$BOARD" ] || reset_project "$BOARD" "P1 E2E cleanup" || clean_ok=0
  left="$([ -z "$BOARD" ] && echo 0 || reset_project_verify "$BOARD")"
  if [ "$clean_ok" = 1 ] && [ "${left:-1}" = 0 ]; then
    rec P1_CLEANUP pass "WorkItem 子卡与根卡均无非终态残留 · 无 remote demo 沙箱将销毁"
  else rec P1_CLEANUP fail "cleanup=$clean_ok left=$left"; fi
fi

live_panel_down
echo "── P1 结果:$RESULTS"
