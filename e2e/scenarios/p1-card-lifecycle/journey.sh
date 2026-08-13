#!/usr/bin/env bash
# P1 journey — 一张卡的完整生命周期,跨四臂穿插(全景层的主场景)。
#
# 这条是 L5 的核心动作:**每一跳都换一个面去验**。
#
#   落卡 → 座舱面(MCP :8932)          验:浏览器屏幕上看得见  ← 换面
#   干活 → 远程手(codex on thin :8930) 验:浏览器屏幕上状态变了 ← 换面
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
DEMO="${P1_DEMO:-/home/claude-user/workspace/oc-e2e-demo}"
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

CARD=""
card_file="$OUT/card-id.txt"
[ -f "$card_file" ] && CARD="$(cat "$card_file")"

# ── P1_SEED(臂④ 座舱面):落一张真卡 ───────────────────────────────────────────
#
# 走 `team_commit` 而不是直接摆卡 —— ADR-0009「Hermes 是看板控制结构的唯一写者」,
# 手不能自己摆卡。这也是生产里创始人真实走的那条路。
if want P1_SEED; then
  cm="$(mcp team_commit "{\"board\":\"$SLUG\",\"goal\":\"P1 全景探针 $MARK\",\"subtasks\":[
    {\"title\":\"P1 $MARK:在 p1-panorama.txt 追加一行完成标记\",
     \"description\":\"在仓库根的 p1-panorama.txt 里追加一行『$MARK done』。只做这一件事,别动别的文件,**绝不 push**。做完回写完成。\",
     \"assignee\":\"dev\"}]}")"
  CARD="$(jqp "((d.get('staged') or [{}])[0]).get('task_id') or ((d.get('staged') or [{}])[0]).get('id') or ''" <<<"$cm")"
  if [ -n "$CARD" ] && [ "$CARD" != "None" ]; then
    echo "$CARD" > "$card_file"
    rec P1_SEED pass "座舱面落卡 $CARD(board=$SLUG · goal=$MARK)"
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

# ── P1_HAND_WORKS(臂③ 远程不可信手):codex 钉 thin :8930 领卡干活 ──────────────
#
# 这不是"模拟"远程手 —— `docs/partner-handbook.md`:thin :8930 **只给远程/不可信的手
# (如 Windows 上的 Codex)**。被模拟掉的只有机器的物理位置。
if want P1_HAND_WORKS; then
  if [ -z "$CARD" ]; then
    rec P1_HAND_WORKS skip "没有卡号"
  else
    # dispatcher 每 60s 扫板促 ready 再起 bridge 占位持卡 —— 等不够,手会看到"没有你的活"。
    # 70s 是 e2e/cases 的 CC18 实证过的窗口,照抄不自创。
    sleep 90
    # ⚠️ 手看到的卡是**被 bridge 代持(leased)**的,不是"空闲待领"的 —— 这是设计如此:
    #    bridge 是那个"假 spawn、在等人"的占位,它持着 run_id 心跳等手的终端信号
    #    (e2e/DESIGN.md §3.2)。第一轮没交代这一点,codex 老老实实报告
    #    「只有其他会话已租约中的卡」就收工了 —— **手没错,是简报没说清**。
    #    真人手走 /work 时由命令替他处理这一层,盲测 actor 得把这层语义给到。
    s="$("$JC_LIB/codex-actor.sh" --label P1_HAND_WORKS --cwd "$DEMO" \
        --msg "你是一只远程手,现在要把看板上属于你的一张卡做完。用 brain-mcp 这个 MCP 服务:

1. 调 work_next(参数 project=\"$SLUG\")。返回里可能把卡列在 leased/租约中 —— **那正是给你的**:
   系统的 bridge 进程先占住了这张卡、持着 run_id 在等你干完,不是别人在做。别因为它显示已租约就跳过。
2. 找到标题里含 \"$MARK\" 的那张卡,记下它的 id 和 run_id。
3. 按卡里的描述,在当前目录的仓库里把活干掉(只改它指定的那个文件)。
4. 调 work_signal 回写完成,参数必须齐:task_id=<卡id>、run_id=<第2步记的>、sig=\"done\"、
   result=\"P1 done\"、board=\"$SLUG\"(**board 不能省**,省了会挂住)。

绝不要 git push。最后用一句话说明你改了哪个文件、发了什么信号。")"
    ok="$(jqp "d.get('ok')" <<<"$s")"
    tools="$(jqp "','.join(d.get('tools') or [])" <<<"$s")"
    if [ "$ok" = "True" ] && grep -q "$MARK" "$STAMP" 2>/dev/null; then
      rec P1_HAND_WORKS pass "远程手(codex@thin)领卡并真改了文件($MARK 落地)· tools=$tools" "$s"
    elif [ "$ok" = "True" ]; then
      rec P1_HAND_WORKS fail "codex 跑完但文件里没有 $MARK(活没真干或改错地方)· tools=$tools" "$s"
    else
      rec P1_HAND_WORKS fail "codex 未正常结束:$(head -c 300 <<<"$s")" "$s"
    fi
  fi
fi

# ── P1_UI_REFLECTS(臂① 浏览器):写在**手面**,验在**屏幕** ─────────────────────
#
# 第二次换面,方向相反:上一跳的写发生在 thin 手面(work_signal),这里回到屏幕看它有没有
# 如实反映。这一对(MCP 写→屏幕读 / 手面写→屏幕读)才构成"三点成面"。
if want P1_UI_REFLECTS; then
  if [ -z "$CARD" ]; then
    rec P1_UI_REFLECTS skip "没有卡号"
  else
    auth="$(mcp kanban_card "{\"task_id\":\"$CARD\",\"board\":\"$SLUG\"}")"
    st="$(printf '%s' "$auth" | jqp "d.get('status','')")"
    # 卡可能被挂到 WorkItem 的子板上而不在项目板上 —— 那不是"查不到",是查错了板。
    if [ -z "$st" ] || [ "$st" = "None" ]; then
      for b in $(mcp work_next "{\"project\":\"$SLUG\"}" | python3 -c "
import json,sys
try: d=json.load(sys.stdin)
except Exception: d={}
print(' '.join((d.get('boards') or [])[:6]))" 2>/dev/null); do
        auth="$(mcp kanban_card "{\"task_id\":\"$CARD\",\"board\":\"$b\"}")"
        st="$(printf '%s' "$auth" | jqp "d.get('status','')")"
        [ -n "$st" ] && [ "$st" != "None" ] && break
      done
    fi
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

# ── P1_CLEANUP:撤残卡 + 还原 demo ────────────────────────────────────────────
if want P1_CLEANUP; then
  killed=0
  if [ -n "$CARD" ]; then
    mcp kanban_cancel "{\"task_id\":\"$CARD\",\"board\":\"$SLUG\",\"reason\":\"P1 E2E cleanup\"}" >/dev/null 2>&1 && killed=1
  fi
  rm -f "$STAMP"
  rec P1_CLEANUP pass "残卡 cancel=$killed · 探针文件已删(测试不留痕)"
fi

live_panel_down
echo "── P1 结果:$RESULTS"
